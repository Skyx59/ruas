import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from src.config.database import connection_to
from src.modules.moderation.repository import record_action

from .identifiers import login_key
from .models import Role, User
from .tokens import revoke_all_for_user

USER_COLUMNS = "id, username, email, display_name, role, is_active, created_at"


class UserRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create(self, username: str, password_hash: str, role: Role, email: str | None = None,
               display_name: str | None = None) -> User:
        user = User(
            id=uuid4(), username=username, email=email, display_name=display_name, role=role, is_active=True,
            created_at=datetime.now(UTC),
        )
        with connection_to(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO users (id, username, email, display_name, password_hash, role, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(user.id), username, email, display_name, password_hash, role.value, 1,
                    user.created_at.isoformat(),
                ),
            )
        return user

    def set_display_name(self, user_id: UUID, display_name: str) -> User | None:
        with connection_to(self.db_path) as connection:
            connection.execute("UPDATE users SET display_name = ? WHERE id = ?", (display_name, str(user_id)))
        return self.find_user(user_id)

    def display_names(self, user_ids: list[str]) -> dict[str, str | None]:
        if not user_ids:
            return {}
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                f"SELECT id, display_name FROM users WHERE id IN ({','.join('?' * len(user_ids))})", user_ids
            ).fetchall()
        return {row["id"]: row["display_name"] for row in rows}

    def password_hash_for(self, user_id: UUID) -> str | None:
        with connection_to(self.db_path) as connection:
            row = connection.execute("SELECT password_hash FROM users WHERE id = ?", (str(user_id),)).fetchone()
        return row["password_hash"] if row is not None else None

    def set_password(self, user_id: UUID, password_hash: str, *, actor_id: UUID | None = None,
                     reason: str | None = None) -> int | None:
        """Store a new password hash and revoke every refresh token of the account in one
        transaction, so every session must log in again with the new password.

        Without an actor this is the owner's own change. With an ADMIN actor (the reset-password
        CLI) the reset and its reason are written to moderation_logs in the same transaction.
        Returns the number of revoked refresh tokens, or None if the account does not exist.
        """
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            updated = connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, str(user_id))
            ).rowcount
            if not updated:
                return None
            revoked = revoke_all_for_user(
                connection, user_id, "password_reset" if actor_id else "password_changed", now
            )
            if actor_id is not None:
                record_action(
                    connection, actor_id=actor_id, action="user.password_reset", target_type="user",
                    target_id=str(user_id), reason=reason or "", details={"refresh_tokens_revoked": revoked}, at=now,
                )
        return revoked

    def email_exists(self, email: str) -> bool:
        with connection_to(self.db_path) as connection:
            return connection.execute(
                "SELECT 1 FROM users WHERE email = ? OR username = ?", (email, email)
            ).fetchone() is not None

    def find_credentials(self, identifier: str) -> sqlite3.Row | None:
        key = login_key(identifier)
        column = "email" if "@" in key else "username"
        with connection_to(self.db_path) as connection:
            return connection.execute(
                f"SELECT id, password_hash, is_active FROM users WHERE {column} = ?", (key,)
            ).fetchone()

    def find_user(self, user_id: UUID) -> User | None:
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (str(user_id),)
            ).fetchone()
        return User.model_validate(dict(row)) if row is not None else None

    def set_active(self, user_id: UUID, active: bool, *, actor_id: UUID, reason: str) -> User | None:
        """Block or reactivate an account; the change and its moderation log commit together.

        Blocking also revokes every refresh token, so the account cannot mint new access
        tokens; existing access tokens already fail because each request re-reads is_active.
        A request that does not change the status records nothing.
        """
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (str(user_id),)
            ).fetchone()
            if row is None:
                return None
            if bool(row["is_active"]) == active:
                return User.model_validate(dict(row))
            connection.execute(
                "UPDATE users SET is_active = ? WHERE id = ?", (int(active), str(user_id))
            )
            revoked = 0 if active else revoke_all_for_user(connection, user_id, "account_blocked", now)
            record_action(
                connection, actor_id=actor_id, action="user.activate" if active else "user.block",
                target_type="user", target_id=str(user_id), reason=reason,
                details={"refresh_tokens_revoked": revoked}, at=now,
            )
            updated = connection.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (str(user_id),)
            ).fetchone()
        return User.model_validate(dict(updated))
