from dataclasses import dataclass, field
from datetime import datetime

from .constants import (
    CONFIRM_MIN_ACCOUNTS,
    CONFIRM_MIN_WEIGHT,
    DISPUTE_MIN_WEIGHT_EACH_SIDE,
    INCIDENT_TTL,
    RESOLVE_MIN_ACCOUNTS,
    VERIFY_MIN_ACCOUNTS,
    VERIFY_MIN_TRUSTED_ACCOUNTS,
    VERIFY_MIN_WEIGHT,
)


@dataclass(frozen=True)
class Voice:
    """One account's contribution: its current weight and whether it is Terpercaya."""

    weight: float
    trusted: bool
    at: datetime


@dataclass
class IncidentFacts:
    incident_type: str
    admin_decision: str | None            # None, "confirmed" or "resolved"
    reporters: dict[str, Voice] = field(default_factory=dict)        # latest visible report per account
    ongoing: dict[str, Voice] = field(default_factory=dict)          # "ongoing" confirmations
    cleared: dict[str, Voice] = field(default_factory=dict)          # "cleared" confirmations
    flood_corroborated: bool = False
    # Latest moment each confirming account said "ongoing", kept even if it later switched to
    # "cleared": validity counts from the last "ongoing" confirmation that was given.
    ongoing_moments: dict[str, datetime] = field(default_factory=dict)


@dataclass(frozen=True)
class Evaluation:
    status: str
    ongoing_weight: float
    cleared_weight: float
    ongoing_accounts: int
    cleared_accounts: int
    last_activity_at: datetime | None
    expires_at: datetime | None


def evaluate(facts: IncidentFacts, now: datetime) -> Evaluation:
    """Apply the status rules in their fixed order.

    1. resolved   ADMIN decided the disputed incident is over
    2. expired    the validity window has passed
    3. confirmed  ADMIN decided the disputed incident is still happening
    4. disputed   both sides weigh at least 3
    5. resolved   cleared weight >= ongoing weight, from at least 2 accounts
    6. verified   ongoing weight >= 5 from >= 3 accounts incl. >= 1 Terpercaya,
                  or (flood only) a PetaBencana report within 300 m and 1 hour
    7. confirmed  ongoing weight >= 3 from >= 2 accounts
    8. unconfirmed
    """
    # Reporters cannot confirm their own incident; a confirmation left before reporting is ignored.
    ongoing_side = dict(facts.reporters)
    for account, voice in facts.ongoing.items():
        ongoing_side.setdefault(account, voice)
    cleared_side = {account: voice for account, voice in facts.cleared.items() if account not in facts.reporters}

    ongoing_weight = round(sum(voice.weight for voice in ongoing_side.values()), 4)
    cleared_weight = round(sum(voice.weight for voice in cleared_side.values()), 4)
    ongoing_accounts, cleared_accounts = len(ongoing_side), len(cleared_side)
    trusted_accounts = sum(1 for voice in ongoing_side.values() if voice.trusted)

    # Validity restarts from the latest report or "ongoing" confirmation.
    activity = [voice.at for voice in facts.reporters.values()]
    activity += [voice.at for account, voice in facts.ongoing.items() if account not in facts.reporters]
    activity += [at for account, at in facts.ongoing_moments.items() if account not in facts.reporters]
    last_activity = max(activity) if activity else None
    expires_at = last_activity + INCIDENT_TTL[facts.incident_type] if last_activity else None

    def result(status: str) -> Evaluation:
        return Evaluation(
            status, ongoing_weight, cleared_weight, ongoing_accounts, cleared_accounts, last_activity, expires_at
        )

    if facts.admin_decision == "resolved":
        return result("resolved")
    if expires_at is None or now >= expires_at:
        return result("expired")
    if facts.admin_decision == "confirmed":
        return result("confirmed")
    if ongoing_weight >= DISPUTE_MIN_WEIGHT_EACH_SIDE and cleared_weight >= DISPUTE_MIN_WEIGHT_EACH_SIDE:
        return result("disputed")
    if cleared_accounts >= RESOLVE_MIN_ACCOUNTS and cleared_weight >= ongoing_weight:
        return result("resolved")
    if (
        ongoing_weight >= VERIFY_MIN_WEIGHT
        and ongoing_accounts >= VERIFY_MIN_ACCOUNTS
        and trusted_accounts >= VERIFY_MIN_TRUSTED_ACCOUNTS
    ) or (facts.incident_type == "flood" and facts.flood_corroborated):
        return result("verified")
    if ongoing_weight >= CONFIRM_MIN_WEIGHT and ongoing_accounts >= CONFIRM_MIN_ACCOUNTS:
        return result("confirmed")
    return result("unconfirmed")
