import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from math import ceil
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from src.config.database import connection_to
from src.events import EventBus, IncidentStatusChanged, ReportModerated, ReportSubmitted
from src.modules.credibility.constants import DEFAULT_TIER, TIER_TRUSTED, TIER_WEIGHTS
from src.modules.moderation.repository import record_action

from .constants import (
    ACTIVE_STATUSES,
    CONFIRMATIONS_PER_HOUR,
    INACTIVE_LOOKBACK,
    INCIDENT_TTL,
    LIST_SCAN_CHUNK,
    MAX_INCIDENT_TTL,
    MERGE_RADIUS_METERS,
    RATE_WINDOW,
    REPORTS_PER_HOUR_BY_TIER,
    SEVERITY_RANK,
)
from .geo import bounding_box, distance_meters
from .models import Incident, ReportCreate, RoadReport
from .status import Evaluation, IncidentFacts, Voice, evaluate

SQL_CHUNK = 400


def stamp(moment: datetime) -> str:
    # One fixed-width UTC format so stored timestamps compare correctly as text.
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class Outcome(Enum):
    OK = "ok"
    NOT_FOUND = "not_found"
    FORBIDDEN = "forbidden"
    CONFLICT = "conflict"
    RATE_LIMITED = "rate_limited"


@dataclass
class Result:
    outcome: Outcome
    value: Any = None
    message: str | None = None
    retry_after: int | None = None
    limit: int | None = None
    remaining: int | None = None


@dataclass
class _Assessed:
    row: sqlite3.Row
    facts: IncidentFacts
    evaluation: Evaluation
    report_count: int
    severity: str | None
    confirmations: dict[str, str] = field(default_factory=dict)  # account -> state, reporters included
    barred: set[str] = field(default_factory=set)  # every account that reported here, spam included


class RoadConditionService:
    """Reports, incidents, confirmations and moderation with the v1.0.0 domain rules.

    Statuses are computed whenever data is read (no scheduler). Writes take the SQLite write
    lock up front, so concurrent reports cannot split one incident or exceed a rate limit, and
    events are published only after the transaction commits.
    """

    def __init__(self, db_path: Path, standing_provider, flood_evidence, event_bus: EventBus) -> None:
        self.db_path = db_path
        self.standing = standing_provider
        self.flood_evidence = flood_evidence
        self.events = event_bus

    # --- assessment -----------------------------------------------------------------------

    def _voice(self, cache: dict, account: str | None, at: datetime) -> Voice:
        if account is None:  # owner account deleted; its report still counts at the base weight
            return Voice(TIER_WEIGHTS[DEFAULT_TIER], False, at)
        if account not in cache:
            cache[account] = self.standing.standing_for(UUID(account))
        standing = cache[account]
        return Voice(standing.weight, standing.tier == TIER_TRUSTED, at)

    def _assess(self, connection: sqlite3.Connection, rows: list[sqlite3.Row], now: datetime,
                cache: dict | None = None) -> dict[str, _Assessed]:
        cache = {} if cache is None else cache
        by_id = {row["id"]: row for row in rows}
        reports: dict[str, list[sqlite3.Row]] = {key: [] for key in by_id}
        confirmations: dict[str, list[sqlite3.Row]] = {key: [] for key in by_id}
        ids = list(by_id)
        for start in range(0, len(ids), SQL_CHUNK):
            chunk = ids[start:start + SQL_CHUNK]
            marks = ",".join("?" * len(chunk))
            for report in connection.execute(
                f"SELECT incident_id, owner_id, created_at, severity, moderation_status FROM road_reports "
                f"WHERE incident_id IN ({marks})", chunk,
            ):
                reports[report["incident_id"]].append(report)
            for confirmation in connection.execute(
                f"SELECT incident_id, user_id, state, updated_at, ongoing_at FROM confirmations WHERE incident_id IN ({marks})",
                chunk,
            ):
                confirmations[confirmation["incident_id"]].append(confirmation)

        assessed = {}
        for incident_id, row in by_id.items():
            reporters: dict[str, Voice] = {}
            severity = None
            barred = {report["owner_id"] for report in reports[incident_id] if report["owner_id"]}
            visible = [report for report in reports[incident_id] if report["moderation_status"] == "visible"]
            for report in visible:
                at = parse(report["created_at"])
                # Reports whose owner account was deleted count together as one unknown voice.
                account = report["owner_id"] or f"deleted:{incident_id}"
                previous = reporters.get(account)
                if previous is None or at > previous.at:
                    reporters[account] = self._voice(cache, report["owner_id"], at)
                if report["severity"] and (severity is None or SEVERITY_RANK[report["severity"]] > SEVERITY_RANK[severity]):
                    severity = report["severity"]
            ongoing, cleared, states, moments = {}, {}, {}, {}
            for confirmation in confirmations[incident_id]:
                states[confirmation["user_id"]] = confirmation["state"]
                if confirmation["user_id"] in barred:  # reporters (even of spam) cannot confirm
                    continue
                voice = self._voice(cache, confirmation["user_id"], parse(confirmation["updated_at"]))
                (ongoing if confirmation["state"] == "ongoing" else cleared)[confirmation["user_id"]] = voice
                if confirmation["ongoing_at"]:
                    moments[confirmation["user_id"]] = parse(confirmation["ongoing_at"])
            facts = IncidentFacts(
                incident_type=row["incident_type"], admin_decision=row["admin_decision"],
                reporters=reporters, ongoing=ongoing, cleared=cleared, ongoing_moments=moments,
            )
            if row["incident_type"] == "flood" and reporters:
                activity = [voice.at for voice in reporters.values()] + list(moments.values())
                facts.flood_corroborated = self.flood_evidence.corroborates(
                    row["latitude"], row["longitude"], max(activity)
                )
            assessed[incident_id] = _Assessed(
                row, facts, evaluate(facts, now), len(visible), severity, states, barred
            )
        return assessed

    def _incident_rows(self, connection: sqlite3.Connection, ids: list[str]) -> list[sqlite3.Row]:
        rows = []
        for start in range(0, len(ids), SQL_CHUNK):
            chunk = ids[start:start + SQL_CHUNK]
            rows += connection.execute(
                f"SELECT * FROM incidents WHERE id IN ({','.join('?' * len(chunk))})", chunk
            ).fetchall()
        return rows

    def _assess_one(self, connection, incident_id: str, now: datetime, cache=None) -> _Assessed | None:
        rows = self._incident_rows(connection, [incident_id])
        return self._assess(connection, rows, now, cache).get(incident_id) if rows else None

    @staticmethod
    def _record_milestones(connection: sqlite3.Connection, assessed: _Assessed, now: datetime) -> None:
        """Persist facts the credibility rules need: when the incident first became supported
        (confirmed or verified) and when the crowd first resolved it (rule 5). These are records
        of the first time, not status overrides: the status itself is always recomputed."""
        status, incident_id = assessed.evaluation.status, assessed.row["id"]
        if status in ("confirmed", "verified") and assessed.row["supported_at"] is None:
            connection.execute("UPDATE incidents SET supported_at = ? WHERE id = ?", (stamp(now), incident_id))
        if status == "resolved" and assessed.row["admin_decision"] is None and assessed.row["crowd_resolved_at"] is None:
            connection.execute("UPDATE incidents SET crowd_resolved_at = ? WHERE id = ?", (stamp(now), incident_id))

    def _view(self, assessed: _Assessed, user_id: UUID | None, distance: float | None = None) -> Incident:
        row, evaluation = assessed.row, assessed.evaluation
        account = str(user_id) if user_id else None
        return Incident(
            id=row["id"], incident_type=row["incident_type"], severity=assessed.severity,
            latitude=row["latitude"], longitude=row["longitude"], location_label=row["location_label"],
            status=evaluation.status, report_count=assessed.report_count,
            ongoing_weight=evaluation.ongoing_weight, cleared_weight=evaluation.cleared_weight,
            ongoing_accounts=evaluation.ongoing_accounts, cleared_accounts=evaluation.cleared_accounts,
            created_at=row["created_at"], last_activity_at=evaluation.last_activity_at,
            expires_at=evaluation.expires_at,
            distance_meters=round(distance, 1) if distance is not None else None,
            can_confirm=(
                None if account is None
                else evaluation.status in ACTIVE_STATUSES and account not in assessed.barred
            ),
            my_confirmation=(
                assessed.confirmations.get(account)
                if account is not None and account not in assessed.barred else None
            ),
        )

    def _publish_change(self, incident_id: str, before: str | None, after: str, now: datetime) -> None:
        if before != after:
            self.events.publish(IncidentStatusChanged(incident_id, before, after, now))

    # --- reports --------------------------------------------------------------------------

    def create_report(self, owner_id: UUID, payload: ReportCreate) -> Result:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        standing = self.standing.standing_for(owner_id)
        limit = REPORTS_PER_HOUR_BY_TIER[standing.tier]
        cache = {str(owner_id): standing}
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            recent = connection.execute(
                "SELECT created_at FROM road_reports WHERE owner_id = ? AND created_at > ? ORDER BY created_at",
                (str(owner_id), stamp(now - RATE_WINDOW)),
            ).fetchall()
            if len(recent) >= limit:
                # A slot frees when enough of the recent reports leave the window to drop below the limit.
                retry = parse(recent[len(recent) - limit]["created_at"]) + RATE_WINDOW - now
                return Result(Outcome.RATE_LIMITED, message="Hourly report limit reached for your contributor tier.",
                              retry_after=max(1, ceil(retry.total_seconds())), limit=limit, remaining=0)

            incident = self._merge_target(connection, payload, now, cache)
            before = incident.evaluation.status if incident else None
            if incident is None:
                incident_id = str(uuid4())
                connection.execute(
                    "INSERT INTO incidents (id, incident_type, latitude, longitude, location_label, created_at, last_activity_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (incident_id, payload.incident_type, payload.latitude, payload.longitude,
                     payload.location_label, stamp(now), stamp(now)),
                )
            else:
                incident_id = incident.row["id"]
                connection.execute("UPDATE incidents SET last_activity_at = ? WHERE id = ?", (stamp(now), incident_id))
            report_id = str(uuid4())
            connection.execute(
                """
                INSERT INTO road_reports
                (id, latitude, longitude, description, created_at, incident_type, severity, location_label,
                 owner_id, incident_id, moderation_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'visible')
                """,
                (report_id, payload.latitude, payload.longitude, payload.description, stamp(now),
                 payload.incident_type, payload.severity, payload.location_label, str(owner_id), incident_id),
            )
            after = self._assess_one(connection, incident_id, now, cache)
            self._record_milestones(connection, after, now)
        self.events.publish(ReportSubmitted(report_id, incident_id, str(owner_id), now))
        self._publish_change(incident_id, before, after.evaluation.status, now)
        report = RoadReport(
            id=report_id, latitude=payload.latitude, longitude=payload.longitude, description=payload.description,
            incident_type=payload.incident_type, severity=payload.severity, location_label=payload.location_label,
            created_at=now, incident_id=incident_id, incident_status=after.evaluation.status,
        )
        return Result(Outcome.OK, report, limit=limit, remaining=limit - len(recent) - 1)

    def report_quota(self, owner_id: UUID, tier: str) -> tuple[int, int, datetime | None]:
        """(limit, remaining, when the next slot frees) for the hourly report limit of a tier."""
        now = datetime.now(UTC)
        limit = REPORTS_PER_HOUR_BY_TIER[tier]
        with connection_to(self.db_path) as connection:
            recent = connection.execute(
                "SELECT created_at FROM road_reports WHERE owner_id = ? AND created_at > ? ORDER BY created_at",
                (str(owner_id), stamp(now - RATE_WINDOW)),
            ).fetchall()
        remaining = max(0, limit - len(recent))
        frees_at = parse(recent[len(recent) - limit]["created_at"]) + RATE_WINDOW if remaining == 0 else None
        return limit, remaining, frees_at

    def _merge_target(self, connection, payload: ReportCreate, now: datetime, cache: dict) -> _Assessed | None:
        """The nearest active incident of the same type within the merge radius, if any."""
        south, north, west, east = bounding_box(payload.latitude, payload.longitude, MERGE_RADIUS_METERS)
        rows = connection.execute(
            "SELECT * FROM incidents WHERE incident_type = ? AND latitude BETWEEN ? AND ? "
            "AND longitude BETWEEN ? AND ? AND admin_decision IS NOT 'resolved' AND last_activity_at > ?",
            (payload.incident_type, south, north, west, east, stamp(now - INCIDENT_TTL[payload.incident_type])),
        ).fetchall()
        best, best_distance = None, None
        for assessed in self._assess(connection, rows, now, cache).values():
            if assessed.report_count == 0 or assessed.evaluation.status not in ACTIVE_STATUSES:
                continue
            distance = distance_meters(payload.latitude, payload.longitude, assessed.row["latitude"], assessed.row["longitude"])
            if distance <= MERGE_RADIUS_METERS and (best_distance is None or distance < best_distance):
                best, best_distance = assessed, distance
        return best

    def _report_views(self, connection, rows: list[sqlite3.Row], now: datetime) -> list[RoadReport]:
        incident_ids = sorted({row["incident_id"] for row in rows if row["incident_id"]})
        statuses = {
            key: value.evaluation.status
            for key, value in self._assess(connection, self._incident_rows(connection, incident_ids), now).items()
        }
        return [
            RoadReport(
                id=row["id"], latitude=row["latitude"], longitude=row["longitude"], description=row["description"],
                incident_type=row["incident_type"], severity=row["severity"], location_label=row["location_label"],
                created_at=row["created_at"], incident_id=row["incident_id"],
                incident_status=statuses.get(row["incident_id"]),
            )
            for row in rows
        ]

    def get_report(self, report_id: UUID) -> RoadReport | None:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM road_reports WHERE id = ? AND moderation_status = 'visible'", (str(report_id),)
            ).fetchone()
            return self._report_views(connection, [row], now)[0] if row else None

    def list_reports(
        self, *, limit: int, offset: int, latitude: float | None = None, longitude: float | None = None,
        radius: float | None = None, incident_type: str | None = None, since: datetime | None = None,
        owner_id: UUID | None = None,
    ) -> list[RoadReport]:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        clauses, parameters = ["moderation_status = 'visible'"], []
        if owner_id is not None:
            clauses.append("owner_id = ?")
            parameters.append(str(owner_id))
        if incident_type is not None:
            clauses.append("incident_type = ?")
            parameters.append(incident_type)
        if since is not None:
            clauses.append("created_at >= ?")
            parameters.append(stamp(since))
        if latitude is not None:
            south, north, west, east = bounding_box(latitude, longitude, radius)
            clauses.append("latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?")
            parameters += [south, north, west, east]
        where = " AND ".join(clauses)
        with connection_to(self.db_path) as connection:
            if latitude is None:
                rows = connection.execute(
                    f"SELECT * FROM road_reports WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                    (*parameters, limit, offset),
                ).fetchall()
            else:
                candidates = connection.execute(
                    f"SELECT * FROM road_reports WHERE {where} ORDER BY created_at DESC, id DESC", parameters
                ).fetchall()
                rows = [
                    row for row in candidates
                    if distance_meters(latitude, longitude, row["latitude"], row["longitude"]) <= radius
                ][offset:offset + limit]
            return self._report_views(connection, rows, now)

    def statistics_for(self, owner_id: UUID) -> dict[str, int]:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            reports = connection.execute(
                "SELECT COUNT(*) FROM road_reports WHERE owner_id = ?", (str(owner_id),)
            ).fetchone()[0]
            incident_ids = [row[0] for row in connection.execute(
                "SELECT DISTINCT incident_id FROM road_reports WHERE owner_id = ? AND moderation_status = 'visible' "
                "AND incident_id IS NOT NULL", (str(owner_id),),
            )]
            assessed = self._assess(connection, self._incident_rows(connection, incident_ids), now)
            verified_incidents = [key for key, value in assessed.items() if value.evaluation.status == "verified"]
            verified = 0
            for start in range(0, len(verified_incidents), SQL_CHUNK):
                chunk = verified_incidents[start:start + SQL_CHUNK]
                verified += connection.execute(
                    f"SELECT COUNT(*) FROM road_reports WHERE owner_id = ? AND moderation_status = 'visible' "
                    f"AND incident_id IN ({','.join('?' * len(chunk))})", (str(owner_id), *chunk),
                ).fetchone()[0]
            confirmations = connection.execute(
                "SELECT COUNT(*) FROM confirmations WHERE user_id = ?", (str(owner_id),)
            ).fetchone()[0]
        return {"reports": reports, "verified": verified, "confirmations": confirmations}

    def moderate_report(self, report_id: UUID, *, moderator_id: UUID, reason: str) -> Result:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM road_reports WHERE id = ?", (str(report_id),)).fetchone()
            if row is None:
                return Result(Outcome.NOT_FOUND, message="Road report not found.")
            if row["moderation_status"] == "spam":
                return Result(Outcome.CONFLICT, message="Road report is already marked as spam.")
            incident_id = row["incident_id"]
            before = self._assess_one(connection, incident_id, now) if incident_id else None
            connection.execute("UPDATE road_reports SET moderation_status = 'spam' WHERE id = ?", (str(report_id),))
            record_action(
                connection, actor_id=moderator_id, action="report.spam", target_type="road_report",
                target_id=str(report_id), reason=reason, details={"incident_id": incident_id}, at=now,
            )
            after = self._assess_one(connection, incident_id, now) if incident_id else None
            if after is not None:
                self._record_milestones(connection, after, now)
        self.events.publish(ReportModerated(str(report_id), incident_id, row["owner_id"], str(moderator_id), reason, now))
        if before is not None:
            self._publish_change(incident_id, before.evaluation.status, after.evaluation.status, now)
        return Result(Outcome.OK)

    # --- incidents ------------------------------------------------------------------------

    def get_incident(self, incident_id: UUID, user_id: UUID | None) -> Incident | None:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            assessed = self._assess_one(connection, str(incident_id), now)
        if assessed is None or assessed.report_count == 0:
            return None
        return self._view(assessed, user_id)

    def incident_statuses(self, incident_ids: list[str]) -> dict[str, str]:
        """Current status of each incident, evaluated now (used by report photos)."""
        if not incident_ids:
            return {}
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            assessed = self._assess(connection, self._incident_rows(connection, list(incident_ids)), now)
        return {key: value.evaluation.status for key, value in assessed.items()}

    def incident_reports(self, incident_id: UUID) -> list[sqlite3.Row]:
        """Visible reports of an incident, oldest first. Owner IDs are for ADMIN views only."""
        with connection_to(self.db_path) as connection:
            return connection.execute(
                "SELECT id, created_at, severity, description, owner_id, photo_bytes FROM road_reports "
                "WHERE incident_id = ? AND moderation_status = 'visible' ORDER BY created_at, id",
                (str(incident_id),),
            ).fetchall()

    def list_incidents(
        self, *, statuses: tuple[str, ...], limit: int, offset: int, latitude: float | None = None,
        longitude: float | None = None, radius: float | None = None, incident_type: str | None = None,
        user_id: UUID | None = None,
    ) -> list[Incident]:
        """Incidents in the requested statuses. Without an area they come newest-activity first
        and the scan stops once the page is full; with an area they are sorted by distance.
        Only activity from the last INACTIVE_LOOKBACK (or the longest validity window, when only
        active statuses are wanted) is scanned, so one request never loads the whole history."""
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        only_active = set(statuses) <= set(ACTIVE_STATUSES)
        clauses = ["last_activity_at > ?"]
        parameters: list = [stamp(now - (MAX_INCIDENT_TTL if only_active else INACTIVE_LOOKBACK))]
        if only_active:
            clauses.append("admin_decision IS NOT 'resolved'")
        if incident_type is not None:
            clauses.append("incident_type = ?")
            parameters.append(incident_type)
        if latitude is not None:
            south, north, west, east = bounding_box(latitude, longitude, radius)
            clauses.append("latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?")
            parameters += [south, north, west, east]
        items: list[tuple[float | None, _Assessed]] = []
        wanted = offset + limit
        with connection_to(self.db_path) as connection:
            cursor = connection.execute(
                f"SELECT * FROM incidents WHERE {' AND '.join(clauses)} ORDER BY last_activity_at DESC, id DESC",
                parameters,
            )
            cache: dict = {}
            while rows := cursor.fetchmany(LIST_SCAN_CHUNK):
                for value in self._assess(connection, rows, now, cache).values():
                    if value.report_count == 0 or value.evaluation.status not in statuses:
                        continue
                    distance = None
                    if latitude is not None:
                        distance = distance_meters(latitude, longitude, value.row["latitude"], value.row["longitude"])
                        if distance > radius:
                            continue
                    items.append((distance, value))
                if latitude is None and len(items) >= wanted:
                    break
        if latitude is not None:
            items.sort(key=lambda item: (item[0], item[1].row["id"]))
        return [self._view(value, user_id, distance) for distance, value in items[offset:wanted]]

    def active_incidents_in_box(self, south: float, north: float, west: float, east: float) -> list[Incident]:
        """Active incidents inside a lat/lon box (for route risk). Statuses are computed now."""
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM incidents WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ? "
                "AND admin_decision IS NOT 'resolved' AND last_activity_at > ?",
                (south, north, west, east, stamp(now - MAX_INCIDENT_TTL)),
            ).fetchall()
            assessed = self._assess(connection, rows, now)
        return [
            self._view(value, None) for value in assessed.values()
            if value.report_count and value.evaluation.status in ACTIVE_STATUSES
        ]

    def confirm(self, incident_id: UUID, user_id: UUID, state: str) -> Result:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        account = str(user_id)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            before = self._assess_one(connection, str(incident_id), now)
            if before is None or before.report_count == 0:
                return Result(Outcome.NOT_FOUND, message="Incident not found.")
            if account in before.barred:
                return Result(Outcome.FORBIDDEN, message="Accounts that reported this incident cannot confirm it.")
            if before.evaluation.status not in ACTIVE_STATUSES:
                return Result(Outcome.CONFLICT, message=f"Incident is {before.evaluation.status} and can no longer be confirmed.")
            recent = connection.execute(
                "SELECT created_at FROM account_actions WHERE user_id = ? AND action = 'confirmation' "
                "AND created_at > ? ORDER BY created_at",
                (account, stamp(now - RATE_WINDOW)),
            ).fetchall()
            if len(recent) >= CONFIRMATIONS_PER_HOUR:
                retry = parse(recent[0]["created_at"]) + RATE_WINDOW - now
                return Result(Outcome.RATE_LIMITED, message="Hourly confirmation limit reached.",
                              retry_after=max(1, ceil(retry.total_seconds())))
            ongoing_at = stamp(now) if state == "ongoing" else None
            connection.execute(
                "INSERT INTO confirmations (incident_id, user_id, state, created_at, updated_at, ongoing_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (incident_id, user_id) DO UPDATE SET state = excluded.state, "
                "updated_at = excluded.updated_at, ongoing_at = COALESCE(excluded.ongoing_at, confirmations.ongoing_at)",
                (str(incident_id), account, state, stamp(now), stamp(now), ongoing_at),
            )
            connection.execute("DELETE FROM account_actions WHERE created_at <= ?", (stamp(now - RATE_WINDOW),))
            connection.execute(
                "INSERT INTO account_actions (id, user_id, action, created_at) VALUES (?, ?, 'confirmation', ?)",
                (str(uuid4()), account, stamp(now)),
            )
            if state == "ongoing":
                connection.execute("UPDATE incidents SET last_activity_at = ? WHERE id = ?", (stamp(now), str(incident_id)))
            after = self._assess_one(connection, str(incident_id), now)
            self._record_milestones(connection, after, now)
        self._publish_change(str(incident_id), before.evaluation.status, after.evaluation.status, now)
        return Result(Outcome.OK, self._view(after, user_id))

    def resolve(self, incident_id: UUID, *, admin_id: UUID, decision: str, reason: str) -> Result:
        self.flood_evidence.prepare()
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            before = self._assess_one(connection, str(incident_id), now)
            if before is None or before.report_count == 0:
                return Result(Outcome.NOT_FOUND, message="Incident not found.")
            if str(admin_id) in before.confirmations or str(admin_id) in before.barred:
                return Result(Outcome.FORBIDDEN, message="You took part in this incident and cannot moderate it.")
            if before.evaluation.status != "disputed":
                return Result(Outcome.CONFLICT, message="Only disputed incidents can be resolved by a moderator.")
            connection.execute(
                "UPDATE incidents SET admin_decision = ?, admin_decided_at = ?, admin_decided_by = ? WHERE id = ?",
                (decision, stamp(now), str(admin_id), str(incident_id)),
            )
            record_action(
                connection, actor_id=admin_id, action=f"incident.{'confirm' if decision == 'confirmed' else 'resolve'}",
                target_type="incident", target_id=str(incident_id), reason=reason,
                details={"previous_status": "disputed", "decision": decision}, at=now,
            )
            after = self._assess_one(connection, str(incident_id), now)
            self._record_milestones(connection, after, now)
        self._publish_change(str(incident_id), before.evaluation.status, after.evaluation.status, now)
        return Result(Outcome.OK, self._view(after, admin_id))
