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
    """ID sesi mitra dari LumiSeal (psess_...), juga dikirim ke core sebagai session_id."""
    user_id: str
    guide_version: str
    status: str
    messages: list[dict]
    session_url: str | None
    expires_at: datetime
    opening: dict | None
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
    """Certification sessions: owner, guide version, status, and a copy of the transcript.

    LumiSeal keeps the partner session and its transcript; the copy here lets the owner read the
    session without spending LumiSeal quota, and records which RUAS account owns which LumiSeal
    session (LumiSeal only gets a random participant reference). The score is not stored here:
    the core records the result.
    """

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
                    status TEXT NOT NULL CHECK (status IN ('active', 'completed')),
                    messages TEXT NOT NULL,
                    session_url TEXT,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                )
                """
            )
            # Kolom tambahan (aditif): sapaan pembuka Lumi, disimpan terpisah dari transkrip LumiSeal.
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(certification_sessions)")}
            if "opening" not in columns:
                connection.execute("ALTER TABLE certification_sessions ADD COLUMN opening TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS certification_sessions_user "
                "ON certification_sessions (user_id, guide_version, status, expires_at)"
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
            status=row["status"], messages=json.loads(row["messages"]), session_url=row["session_url"],
            opening=json.loads(row["opening"]) if row["opening"] else None,
            expires_at=_parse(row["expires_at"]), created_at=_parse(row["created_at"]),
            updated_at=_parse(row["updated_at"]), completed_at=_parse(row["completed_at"]),
        )

    def add(self, record: SessionRecord) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "INSERT INTO certification_sessions (session_id, user_id, guide_version, status, messages, session_url, "
                "expires_at, created_at, updated_at, opening) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (record.session_id, record.user_id, record.guide_version, record.status, json.dumps(record.messages),
                 record.session_url, _stamp(record.expires_at), _stamp(record.created_at), _stamp(record.updated_at),
                 json.dumps(record.opening) if record.opening else None),
            )

    def find(self, session_id: str) -> SessionRecord | None:
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM certification_sessions WHERE session_id = ?", (session_id,)
            ).fetchone())

    def active_session(self, user_id: str, guide_version: str, now: datetime) -> SessionRecord | None:
        """The latest active, unexpired session of the account for this guide version."""
        with connection_to(self.db_path) as connection:
            return self._record(connection.execute(
                "SELECT * FROM certification_sessions WHERE user_id = ? AND guide_version = ? AND status = 'active' "
                "AND expires_at > ? ORDER BY updated_at DESC LIMIT 1",
                (user_id, guide_version, _stamp(now)),
            ).fetchone())

    def update_messages(self, session_id: str, messages: list[dict], at: datetime) -> None:
        """Store LumiSeal's transcript. An older copy (fewer messages) never replaces a newer one."""
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT messages FROM certification_sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row is None or len(json.loads(row["messages"])) > len(messages):
                return
            connection.execute(
                "UPDATE certification_sessions SET messages = ?, updated_at = ? WHERE session_id = ?",
                (json.dumps(messages), _stamp(at), session_id),
            )

    def complete(self, session_id: str, at: datetime) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute(
                "UPDATE certification_sessions SET status = 'completed', completed_at = COALESCE(completed_at, ?), "
                "updated_at = ? WHERE session_id = ?",
                (_stamp(at), _stamp(at), session_id),
            )
