import json
import sqlite3
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4


def record_action(
    connection: sqlite3.Connection,
    *,
    actor_id: UUID,
    action: str,
    target_type: str,
    target_id: str,
    reason: str,
    details: dict[str, Any] | None = None,
    at: datetime | None = None,
) -> str:
    """Append one ADMIN action to moderation_logs inside the caller's transaction.

    Callers pass the connection that performs the action itself, so the change and its log
    entry commit or roll back together.
    """
    log_id = str(uuid4())
    connection.execute(
        """
        INSERT INTO moderation_logs (id, actor_id, action, target_type, target_id, reason, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            log_id, str(actor_id), action, target_type, target_id, reason,
            json.dumps(details, sort_keys=True) if details is not None else None,
            (at or datetime.now(UTC)).isoformat(timespec="microseconds"),
        ),
    )
    return log_id
