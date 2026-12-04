from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, Field

from .constants import DEFAULT_TIER, TIER_WEIGHTS

Tier = Literal["baru", "tersertifikasi", "terpercaya"]


class Certification(BaseModel):
    status: Literal["not_certified", "certified", "failed"]
    guide_version: str | None = None
    score: float | None = Field(default=None, ge=0, le=100)
    completed_at: datetime | None = None
    retry_available_at: datetime | None = None


class ContributorStanding(BaseModel):
    tier: Tier
    weight: float
    certification: Certification


class StandingProvider(Protocol):
    def standing_for(self, user_id: UUID) -> ContributorStanding: ...


class DefaultStanding:
    """Standing used until the credibility rules exist (Phase 3).

    No certification records exist yet, so every account is reported truthfully as an
    uncertified "baru" contributor with the base weight.
    """

    def standing_for(self, user_id: UUID) -> ContributorStanding:
        return ContributorStanding(
            tier=DEFAULT_TIER,
            weight=TIER_WEIGHTS[DEFAULT_TIER],
            certification=Certification(status="not_certified"),
        )
