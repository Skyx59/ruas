"""Operator commands for RUAS accounts.

    python -m src.modules.identity.cli <username> [--role USER|ADMIN] [--email ...] [--display-name ...]
    python -m src.modules.identity.cli reset-password <account> --admin <admin account> --reason "..."

Accounts are addressed by email or by the username of an account created before emails.
"""
import argparse
import re
import sqlite3
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID

from src.config.database import initialize_database
from src.config.settings import Settings
from src.modules.moderation.constants import REASON_MAX_LENGTH, REASON_MIN_LENGTH

from .constants import DISPLAY_NAME_MAX_LENGTH, DISPLAY_NAME_MIN_LENGTH, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from .identifiers import is_valid_email, normalize_email
from .models import Role
from .repository import UserRepository
from .security import PASSWORD_HASHER

RESET_COMMAND = "reset-password"


def _read_password(parser: argparse.ArgumentParser, prompt: str = "Password: ") -> str:
    if not sys.stdin.isatty():
        parser.error("Run this command in an interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            password = getpass(prompt)
            confirmation = getpass("Confirm password: ")
        except (EOFError, GetPassWarning, KeyboardInterrupt):
            parser.exit(1, "Password input cancelled or terminal echo could not be disabled.\n")
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH or password != confirmation:
        parser.error(f"Use a matching password of {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} characters.")
    return password


def _repository() -> UserRepository:
    settings = Settings.from_environment()
    initialize_database(settings.db_path)
    return UserRepository(settings.db_path)


def create_account(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Create a RUAS account in the configured database.")
    parser.add_argument("username", help="3–64 ASCII letters, digits, dots, underscores or hyphens")
    parser.add_argument("--role", choices=[role.value for role in Role], default=Role.USER.value)
    parser.add_argument("--email", help="Login email for the account (stored lowercase, must be unique)")
    parser.add_argument("--display-name", help=f"Account name shown to its owner and ADMINs ({DISPLAY_NAME_MIN_LENGTH}–{DISPLAY_NAME_MAX_LENGTH} characters)")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,64}", args.username) or args.username == RESET_COMMAND:
        parser.error("Invalid username format.")
    email = None
    if args.email is not None:
        email = normalize_email(args.email)
        if not is_valid_email(email):
            parser.error("Invalid email format.")
    display_name = args.display_name.strip() if args.display_name is not None else None
    if display_name is not None and not DISPLAY_NAME_MIN_LENGTH <= len(display_name) <= DISPLAY_NAME_MAX_LENGTH:
        parser.error(f"Display name must be {DISPLAY_NAME_MIN_LENGTH}–{DISPLAY_NAME_MAX_LENGTH} characters.")
    password = _read_password(parser)

    repository = _repository()
    if email is not None and repository.email_exists(email):
        parser.exit(1, "Email already exists.\n")
    try:
        user = repository.create(args.username, PASSWORD_HASHER.hash(password), Role(args.role), email=email, display_name=display_name)
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        field = "Email" if "users.email" in str(exc) else "Username"
        parser.exit(1, f"{field} already exists.\n")
    print(f"Created {user.role.value} account: {user.username}" + (f" <{user.email}>" if user.email else ""))


def reset_password(argv: list[str]) -> None:
    """Set a new password for an account whose owner forgot it. There is no email reset: an
    ADMIN verifies the owner outside RUAS, runs this on the server, and hands the new password
    over through a safe channel. Every session of the account is signed out and the reset is
    recorded in moderation_logs with the ADMIN and the reason."""
    parser = argparse.ArgumentParser(prog=f"cli {RESET_COMMAND}", description="Reset the password of a RUAS account (ADMIN only).")
    parser.add_argument("account", help="Email (or legacy username) of the account to reset")
    parser.add_argument("--admin", required=True, help="Email (or legacy username) of the active ADMIN performing the reset")
    parser.add_argument("--reason", required=True, help=f"Why the reset is done ({REASON_MIN_LENGTH}–{REASON_MAX_LENGTH} characters)")
    args = parser.parse_args(argv)
    reason = args.reason.strip()
    if not REASON_MIN_LENGTH <= len(reason) <= REASON_MAX_LENGTH:
        parser.error(f"Reason must be {REASON_MIN_LENGTH}–{REASON_MAX_LENGTH} characters.")

    repository = _repository()
    admin_row = repository.find_credentials(args.admin)
    admin = repository.find_user(UUID(admin_row["id"])) if admin_row is not None else None
    if admin is None or admin.role is not Role.ADMIN or not admin.is_active:
        parser.exit(1, "--admin must be an active ADMIN account.\n")
    target_row = repository.find_credentials(args.account)
    if target_row is None:
        parser.exit(1, "Account not found.\n")
    password = _read_password(parser, "New password: ")
    revoked = repository.set_password(UUID(target_row["id"]), PASSWORD_HASHER.hash(password), actor_id=admin.id, reason=reason)
    if revoked is None:
        parser.exit(1, "Account not found.\n")
    print(f"Password reset for {args.account}; {revoked} session(s) signed out. Recorded in moderation_logs.")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == RESET_COMMAND:
        reset_password(argv[1:])
    else:
        create_account(argv)


if __name__ == "__main__":
    main()
