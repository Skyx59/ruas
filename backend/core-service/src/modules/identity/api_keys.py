import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from enum import Enum
from math import ceil
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader

from src.config.database import connection_to
from src.modules.moderation.repository import record_action

from .constants import (
    API_KEY_BYTES,
    API_KEY_DAILY_QUOTA_BY_KIND,
    API_KEY_DISPLAY_PREFIX_LENGTH,
    API_KEY_PREFIX,
    API_QUOTA_UTC_OFFSET_HOURS,
)
from .models import ApiClient
from .security import hash_secret_token, new_secret_token

QUOTA_ZONE = timezone(timedelta(hours=API_QUOTA_UTC_OFFSET_HOURS))

CLIENT_COLUMNS = (
    "id, name, kind, key_prefix, scopes, daily_quota, usage_day, requests_today, total_requests, "
    "last_used_at, created_at, revoked_at"
)


def quota_day(now: datetime) -> str:
    return now.astimezone(QUOTA_ZONE).date().isoformat()


def quota_resets_at(now: datetime) -> datetime:
    """Next 00.00 WIB, when daily quotas start again."""
    local = now.astimezone(QUOTA_ZONE)
    return datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), QUOTA_ZONE)


def seconds_until_quota_reset(now: datetime) -> int:
    return max(1, ceil((quota_resets_at(now) - now).total_seconds()))


def _client(row: sqlite3.Row, today: str) -> ApiClient:
    data = dict(row)
    data["scopes"] = json.loads(data["scopes"])
    # The stored counter belongs to usage_day; on a later day nothing has been used yet.
    if data.pop("usage_day") != today:
        data["requests_today"] = 0
    return ApiClient.model_validate(data)


class Authorization(Enum):
    OK = "ok"
    INVALID = "invalid"
    FORBIDDEN = "forbidden"
    QUOTA_EXCEEDED = "quota_exceeded"


@dataclass(frozen=True)
class AuthorizationResult:
    outcome: Authorization
    client: ApiClient | None = None
    retry_after: int | None = None


class ApiClientRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create(
        self, *, name: str, kind: str, scopes: list[str], daily_quota: int | None,
        actor_id: UUID, reason: str,
    ) -> tuple[ApiClient, str]:
        now = datetime.now(UTC)
        key = new_secret_token(API_KEY_BYTES, API_KEY_PREFIX)
        client_id = str(uuid4())
        quota = daily_quota if daily_quota is not None else API_KEY_DAILY_QUOTA_BY_KIND[kind]
        with connection_to(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO api_clients
                (id, name, kind, key_prefix, key_hash, scopes, daily_quota, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    client_id, name, kind, key[:API_KEY_DISPLAY_PREFIX_LENGTH], hash_secret_token(key),
                    json.dumps(scopes), quota, str(actor_id), now.isoformat(timespec="microseconds"),
                ),
            )
            record_action(
                connection, actor_id=actor_id, action="api_key.create", target_type="api_client",
                target_id=client_id, reason=reason,
                details={"name": name, "kind": kind, "scopes": scopes, "daily_quota": quota}, at=now,
            )
            row = connection.execute(
                f"SELECT {CLIENT_COLUMNS} FROM api_clients WHERE id = ?", (client_id,)
            ).fetchone()
        return _client(row, quota_day(now)), key

    def list(self) -> list[ApiClient]:
        today = quota_day(datetime.now(UTC))
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                f"SELECT {CLIENT_COLUMNS} FROM api_clients ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [_client(row, today) for row in rows]

    def revoke(self, client_id: UUID, *, actor_id: UUID, reason: str) -> ApiClient | None:
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                f"UPDATE api_clients SET revoked_at = ?, revoked_by = ? "
                f"WHERE id = ? AND revoked_at IS NULL RETURNING {CLIENT_COLUMNS}",
                (now.isoformat(timespec="microseconds"), str(actor_id), str(client_id)),
            ).fetchone()
            if row is None:
                return None
            record_action(
                connection, actor_id=actor_id, action="api_key.revoke", target_type="api_client",
                target_id=str(client_id), reason=reason, at=now,
            )
        return _client(row, quota_day(now))

    def find_by_key(self, key: str) -> ApiClient | None:
        """The active client of a presented key, without counting a request (usage lookups)."""
        today = quota_day(datetime.now(UTC))
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                f"SELECT {CLIENT_COLUMNS} FROM api_clients WHERE key_hash = ? AND revoked_at IS NULL",
                (hash_secret_token(key),),
            ).fetchone()
        return None if row is None else _client(row, today)

    def authorize(self, key: str, scope: str) -> AuthorizationResult:
        """Check a presented key and count the request against today's quota.

        The quota check and the increment are one UPDATE, so concurrent requests cannot push
        a client past its quota. Requests refused for scope or quota are not counted.
        """
        now = datetime.now(UTC)
        today = quota_day(now)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                f"SELECT {CLIENT_COLUMNS} FROM api_clients WHERE key_hash = ? AND revoked_at IS NULL",
                (hash_secret_token(key),),
            ).fetchone()
            if row is None:
                return AuthorizationResult(Authorization.INVALID)
            if scope not in json.loads(row["scopes"]):
                return AuthorizationResult(Authorization.FORBIDDEN, _client(row, today))
            counted = connection.execute(
                f"""
                UPDATE api_clients SET
                    requests_today = CASE WHEN usage_day = :day THEN requests_today + 1 ELSE 1 END,
                    usage_day = :day,
                    total_requests = total_requests + 1,
                    last_used_at = :now
                WHERE id = :id AND revoked_at IS NULL
                  AND (usage_day IS NOT :day OR requests_today < daily_quota)
                RETURNING {CLIENT_COLUMNS}
                """,
                {"day": today, "now": now.isoformat(timespec="microseconds"), "id": row["id"]},
            ).fetchone()
            if counted is None and connection.execute(
                "SELECT revoked_at FROM api_clients WHERE id = ?", (row["id"],)
            ).fetchone()["revoked_at"] is not None:
                # Revoked between the lookup and the count.
                return AuthorizationResult(Authorization.INVALID)
        if counted is None:
            return AuthorizationResult(
                Authorization.QUOTA_EXCEEDED, _client(row, today), seconds_until_quota_reset(now)
            )
        return AuthorizationResult(Authorization.OK, _client(counted, today))


api_key_header = APIKeyHeader(name="X-API-Key", scheme_name="RuasApiKey", auto_error=False)


def require_api_key(scope: str) -> Callable[..., ApiClient]:
    """Dependency for endpoints served to API key holders (the API key scope layer)."""

    def authorize(request: Request, key: Annotated[str | None, Depends(api_key_header)]) -> ApiClient:
        if not key:
            raise HTTPException(401, "A valid API key is required.", headers={"WWW-Authenticate": "ApiKey"})
        result = request.app.state.api_client_repository.authorize(key, scope)
        match result.outcome:
            case Authorization.INVALID:
                raise HTTPException(401, "A valid API key is required.", headers={"WWW-Authenticate": "ApiKey"})
            case Authorization.FORBIDDEN:
                raise HTTPException(403, "This API key does not include the required scope.")
            case Authorization.QUOTA_EXCEEDED:
                raise HTTPException(
                    429, "Daily API quota exceeded.", headers={"Retry-After": str(result.retry_after)}
                )
        return result.client

    return authorize
