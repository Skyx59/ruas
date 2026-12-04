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
    session_url: str
    created_at: datetime
    forwarded_at: datetime | None


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


@contextmanager
def connection_to(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            yield connection


class SessionStore:
    """Which RUAS account owns which LumiSeal session. Scores are not kept here: the core
    stores the result (score, pass status, session ID, guide version)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with connection_to(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS certification_sessions (
                    session_id TEXT PRIMARY KEY NOT NULL,
                    user_id TEXT NOT NULL,
                    guide_version TEXT NOT NULL,
                    session_url TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    forwarded_at TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS certification_sessions_user "
                "ON certification_sessions (user_id, guide_version, created_at)"
            )

    def check_readable(self) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute("SELECT 1 FROM certification_sessions LIMIT 1").fetchall()

    @staticmethod
    def _record(row: sqlite3.Row | None) -> SessionRecord | None:
        if row is None:
            return None
        return SessionRecord(
            session_id=row["session_id"], user_id=row["user_id"], guide_version=row["guide_version"],
            session_url=row["session_url"], created_at=datetime.fromisoformat(row["created_at"]),
            forwarded_at=datetime.fromisoformat(row["forwarded_at"]) if row["forwarded_at"] else None,
        )

    def add(self, record: SessionRecord) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "INSERT INTO certification_sessions (session_id, user_id, guide_version, session_url, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (record.session_id, record.user_id, record.guide_version, record.session_url, _stamp(record.created_at)),
            )

    def find(self, session_id: str) -> SessionRecord | None:
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM certification_sessions WHERE session_id = ?", (session_id,)
            ).fetchone())

    def open_session(self, user_id: str, guide_version: str, since: datetime) -> SessionRecord | None:
        """The latest session of the account for this guide that has no result yet."""
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM certification_sessions WHERE user_id = ? AND guide_version = ? "
                "AND forwarded_at IS NULL AND created_at >= ? ORDER BY created_at DESC LIMIT 1",
                (user_id, guide_version, _stamp(since)),
            ).fetchone())

    def mark_forwarded(self, session_id: str, at: datetime) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "UPDATE certification_sessions SET forwarded_at = COALESCE(forwarded_at, ?) WHERE session_id = ?",
                (_stamp(at), session_id),
            )
