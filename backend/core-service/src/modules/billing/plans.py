from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel

from src.config.database import connection_to

from .constants import DEFAULT_PLAN, PLAN_PLUS


class PlanSummary(BaseModel):
    code: Literal["gratis", "plus"]
    active_until: datetime | None = None


class PlanProvider(Protocol):
    def plan_for(self, user_id: UUID) -> PlanSummary: ...


class DefaultPlans:
    """Every account on the gratis plan (no subscriptions)."""

    def plan_for(self, user_id: UUID) -> PlanSummary:
        return PlanSummary(code=DEFAULT_PLAN)


class SubscriptionPlans:
    """Plan of an account from its paid Plus periods, evaluated when read."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def plan_for(self, user_id: UUID) -> PlanSummary:
        now = datetime.now(UTC).isoformat(timespec="microseconds")
        with connection_to(self.db_path) as connection:
            until = connection.execute(
                "SELECT MAX(ends_at) FROM subscriptions WHERE user_id = ? AND ends_at > ?", (str(user_id), now)
            ).fetchone()[0]
        if until is None:
            return PlanSummary(code=DEFAULT_PLAN)
        return PlanSummary(code=PLAN_PLUS, active_until=datetime.fromisoformat(until))
