import logging
import threading
from datetime import UTC, datetime
from pathlib import Path

from src.config.database import connection_to
from src.modules.road_conditions.constants import FLOOD_CORROBORATION_RADIUS_METERS, FLOOD_CORROBORATION_WINDOW
from src.modules.road_conditions.geo import bounding_box, distance_meters

from .constants import FLOOD_FETCH_PERIOD_SECONDS, FLOOD_REFRESH_INTERVAL, FLOOD_REPORT_RETENTION
from .http import Fetch, SourceError

logger = logging.getLogger("ruas")
SOURCE = "petabencana"


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def parse_reports(payload: dict) -> list[tuple[str, float, float, str, float | None]]:
    """(pkey, latitude, longitude, created_at, flood_depth) from a PetaBencana GeoJSON response.
    Malformed features are skipped rather than failing the whole refresh."""
    try:
        features = payload["result"]["features"]
    except (KeyError, TypeError) as exc:
        raise SourceError("unexpected PetaBencana response") from exc
    reports = []
    for feature in features if isinstance(features, list) else []:
        try:
            geometry, properties = feature["geometry"], feature["properties"]
            if geometry["type"] != "Point":
                continue
            longitude, latitude = (float(value) for value in geometry["coordinates"][:2])
            created = datetime.fromisoformat(properties["created_at"].replace("Z", "+00:00"))
            depth = (properties.get("report_data") or {}).get("flood_depth")
            reports.append((str(properties["pkey"]), latitude, longitude, _stamp(created),
                            float(depth) if depth is not None else None))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return reports


class PetaBencanaAdapter:
    """Flood reports from PetaBencana, kept in SQLite.

    `prepare()` refreshes the cache when it is older than the refresh interval; it runs before
    any write transaction so no network call happens while the database is locked.
    `corroborates()` only reads the cache. A failed refresh keeps the last data.
    """

    source = "PetaBencana"

    def __init__(self, db_path: Path, base_url: str, fetch: Fetch) -> None:
        self.db_path = db_path
        self.base_url = base_url.rstrip("/")
        self.fetch = fetch
        self._refreshing = threading.Lock()

    def last_fetch(self) -> tuple[datetime | None, datetime | None]:
        """(last attempt, last success)."""
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                "SELECT last_attempt_at, last_success_at FROM source_fetches WHERE source = ?", (SOURCE,)
            ).fetchone()
        if row is None:
            return None, None
        parse = lambda value: datetime.fromisoformat(value) if value else None  # noqa: E731
        return parse(row["last_attempt_at"]), parse(row["last_success_at"])

    def prepare(self) -> None:
        now = datetime.now(UTC)
        attempted, _ = self.last_fetch()
        if attempted is not None and now - attempted < FLOOD_REFRESH_INTERVAL:
            return
        if not self._refreshing.acquire(blocking=False):
            return  # another request is refreshing; use the cache meanwhile
        try:
            error = None
            try:
                reports = parse_reports(self.fetch(f"{self.base_url}/reports", {
                    "disaster": "flood", "timeperiod": FLOOD_FETCH_PERIOD_SECONDS, "geoformat": "geojson",
                }))
            except SourceError as exc:
                error, reports = str(exc) or "error", None
                logger.warning("PetaBencana refresh failed (%s); keeping cached flood reports", error)
            with connection_to(self.db_path) as connection:
                if reports is not None:
                    connection.executemany(
                        "INSERT INTO petabencana_reports (pkey, latitude, longitude, created_at, flood_depth, fetched_at) "
                        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (pkey) DO UPDATE SET latitude = excluded.latitude, "
                        "longitude = excluded.longitude, created_at = excluded.created_at, "
                        "flood_depth = excluded.flood_depth, fetched_at = excluded.fetched_at",
                        [(*report, _stamp(now)) for report in reports],
                    )
                    connection.execute(
                        "DELETE FROM petabencana_reports WHERE created_at < ?", (_stamp(now - FLOOD_REPORT_RETENTION),)
                    )
                connection.execute(
                    "INSERT INTO source_fetches (source, last_attempt_at, last_success_at, last_error) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (source) DO UPDATE SET last_attempt_at = excluded.last_attempt_at, "
                    "last_success_at = COALESCE(excluded.last_success_at, source_fetches.last_success_at), "
                    "last_error = excluded.last_error",
                    (SOURCE, _stamp(now), _stamp(now) if reports is not None else None, error),
                )
        finally:
            self._refreshing.release()

    def reports_near(self, latitude: float, longitude: float, radius: float, since: datetime, until: datetime):
        south, north, west, east = bounding_box(latitude, longitude, radius)
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM petabencana_reports WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND created_at BETWEEN ? AND ?",
                (south, north, west, east, _stamp(since), _stamp(until)),
            ).fetchall()
        return [row for row in rows if distance_meters(latitude, longitude, row["latitude"], row["longitude"]) <= radius]

    def reports_in_box(self, south: float, north: float, west: float, east: float, since: datetime, until: datetime):
        with connection_to(self.db_path) as connection:
            return connection.execute(
                "SELECT * FROM petabencana_reports WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND created_at BETWEEN ? AND ?",
                (south, north, west, east, _stamp(since), _stamp(until)),
            ).fetchall()

    def corroborates(self, latitude: float, longitude: float, at: datetime) -> bool:
        """A PetaBencana flood report within 300 m and within one hour of `at`."""
        return bool(self.reports_near(
            latitude, longitude, FLOOD_CORROBORATION_RADIUS_METERS,
            at - FLOOD_CORROBORATION_WINDOW, at + FLOOD_CORROBORATION_WINDOW,
        ))
