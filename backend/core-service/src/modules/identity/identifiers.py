import re

from .constants import EMAIL_MAX_LENGTH

# Practical address syntax (WHATWG form validation): one "@", a dotted domain of
# LDH labels. Deliverability is not checked; there is no email verification flow yet.
_EMAIL = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+"
)


def normalize_email(value: str) -> str:
    return value.strip().lower()


def is_valid_email(value: str) -> bool:
    return len(value) <= EMAIL_MAX_LENGTH and _EMAIL.fullmatch(value) is not None


def login_key(identifier: str) -> str:
    """The value an account lookup matches for a submitted login identifier.

    Emails are case-insensitive and stored lowercase, so they are normalized. Legacy usernames
    (which cannot contain "@") are matched exactly as typed.
    """
    stripped = identifier.strip()
    return normalize_email(stripped) if "@" in stripped else identifier
