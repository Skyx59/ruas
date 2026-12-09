import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from uuid import UUID

from src.config.database import connection_to
from src.events import CertificationCompleted, EventBus
from src.middleware.errors import ContractUnavailable

from .constants import (
    CERTIFICATION_PASS_SCORE,
    CERTIFICATION_RETRY_AFTER,
    DEMOTION_MIN_REPORTS,
    DISPUTED_RATIO_LIMIT,
    KEY_CONCEPTS,
    QUICK_RESOLUTION_WINDOW,
    TIER_CERTIFIED,
    TIER_NEW,
    TIER_ORDER,
    TIER_TRUSTED,
    TIER_WEIGHTS,
    TRUSTED_MIN_SUPPORTED_REPORTS,
)
from .models import CertificationResult, CertificationSubmit, Guide, Progress, TrackRecord
from .standing import Certification, ContributorStanding


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class Recording(Enum):
    CREATED = "created"
    REPEATED = "repeated"            # same session already recorded with the same result
    SESSION_CONFLICT = "session_conflict"
    UNKNOWN_USER = "unknown_user"
    ADMIN_ACCOUNT = "admin_account"  # ADMIN accounts only moderate and never report
    WRONG_GUIDE = "wrong_guide"
    RETRY_TOO_SOON = "retry_too_soon"


@dataclass(frozen=True)
class RecordingResult:
    outcome: Recording
    result: CertificationResult | None = None
    retry_available_at: datetime | None = None


# Every report of the account that joined an incident, with what the refutation rules need.
TRACK_RECORD_SQL = """
SELECT r.created_at, r.moderation_status, i.supported_at, i.crowd_resolved_at, i.admin_decision,
       -- Supporter counts are only needed (and only computed) for crowd-resolved incidents.
       CASE WHEN i.crowd_resolved_at IS NOT NULL THEN
         (SELECT COUNT(*) FROM road_reports o
           WHERE o.incident_id = i.id AND o.moderation_status = 'visible' AND o.owner_id IS NOT r.owner_id)
       END AS other_reports,
       CASE WHEN i.crowd_resolved_at IS NOT NULL THEN
         (SELECT COUNT(*) FROM confirmations c
           WHERE c.incident_id = i.id AND c.ongoing_at IS NOT NULL AND c.user_id IS NOT r.owner_id)
       END AS supporters
FROM road_reports r JOIN incidents i ON i.id = r.incident_id
WHERE r.owner_id = ?
"""


def track_record(connection: sqlite3.Connection, user_id: UUID) -> TrackRecord:
    reports = supported = disputed = 0
    for row in connection.execute(TRACK_RECORD_SQL, (str(user_id),)):
        reports += 1
        visible = row["moderation_status"] == "visible"
        # Supported: the incident was ever confirmed or verified.
        if visible and row["supported_at"] is not None:
            supported += 1
        # Refuted: removed as spam, resolved by an ADMIN deciding a disputed incident, or
        # resolved by the crowd within 30 minutes with nobody else supporting it.
        quick_unsupported = (
            row["crowd_resolved_at"] is not None
            and _parse(row["crowd_resolved_at"]) - _parse(row["created_at"]) <= QUICK_RESOLUTION_WINDOW
            and row["other_reports"] == 0 and row["supporters"] == 0
        )
        if not visible or row["admin_decision"] == "resolved" or quick_unsupported:
            disputed += 1
    ratio = round(disputed / reports, 4) if reports else 0.0
    return TrackRecord(reports=reports, supported=supported, disputed=disputed, disputed_ratio=ratio)


def progress_for(tier: str, certified: bool, record: TrackRecord) -> Progress:
    position = TIER_ORDER.index(tier)
    return Progress(
        certified=certified, supported_reports=record.supported, supported_required=TRUSTED_MIN_SUPPORTED_REPORTS,
        refuted_ratio=record.disputed_ratio, refuted_max=DISPUTED_RATIO_LIMIT,
        next_level=TIER_ORDER[position + 1] if position + 1 < len(TIER_ORDER) else None,
    )


def tier_from(certified: bool, record: TrackRecord) -> str:
    """Tier from the certification and the track record.

    Baru until certified. A certified account is Terpercaya with at least 5 supported reports
    and fewer than 20% refuted, otherwise Tersertifikasi. Once refuted reports reach 20% of at
    least 5 reports, the account drops one level below the tier it would otherwise hold.
    """
    if not certified:
        return TIER_NEW
    held = TIER_TRUSTED if record.supported >= TRUSTED_MIN_SUPPORTED_REPORTS else TIER_CERTIFIED
    if record.reports >= DEMOTION_MIN_REPORTS and record.disputed_ratio >= DISPUTED_RATIO_LIMIT:
        return TIER_ORDER[TIER_ORDER.index(held) - 1]
    return held


class CredibilityService:
    """Tiers and weights computed from each account's certification and track record."""

    def __init__(self, db_path: Path, guide_version: str | None, guide_url: str | None, event_bus: EventBus) -> None:
        self.db_path = db_path
        self.guide_version = guide_version
        self.guide_url = guide_url
        self.events = event_bus

    def guide(self) -> Guide:
        if not self.guide_version or not self.guide_url:
            raise ContractUnavailable("The certification guide is not configured yet.")
        return Guide(version=self.guide_version, pdf_url=self.guide_url)

    def _certification(self, connection: sqlite3.Connection, user_id: UUID) -> Certification:
        """Status for the current guide version only: a pass on an older version does not count."""
        if not self.guide_version:
            return Certification(status="not_certified")
        rows = connection.execute(
            "SELECT score, passed, completed_at FROM certifications WHERE user_id = ? AND guide_version = ? "
            "ORDER BY completed_at DESC",
            (str(user_id), self.guide_version),
        ).fetchall()
        passed = next((row for row in rows if row["passed"]), None)
        if passed is not None:
            return Certification(status="certified", guide_version=self.guide_version, score=passed["score"],
                                 completed_at=passed["completed_at"])
        if rows:
            latest = rows[0]
            return Certification(
                status="failed", guide_version=self.guide_version, score=latest["score"],
                completed_at=latest["completed_at"],
                retry_available_at=_parse(latest["completed_at"]) + CERTIFICATION_RETRY_AFTER,
            )
        return Certification(status="not_certified", guide_version=self.guide_version)

    def assess(self, user_id: UUID) -> tuple[ContributorStanding, TrackRecord]:
        with connection_to(self.db_path) as connection:
            certification = self._certification(connection, user_id)
            record = track_record(connection, user_id)
        tier = tier_from(certification.status == "certified", record)
        return ContributorStanding(tier=tier, weight=TIER_WEIGHTS[tier], certification=certification), record

    def standing_for(self, user_id: UUID) -> ContributorStanding:
        return self.assess(user_id)[0]

    def record_certification(self, payload: CertificationSubmit) -> RecordingResult:
        """Store one session result. Idempotent per session ID."""
        now = datetime.now(UTC)
        passed = payload.score >= CERTIFICATION_PASS_SCORE and not set(payload.misconceptions) & set(KEY_CONCEPTS)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM certifications WHERE session_id = ?", (payload.session_id,)
            ).fetchone()
            if existing is not None:
                same = (existing["user_id"], existing["guide_version"], existing["score"], bool(existing["passed"])) == (
                    str(payload.user_id), payload.guide_version, payload.score, passed
                )
                if not same:
                    return RecordingResult(Recording.SESSION_CONFLICT)
                completed_at = _parse(existing["completed_at"])
                outcome = Recording.REPEATED
            else:
                account = connection.execute("SELECT role FROM users WHERE id = ?", (str(payload.user_id),)).fetchone()
                if account is None:
                    return RecordingResult(Recording.UNKNOWN_USER)
                if account["role"] == "ADMIN":
                    return RecordingResult(Recording.ADMIN_ACCOUNT)
                if payload.guide_version != self.guide_version:
                    return RecordingResult(Recording.WRONG_GUIDE)
                current = self._certification(connection, payload.user_id)
                if current.status == "failed" and now < current.retry_available_at:
                    return RecordingResult(Recording.RETRY_TOO_SOON, retry_available_at=current.retry_available_at)
                connection.execute(
                    "INSERT INTO certifications (session_id, user_id, guide_version, score, passed, completed_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (payload.session_id, str(payload.user_id), payload.guide_version, payload.score, int(passed), _stamp(now)),
                )
                completed_at = now
                outcome = Recording.CREATED
        if outcome is Recording.CREATED:
            self.events.publish(CertificationCompleted(
                str(payload.user_id), payload.session_id, payload.guide_version, passed, now
            ))
        standing = self.standing_for(payload.user_id)
        return RecordingResult(outcome, CertificationResult(
            session_id=payload.session_id, user_id=payload.user_id, guide_version=payload.guide_version,
            score=payload.score, passed=passed, completed_at=completed_at, tier=standing.tier,
        ))
