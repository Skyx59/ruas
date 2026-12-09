"""Foto laporan (P2): satu JPG per laporan, di volume Docker terpisah dari database.

- Maksimal 500 KB per foto dan 2 GB untuk semua foto; bila penuh, unggahan baru ditolak.
- Hanya pemilik laporan yang mengunggah; siapa pun boleh melihat foto laporan yang masih aktif.
- Foto dihapus saat laporannya dihapus sebagai spam, atau saat kejadiannya resolved atau expired.
  Tanpa scheduler: foto kejadian yang sudah tidak aktif dihapus saat ada unggahan baru, saat
  fotonya diminta, atau saat ADMIN memutus kejadian.
- Foto tidak memengaruhi status kejadian.
"""
import logging
import os
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from uuid import UUID

from src.config.database import connection_to

from .constants import ACTIVE_STATUSES, PHOTO_CONTENT_TYPE, PHOTO_MAX_BYTES, PHOTO_TOTAL_MAX_BYTES

logger = logging.getLogger("ruas")
JPEG_MAGIC = b"\xff\xd8\xff"


class PhotoOutcome(Enum):
    OK = "ok"
    NOT_FOUND = "not_found"
    FORBIDDEN = "forbidden"            # not the owner of the report
    INACTIVE = "inactive"              # spam report, or its incident is no longer active
    UNSUPPORTED = "unsupported"        # not a JPEG
    TOO_LARGE = "too_large"
    STORAGE_FULL = "storage_full"


class PhotoService:
    def __init__(self, db_path: Path, photo_dir: Path, road_conditions) -> None:
        self.db_path = db_path
        self.photo_dir = photo_dir
        self.road_conditions = road_conditions

    def _path(self, report_id: str) -> Path:
        return self.photo_dir / f"{UUID(report_id)}.jpg"

    def _remove(self, report_ids: list[str]) -> None:
        if not report_ids:
            return
        with connection_to(self.db_path) as connection:
            connection.executemany(
                "UPDATE road_reports SET photo_bytes = NULL, photo_uploaded_at = NULL WHERE id = ?",
                [(report_id,) for report_id in report_ids],
            )
        for report_id in report_ids:
            self._path(report_id).unlink(missing_ok=True)

    def delete(self, report_id: UUID) -> None:
        """Remove the photo of one report (spam removal)."""
        self._remove([str(report_id)])

    def prune(self) -> int:
        """Delete photos of spam reports and of incidents that are resolved or expired."""
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                "SELECT id, incident_id, moderation_status FROM road_reports WHERE photo_bytes IS NOT NULL"
            ).fetchall()
        statuses = self.road_conditions.incident_statuses(sorted({row["incident_id"] for row in rows if row["incident_id"]}))
        stale = [row["id"] for row in rows if row["moderation_status"] != "visible"
                 or statuses.get(row["incident_id"]) not in ACTIVE_STATUSES]
        self._remove(stale)
        return len(stale)

    def upload(self, report_id: UUID, owner_id: UUID, data: bytes, content_type: str | None) -> PhotoOutcome:
        if content_type != PHOTO_CONTENT_TYPE or not data.startswith(JPEG_MAGIC):
            return PhotoOutcome.UNSUPPORTED
        if len(data) > PHOTO_MAX_BYTES:
            return PhotoOutcome.TOO_LARGE
        key = str(report_id)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                "SELECT owner_id, incident_id, moderation_status FROM road_reports WHERE id = ?", (key,)
            ).fetchone()
        if row is None:
            return PhotoOutcome.NOT_FOUND
        if row["owner_id"] != str(owner_id):
            return PhotoOutcome.FORBIDDEN
        if row["moderation_status"] != "visible" or row["incident_id"] is None:
            return PhotoOutcome.INACTIVE
        if self.road_conditions.incident_statuses([row["incident_id"]]).get(row["incident_id"]) not in ACTIVE_STATUSES:
            return PhotoOutcome.INACTIVE
        self.prune()
        with connection_to(self.db_path) as connection:
            used = connection.execute(
                "SELECT COALESCE(SUM(photo_bytes), 0) FROM road_reports WHERE photo_bytes IS NOT NULL AND id != ?", (key,)
            ).fetchone()[0]
        if used + len(data) > PHOTO_TOTAL_MAX_BYTES:
            logger.warning("Photo storage is full (%d bytes used); upload refused", used)
            return PhotoOutcome.STORAGE_FULL
        self.photo_dir.mkdir(parents=True, exist_ok=True)
        target = self._path(key)
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, target)  # a reader never sees a half-written photo
        with connection_to(self.db_path) as connection:
            connection.execute(
                "UPDATE road_reports SET photo_bytes = ?, photo_uploaded_at = ? WHERE id = ?",
                (len(data), datetime.now(UTC).isoformat(timespec="microseconds"), key),
            )
        return PhotoOutcome.OK

    def read(self, report_id: UUID) -> bytes | None:
        """The photo of an active, visible report; None otherwise (stale photos are deleted)."""
        key = str(report_id)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                "SELECT incident_id, moderation_status, photo_bytes FROM road_reports WHERE id = ?", (key,)
            ).fetchone()
        if row is None or row["photo_bytes"] is None:
            return None
        active = row["moderation_status"] == "visible" and row["incident_id"] is not None and (
            self.road_conditions.incident_statuses([row["incident_id"]]).get(row["incident_id"]) in ACTIVE_STATUSES
        )
        if not active:
            self._remove([key])
            return None
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            self._remove([key])
            return None
