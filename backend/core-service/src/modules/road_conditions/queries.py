from dataclasses import dataclass
from typing import Annotated

from fastapi import HTTPException, Query
from fastapi.exceptions import RequestValidationError

from .constants import DEFAULT_SEARCH_RADIUS_METERS, MAX_SEARCH_RADIUS_METERS
from .service import Outcome, Result

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2_147_483_647)]


@dataclass(frozen=True)
class Area:
    latitude: float | None
    longitude: float | None
    radius: float | None


def area(
    lat: Annotated[float | None, Query(ge=-90, le=90, description="Center latitude; send with lon.")] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180, description="Center longitude; send with lat.")] = None,
    radius: Annotated[
        float | None,
        Query(gt=0, le=MAX_SEARCH_RADIUS_METERS, description=f"Meters; default {DEFAULT_SEARCH_RADIUS_METERS}."),
    ] = None,
) -> Area:
    if (lat is None) != (lon is None):
        missing = "lon" if lon is None else "lat"
        raise RequestValidationError(
            [{"loc": ("query", missing), "msg": "lat and lon must be sent together", "type": "missing"}]
        )
    if lat is None and radius is not None:
        raise RequestValidationError(
            [{"loc": ("query", "radius"), "msg": "radius needs lat and lon", "type": "value_error"}]
        )
    return Area(lat, lon, (radius or DEFAULT_SEARCH_RADIUS_METERS) if lat is not None else None)


_STATUS_CODES = {
    Outcome.NOT_FOUND: 404,
    Outcome.FORBIDDEN: 403,
    Outcome.CONFLICT: 409,
    Outcome.RATE_LIMITED: 429,
}


def raise_for(result: Result) -> None:
    """Turn a service outcome other than OK into the standard error response."""
    if result.outcome is Outcome.OK:
        return
    headers = {"Retry-After": str(result.retry_after)} if result.retry_after is not None else None
    raise HTTPException(_STATUS_CODES[result.outcome], result.message, headers=headers)
