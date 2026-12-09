import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    user_id: str
    guide_version: str
    status: str
    messages: list[dict]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@contextmanager
def connection_to(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            yield connection


class SessionStore:
    """Certification sessions: owner, guide version, status, and the teaching transcript.

    LumiSeal keeps nothing between calls, so the transcript lives here and is sent whole each
    time. The score is not stored here: the core records the result (score, pass, session ID,
    guide version).
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with connection_to(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS teaching_sessions (
                    session_id TEXT PRIMARY KEY NOT NULL,
                    user_id TEXT NOT NULL,
                    guide_version TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('active', 'completed')),
                    messages TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS teaching_sessions_user "
                "ON teaching_sessions (user_id, guide_version, status, updated_at)"
            )

    def check_readable(self) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute("SELECT 1 FROM teaching_sessions LIMIT 1").fetchall()

    @staticmethod
    def _record(row: sqlite3.Row | None) -> SessionRecord | None:
        if row is None:
            return None
        return SessionRecord(
            session_id=row["session_id"], user_id=row["user_id"], guide_version=row["guide_version"],
            status=row["status"], messages=json.loads(row["messages"]), created_at=_parse(row["created_at"]),
            updated_at=_parse(row["updated_at"]), completed_at=_parse(row["completed_at"]),
        )

    def add(self, record: SessionRecord) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "INSERT INTO teaching_sessions (session_id, user_id, guide_version, status, messages, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (record.session_id, record.user_id, record.guide_version, record.status, json.dumps(record.messages),
                 _stamp(record.created_at), _stamp(record.updated_at)),
            )

    def find(self, session_id: str) -> SessionRecord | None:
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM teaching_sessions WHERE session_id = ?", (session_id,)
            ).fetchone())

    def active_session(self, user_id: str, guide_version: str, since: datetime) -> SessionRecord | None:
        """The latest active session of the account for this guide with activity since `since`."""
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM teaching_sessions WHERE user_id = ? AND guide_version = ? AND status = 'active' "
                "AND updated_at >= ? ORDER BY updated_at DESC LIMIT 1",
                (user_id, guide_version, _stamp(since)),
            ).fetchone())

    def append(self, session_id: str, expected_count: int, messages: list[dict], at: datetime) -> bool:
        """Add messages if nobody else changed the transcript meanwhile. False on a concurrent change."""
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT messages, status FROM teaching_sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row is None or row["status"] != "active":
                return False
            current = json.loads(row["messages"])
            if len(current) != expected_count:
                return False
            connection.execute(
                "UPDATE teaching_sessions SET messages = ?, updated_at = ? WHERE session_id = ?",
                (json.dumps(current + messages), _stamp(at), session_id),
            )
            return True

    def complete(self, session_id: str, at: datetime) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "UPDATE teaching_sessions SET status = 'completed', completed_at = COALESCE(completed_at, ?), updated_at = ? "
                "WHERE session_id = ?",
                (_stamp(at), _stamp(at), session_id),
            )
