import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from pathlib import Path
from uuid import UUID, uuid4

from src.config.database import connection_to

from .constants import REFRESH_TOKEN_BYTES, REFRESH_TOKEN_TTL_SECONDS
from .security import hash_secret_token, new_secret_token

logger = logging.getLogger("ruas")

REFRESH_TTL = timedelta(seconds=REFRESH_TOKEN_TTL_SECONDS)


def _stamp(moment: datetime) -> str:
    # One fixed-width UTC format so stored timestamps compare correctly as text.
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def revoke_all_for_user(connection: sqlite3.Connection, user_id: UUID, reason: str, now: datetime) -> int:
    """Revoke every still-active refresh token of an account inside the caller's transaction."""
    return connection.execute(
        "UPDATE refresh_tokens SET revoked_at = ?, revoked_reason = ? "
        "WHERE user_id = ? AND revoked_at IS NULL",
        (_stamp(now), reason, str(user_id)),
    ).rowcount


@dataclass(frozen=True)
class IssuedToken:
    token: str
    expires_at: datetime


class Rotation(Enum):
    ROTATED = "rotated"
    INVALID = "invalid"        # unknown, expired, revoked without being used, or account inactive
    REUSED = "reused"          # an already-rotated token came back: every token of the account revoked


@dataclass(frozen=True)
class RotationResult:
    outcome: Rotation
    user_id: UUID | None = None
    issued: IssuedToken | None = None


class RefreshTokenRepository:
    """Opaque refresh tokens, stored only as SHA-256 digests and rotated on every use.

    A login starts a session whose refresh tokens all share one absolute expiry, 30 days
    after the login: rotation hands out a new token with the same expiry. Because a whole
    session expires at once, expired rows can be deleted without losing the rotated
    ancestors that reuse detection needs while any token of that session is still alive.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def issue(self, user_id: UUID) -> IssuedToken | None:
        """Start a session for an active account; None if the account is not active.

        The insert re-checks is_active in the same write transaction, so a login racing an
        ADMIN block either lands before the block (and is revoked by it) or is refused.
        """
        now = datetime.now(UTC)
        issued = IssuedToken(new_secret_token(REFRESH_TOKEN_BYTES), now + REFRESH_TTL)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM refresh_tokens WHERE expires_at <= ?", (_stamp(now),))
            inserted = self._insert(connection, user_id, issued, now)
        return issued if inserted else None

    def rotate(self, token: str) -> RotationResult:
        """Exchange a refresh token for a new one.

        Only a token that was already rotated counts as reuse: it proves two parties held the
        same token. Tokens revoked by logout, by an ADMIN block or by an earlier reuse
        revocation were never used again, so they are simply invalid; treating them as reuse
        would let a stale device sign out the sessions the user created since.

        The write lock is taken up front, so two concurrent uses of one token are serialized:
        the first rotates it, the second sees it rotated. Outcomes are returned rather than
        raised so the revocations commit.
        """
        now = datetime.now(UTC)
        digest = hash_secret_token(token)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT t.id, t.user_id, t.expires_at, t.revoked_at, t.revoked_reason, u.is_active "
                "FROM refresh_tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = ?",
                (digest,),
            ).fetchone()
            if row is None:
                return RotationResult(Rotation.INVALID)
            user_id = UUID(row["user_id"])
            if row["revoked_reason"] == "rotated":
                revoked = revoke_all_for_user(connection, user_id, "reuse_detected", now)
                logger.warning(
                    "Refresh token reuse detected; revoked %d active token(s) for one account", revoked
                )
                return RotationResult(Rotation.REUSED, user_id)
            if row["revoked_at"] is not None or row["expires_at"] <= _stamp(now) or not row["is_active"]:
                return RotationResult(Rotation.INVALID, user_id)
            issued = IssuedToken(new_secret_token(REFRESH_TOKEN_BYTES), datetime.fromisoformat(row["expires_at"]))
            replacement_id = self._insert(connection, user_id, issued, now)
            connection.execute(
                "UPDATE refresh_tokens SET revoked_at = ?, revoked_reason = 'rotated', replaced_by = ? "
                "WHERE id = ?",
                (_stamp(now), replacement_id, row["id"]),
            )
        return RotationResult(Rotation.ROTATED, user_id, issued)

    def revoke(self, token: str) -> None:
        """Revoke one token on logout. Unknown or already revoked tokens are ignored."""
        with connection_to(self.db_path) as connection:
            connection.execute(
                "UPDATE refresh_tokens SET revoked_at = ?, revoked_reason = 'logout' "
                "WHERE token_hash = ? AND revoked_at IS NULL",
                (_stamp(datetime.now(UTC)), hash_secret_token(token)),
            )

    @staticmethod
    def _insert(connection: sqlite3.Connection, user_id: UUID, issued: IssuedToken, now: datetime) -> str | None:
        token_id = str(uuid4())
        inserted = connection.execute(
            "INSERT INTO refresh_tokens (id, user_id, token_hash, created_at, expires_at) "
            "SELECT ?, id, ?, ?, ? FROM users WHERE id = ? AND is_active = 1",
            (token_id, hash_secret_token(issued.token), _stamp(now), _stamp(issued.expires_at), str(user_id)),
        ).rowcount
        return token_id if inserted else None
