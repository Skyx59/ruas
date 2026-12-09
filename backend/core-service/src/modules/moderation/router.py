from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import UUID4, BaseModel, Field

from src.config.database import connection_to
from src.middleware.errors import ErrorResponse
from src.modules.credibility.constants import DISPUTED_RATIO_LIMIT
from src.modules.credibility.standing import Tier
from src.modules.identity.dependencies import CurrentUser, require_roles
from src.modules.identity.models import Role
from src.modules.road_conditions.models import Incident

from .constants import QUEUE_LIMIT, RISKY_ACCOUNT_MIN_REPORTS

router = APIRouter(
    prefix="/admin",
    tags=["Administration"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
    responses={status: {"model": ErrorResponse} for status in (401, 403)},
)


class RiskyAccount(BaseModel):
    id: UUID4
    display_name: str | None
    email: str | None
    is_active: bool
    level: Tier
    reports: int
    supported: int
    refuted: int
    refuted_ratio: float


class ModerationQueue(BaseModel):
    disputed: list[Incident] = Field(description="Incidents waiting for an ADMIN decision, latest activity first")
    risky_accounts: list[RiskyAccount] = Field(description="Accounts whose refuted ratio reached the threshold, highest first")
    refuted_ratio_threshold: float
    min_reports: int


@router.get("/moderation-queue")
def moderation_queue(request: Request, admin: CurrentUser) -> ModerationQueue:
    """What needs an ADMIN: disputed incidents, and accounts with many refuted reports (candidates
    for spam removal or blocking). Both are computed when requested; nothing is stored."""
    state = request.app.state
    disputed = state.road_conditions.list_incidents(statuses=("disputed",), limit=QUEUE_LIMIT, offset=0, user_id=admin.id)
    with connection_to(state.road_conditions.db_path) as connection:
        owners = [row[0] for row in connection.execute(
            "SELECT owner_id FROM road_reports WHERE incident_id IS NOT NULL AND owner_id IS NOT NULL "
            "GROUP BY owner_id HAVING COUNT(*) >= ?", (RISKY_ACCOUNT_MIN_REPORTS,),
        )]
    risky = []
    for owner in owners:
        standing, record = state.credibility.assess(UUID(owner))
        if record.disputed_ratio < DISPUTED_RATIO_LIMIT:
            continue
        user = state.user_repository.find_user(UUID(owner))
        if user is None:
            continue
        risky.append(RiskyAccount(
            id=user.id, display_name=user.display_name, email=user.email, is_active=user.is_active, level=standing.tier,
            reports=record.reports, supported=record.supported, refuted=record.disputed, refuted_ratio=record.disputed_ratio,
        ))
    risky.sort(key=lambda account: (-account.refuted_ratio, -account.refuted))
    return ModerationQueue(
        disputed=disputed, risky_accounts=risky[:QUEUE_LIMIT],
        refuted_ratio_threshold=DISPUTED_RATIO_LIMIT, min_reports=RISKY_ACCOUNT_MIN_REPORTS,
    )
