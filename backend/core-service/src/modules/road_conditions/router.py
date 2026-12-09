from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import UUID4

from src.middleware.errors import ErrorResponse
from src.modules.identity.dependencies import USER_ONLY, CurrentUser, require_roles
from src.modules.identity.models import Role

from .models import WITNESS_RULES, IncidentType, ReportCreate, ReportModeration, ReportPage, RoadReport, WitnessRules
from .queries import Area, Limit, Offset, area, raise_for, require_witness
from .service import RoadConditionService

router = APIRouter(prefix="/road-reports", tags=["Road reports"])


def get_service(request: Request) -> RoadConditionService:
    return request.app.state.road_conditions


Service = Annotated[RoadConditionService, Depends(get_service)]


@router.post(
    "",
    status_code=201,
    dependencies=[USER_ONLY],
    responses={
        **{status: {"model": ErrorResponse} for status in (401, 403, 422, 429)},
        201: {
            "headers": {
                "Location": {"schema": {"type": "string"}, "description": "Path of the created report"},
                "RateLimit-Limit": {"schema": {"type": "integer"}, "description": "Reports allowed per hour for your tier"},
                "RateLimit-Remaining": {"schema": {"type": "integer"}, "description": "Reports left in the current hour"},
            }
        },
    },
)
def create_report(payload: ReportCreate, response: Response, service: Service, user: CurrentUser) -> RoadReport:
    """Submit a report (USER accounts; ADMIN accounts only moderate). The reporter's GPS fix in
    `position` must be within 300 m of the report point plus its accuracy, and is not stored.
    The report joins the nearest active incident of the same type within 150 m, or starts a new
    incident; `incident_id` names it."""
    require_witness(payload.position, payload.latitude, payload.longitude)
    result = service.create_report(user.id, payload)
    if result.limit is not None:
        response.headers["RateLimit-Limit"] = str(result.limit)
        response.headers["RateLimit-Remaining"] = str(result.remaining)
    raise_for(result)
    response.headers["Location"] = f"/api/road-reports/{result.value.id}"
    return result.value


@router.get("", responses={422: {"model": ErrorResponse}})
def list_reports(
    service: Service,
    where: Annotated[Area, Depends(area)],
    type: Annotated[IncidentType | None, Query(description="Incident type filter")] = None,
    since: Annotated[
        datetime | None, Query(description="Only reports created at or after this time (UTC when no offset is given)")
    ] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> ReportPage:
    if since is not None and since.tzinfo is None:
        since = since.replace(tzinfo=UTC)  # never depend on the server's local timezone
    items = service.list_reports(
        limit=limit, offset=offset, latitude=where.latitude, longitude=where.longitude, radius=where.radius,
        incident_type=type, since=since,
    )
    return ReportPage(items=items, limit=limit, offset=offset)


@router.get("/rules")
def witness_rules() -> WitnessRules:
    """How near a sender must be to report or confirm, so the app can guide them before sending."""
    return WITNESS_RULES


@router.get("/mine", responses={401: {"model": ErrorResponse}})
def list_my_reports(service: Service, user: CurrentUser, limit: Limit = 20, offset: Offset = 0) -> ReportPage:
    return ReportPage(items=service.list_reports(limit=limit, offset=offset, owner_id=user.id), limit=limit, offset=offset)


@router.get("/{report_id}", responses={404: {"model": ErrorResponse}})
def get_report(report_id: UUID4, service: Service) -> RoadReport:
    report = service.get_report(report_id)
    if report is None:
        raise HTTPException(404, "Road report not found.")
    return report


@router.patch(
    "/{report_id}/moderation",
    status_code=204,
    summary="Remove a spam report (ADMIN)",
    dependencies=[Depends(require_roles(Role.ADMIN))],
    responses={status: {"model": ErrorResponse} for status in (401, 403, 404, 409, 422)},
)
def moderate_report(report_id: UUID4, payload: ReportModeration, service: Service, admin: CurrentUser) -> Response:
    """Mark a report as spam. It disappears from public reads and stops counting toward its
    incident. The reason is recorded in the moderation log."""
    raise_for(service.moderate_report(report_id, moderator_id=admin.id, reason=payload.reason))
    return Response(status_code=204)
