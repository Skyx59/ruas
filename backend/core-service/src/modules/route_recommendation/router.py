from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import APIKeyHeader
from pydantic import UUID4

from src.middleware.errors import ErrorResponse
from src.modules.environment.http import SourceError
from src.modules.identity.api_keys import Authorization
from src.modules.identity.constants import SCOPE_RISK_READ
from src.modules.identity.dependencies import USER_ONLY, CurrentUser, OptionalUser
from src.modules.road_conditions.constants import DEFAULT_SEARCH_RADIUS_METERS, MAX_SEARCH_RADIUS_METERS
from src.openapi_docs import SAMPLE_LAT, SAMPLE_LON, sample

from .models import (
    AlertList,
    Place,
    RoadRisk,
    RouteEvaluation,
    RouteRequest,
    RunningAssessment,
    RunningRequest,
    SavedRoute,
    SavedRouteCreate,
    SavedRouteList,
)
from .ors import RouteNotFound
from .service import PlanRequired, RouteService, SavedRouteLimit

router = APIRouter(tags=["Route recommendation"])
risk_api_key = APIKeyHeader(name="X-API-Key", scheme_name="RuasApiKey", auto_error=False)


def get_service(request: Request) -> RouteService:
    return request.app.state.routes


Service = Annotated[RouteService, Depends(get_service)]
ERRORS = {status: {"model": ErrorResponse} for status in (401, 403, 404, 422, 503)}


def _utc(moment: datetime | None) -> datetime:
    if moment is None:
        return datetime.now(UTC)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


@router.get("/places/search", responses=ERRORS)
def search_places(
    service: Service,
    user: CurrentUser,
    q: Annotated[str, Query(min_length=2, max_length=200, openapi_examples=sample("Gedung Sate"))],
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
) -> list[Place]:
    """Place search in Indonesia (openrouteservice geocoding), optionally biased toward lat/lon."""
    try:
        places = service.ors.search(q, (lat, lon) if lat is not None and lon is not None else None)
    except SourceError:
        raise HTTPException(503, "Place search is unavailable right now.") from None
    return [Place(label=p.label, latitude=p.latitude, longitude=p.longitude) for p in places]


@router.get("/places/autocomplete", responses=ERRORS)
def autocomplete_places(
    service: Service,
    user: CurrentUser,
    q: Annotated[str, Query(min_length=3, max_length=200, openapi_examples=sample("Stasiun Band"))],
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
) -> list[Place]:
    """Suggestions while typing (openrouteservice autocomplete, for partial text), up to 5,
    optionally biased toward lat/lon. Same shape as /places/search; cached for 5 minutes."""
    try:
        places = service.ors.autocomplete(q, (lat, lon) if lat is not None and lon is not None else None)
    except SourceError:
        raise HTTPException(503, "Place search is unavailable right now.") from None
    return [Place(label=p.label, latitude=p.latitude, longitude=p.longitude) for p in places]


@router.post("/routes/evaluate", responses=ERRORS)
def evaluate_routes(payload: RouteRequest, service: Service, user: OptionalUser) -> RouteEvaluation:
    """Alternative routes from openrouteservice, each with ETA and distance from ORS (no fixed
    minutes added), a risk score and level, the hazards passed, reasons and data freshness.
    High-severity obstacles count as closed roads: their area is avoided and ORS asked again."""
    try:
        return service.evaluate(payload, user.id if user else None)
    except PlanRequired as exc:
        raise HTTPException(403, str(exc)) from None
    except RouteNotFound:
        raise HTTPException(404, "No route was found between these points.") from None
    except SourceError:
        raise HTTPException(503, "The routing service is unavailable right now.") from None


@router.get("/road-risks", responses={**ERRORS, 429: {"model": ErrorResponse}})
def road_risks(
    request: Request,
    service: Service,
    user: OptionalUser,
    lat: Annotated[float, Query(ge=-90, le=90, openapi_examples=sample(SAMPLE_LAT, "Bandung"))],
    lon: Annotated[float, Query(ge=-180, le=180, openapi_examples=sample(SAMPLE_LON, "Bandung"))],
    api_key: Annotated[str | None, Depends(risk_api_key)] = None,
    radius: Annotated[float, Query(gt=0, le=MAX_SEARCH_RADIUS_METERS)] = DEFAULT_SEARCH_RADIUS_METERS,
    at: Annotated[datetime | None, Query(description="Default now; UTC when no offset is given")] = None,
) -> RoadRisk:
    """Road risk around a point (Risk API). Use a RUAS access token or an X-API-Key with the
    risk:read scope; API key calls count toward the daily quota only after the request is valid."""
    if api_key:
        result = request.app.state.api_client_repository.authorize(api_key, SCOPE_RISK_READ)
        if result.outcome is Authorization.INVALID:
            raise HTTPException(401, "A valid API key is required.", headers={"WWW-Authenticate": "ApiKey"})
        if result.outcome is Authorization.FORBIDDEN:
            raise HTTPException(403, "This API key does not include the required scope.")
        if result.outcome is Authorization.QUOTA_EXCEEDED:
            raise HTTPException(429, "Daily API quota exceeded.", headers={"Retry-After": str(result.retry_after)})
    elif user is None:
        raise HTTPException(401, "An access token or API key is required.", headers={"WWW-Authenticate": "Bearer"})
    return service.road_risk(lat, lon, radius, _utc(at))


@router.get("/saved-routes", dependencies=[USER_ONLY], responses=ERRORS)
def list_saved_routes(service: Service, user: CurrentUser) -> SavedRouteList:
    return SavedRouteList(items=service.list_saved(user.id), limit=service.saved_route_limit(user.id))


@router.post("/saved-routes", status_code=201, dependencies=[USER_ONLY], responses=ERRORS)
def save_route(payload: SavedRouteCreate, service: Service, user: CurrentUser) -> SavedRoute:
    """Save a route. Gratis allows 1 saved route, Plus 10."""
    try:
        return service.save(user.id, payload)
    except SavedRouteLimit as exc:
        raise HTTPException(403, f"Your plan allows {exc.args[0]} saved route(s).") from None


@router.delete("/saved-routes/{route_id}", status_code=204, dependencies=[USER_ONLY], responses=ERRORS)
def delete_saved_route(route_id: UUID4, service: Service, user: CurrentUser) -> Response:
    if not service.delete_saved(user.id, route_id):
        raise HTTPException(404, "Saved route not found.")
    return Response(status_code=204)


@router.get("/alerts", dependencies=[USER_ONLY], responses=ERRORS)
def alerts(service: Service, user: CurrentUser) -> AlertList:
    """Plus only, computed on request: saved routes whose best route is at Sedang or Tinggi risk."""
    try:
        return AlertList(items=service.alerts(user.id))
    except PlanRequired as exc:
        raise HTTPException(403, str(exc)) from None
    except RouteNotFound:
        raise HTTPException(404, "A saved route can no longer be routed.") from None
    except SourceError:
        raise HTTPException(503, "The routing service is unavailable right now.") from None


@router.post("/running/assess", dependencies=[USER_ONLY], responses=ERRORS)
def assess_running(payload: RunningRequest, service: Service, user: CurrentUser) -> RunningAssessment:
    """Risk of a run: the area within half the average distance at the run time, other hours of
    the same day with lower risk, and (Plus) a walking loop of the average distance."""
    return service.running(payload, user.id)
