from typing import Annotated

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import UUID4

from src.middleware.errors import ErrorResponse
from src.modules.identity.dependencies import USER_ONLY, CurrentUser, OptionalUser, require_roles
from src.modules.identity.models import Role

from .constants import ACTIVE_STATUSES
from .models import (
    ConfirmationCreate,
    Incident,
    IncidentDetail,
    IncidentPage,
    IncidentReport,
    IncidentResolution,
    IncidentStatus,
    IncidentType,
    Reporter,
)
from .queries import Area, Limit, Offset, area, raise_for, require_witness
from .router import Service

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.get("", responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}})
def list_incidents(
    service: Service,
    user: OptionalUser,
    where: Annotated[Area, Depends(area)],
    type: Annotated[IncidentType | None, Query(description="Incident type filter")] = None,
    status: Annotated[
        list[IncidentStatus] | None,
        Query(description="Repeat to include several statuses. Default: the active ones "
                          "(unconfirmed, confirmed, verified, disputed)."),
    ] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> IncidentPage:
    """Incidents with their computed status. With lat/lon they are sorted by distance,
    otherwise by latest activity. `can_confirm` is filled when an access token is sent."""
    items = service.list_incidents(
        statuses=tuple(status) if status else ACTIVE_STATUSES, limit=limit, offset=offset,
        latitude=where.latitude, longitude=where.longitude, radius=where.radius, incident_type=type,
        user_id=user.id if user else None,
    )
    return IncidentPage(items=items, limit=limit, offset=offset)


@router.get("/{incident_id}", responses={status: {"model": ErrorResponse} for status in (401, 404)})
def get_incident(incident_id: UUID4, request: Request, service: Service, user: OptionalUser) -> IncidentDetail:
    """One incident with its reports. Reporter identity (display name, tier, refuted ratio) is
    added only for ADMIN requests; public and USER responses never identify reporters. With an
    access token, `is_mine` marks the caller's own reports."""
    incident = service.get_incident(incident_id, user.id if user else None)
    if incident is None:
        raise HTTPException(404, "Incident not found.")
    rows = service.incident_reports(incident_id)
    reporters: dict[str, Reporter] = {}
    if user is not None and user.role is Role.ADMIN:
        owners = sorted({row["owner_id"] for row in rows if row["owner_id"]})
        names = request.app.state.user_repository.display_names(owners)
        for owner in owners:
            standing, record = request.app.state.credibility.assess(UUID(owner))
            reporters[owner] = Reporter(id=owner, display_name=names.get(owner), level=standing.tier,
                                        refuted_ratio=record.disputed_ratio)
    reports = [IncidentReport(
        id=row["id"], created_at=row["created_at"], severity=row["severity"], description=row["description"],
        has_photo=row["photo_bytes"] is not None and incident.status in ACTIVE_STATUSES, reporter=reporters.get(row["owner_id"]),
        is_mine=user is not None and row["owner_id"] == str(user.id),
    ) for row in rows]
    return IncidentDetail(**incident.model_dump(), reports=reports)


@router.post(
    "/{incident_id}/confirmations",
    dependencies=[USER_ONLY],
    responses={status: {"model": ErrorResponse} for status in (401, 403, 404, 409, 422, 429)},
)
def confirm_incident(incident_id: UUID4, payload: ConfirmationCreate, service: Service, user: CurrentUser) -> Incident:
    """Say whether the incident is still happening ("ongoing") or over ("cleared").

    USER accounts only, from within 300 m of the incident (GPS fix in `position`, plus its
    accuracy; not stored). One confirmation per account per incident; sending again replaces it.
    Accounts that reported the incident cannot confirm it. Limited to 30 per hour.
    """
    incident = service.get_incident(incident_id, user.id)
    if incident is None:
        raise HTTPException(404, "Incident not found.")
    require_witness(payload.position, incident.latitude, incident.longitude)
    result = service.confirm(incident_id, user.id, payload.state)
    raise_for(result)
    return result.value


@router.patch(
    "/{incident_id}/resolution",
    summary="Decide a disputed incident (ADMIN)",
    dependencies=[Depends(require_roles(Role.ADMIN))],
    responses={status: {"model": ErrorResponse} for status in (401, 403, 404, 409, 422)},
)
def resolve_incident(incident_id: UUID4, payload: IncidentResolution, request: Request, service: Service, admin: CurrentUser) -> Incident:
    """Decide a disputed incident as still happening ("confirmed") or over ("resolved").
    Only disputed incidents qualify; moderators cannot mark incidents verified. Photos of an
    incident decided over are deleted."""
    result = service.resolve(incident_id, admin_id=admin.id, decision=payload.decision, reason=payload.reason)
    raise_for(result)
    if result.value.status not in ACTIVE_STATUSES:
        request.app.state.photos.prune()
    return result.value
