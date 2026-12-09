from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from src.middleware.errors import ErrorResponse
from src.openapi_docs import SAMPLE_LAT, SAMPLE_LON, sample

from src.modules.road_conditions.geo import distance_meters

from .constants import FLOOD_LIST_DEFAULT_RADIUS_METERS, FLOOD_LIST_LIMIT, FLOOD_LIST_MAX_RADIUS_METERS, FLOOD_LIST_WINDOW
from .open_meteo import SourceUnavailable

router = APIRouter(prefix="/environment", tags=["Environmental data"])


class WeatherReport(BaseModel):
    latitude: float
    longitude: float
    at: datetime
    temperature_c: float | None
    precipitation_mm: float | None
    precipitation_probability: float | None
    weather_code: int | None
    wind_speed_kmh: float | None
    source: str
    fetched_at: datetime
    stale: bool


@router.get("/weather", responses={status: {"model": ErrorResponse} for status in (404, 422, 503)})
def weather(
    request: Request,
    lat: Annotated[float, Query(ge=-90, le=90, openapi_examples=sample(SAMPLE_LAT, "Bandung"))],
    lon: Annotated[float, Query(ge=-180, le=180, openapi_examples=sample(SAMPLE_LON, "Bandung"))],
    at: Annotated[datetime | None, Query(description="Time of interest (UTC when no offset is given); default now")] = None,
) -> WeatherReport:
    """Hourly Open-Meteo forecast for the hour containing `at`.

    Forecasts are cached per ~5.5 km grid cell. When Open-Meteo cannot be reached, the last
    cached forecast is served with `stale: true` and its `fetched_at` time.
    """
    moment = datetime.now(UTC) if at is None else (at.replace(tzinfo=UTC) if at.tzinfo is None else at)
    adapter = request.app.state.open_meteo
    try:
        hour, forecast = adapter.at(lat, lon, moment)
    except SourceUnavailable:
        raise HTTPException(503, "Weather data is unavailable right now and nothing is cached yet.") from None
    if hour is None:
        raise HTTPException(404, "No forecast is available for that time.")
    return WeatherReport(
        latitude=forecast.latitude, longitude=forecast.longitude, at=hour.at,
        temperature_c=hour.temperature_c, precipitation_mm=hour.precipitation_mm,
        precipitation_probability=hour.precipitation_probability, weather_code=hour.weather_code,
        wind_speed_kmh=hour.wind_speed_kmh, source=adapter.source, fetched_at=forecast.fetched_at, stale=forecast.stale,
    )


class FloodReport(BaseModel):
    id: str
    latitude: float
    longitude: float
    created_at: datetime
    flood_depth_cm: float | None
    distance_meters: float


class FloodList(BaseModel):
    latitude: float
    longitude: float
    radius_meters: float
    since: datetime
    items: list[FloodReport]
    source: str
    fetched_at: datetime | None
    stale: bool


@router.get("/floods", responses={status: {"model": ErrorResponse} for status in (422, 503)})
def floods(
    request: Request,
    lat: Annotated[float, Query(ge=-90, le=90, openapi_examples=sample(SAMPLE_LAT, "Bandung"))],
    lon: Annotated[float, Query(ge=-180, le=180, openapi_examples=sample(SAMPLE_LON, "Bandung"))],
    radius: Annotated[float, Query(gt=0, le=FLOOD_LIST_MAX_RADIUS_METERS)] = FLOOD_LIST_DEFAULT_RADIUS_METERS,
) -> FloodList:
    """PetaBencana flood reports of the last 6 hours around a point, nearest first.

    Reports are refreshed at most every 10 minutes. When PetaBencana cannot be reached, the last
    cached reports are served with `stale: true` and the time of the last successful fetch.
    """
    adapter = request.app.state.flood_evidence
    adapter.prepare()
    attempted, succeeded = adapter.last_fetch()
    if succeeded is None:
        raise HTTPException(503, "Flood data is unavailable right now and nothing is cached yet.")
    now = datetime.now(UTC)
    since = now - FLOOD_LIST_WINDOW
    rows = adapter.reports_near(lat, lon, radius, since, now)
    items = sorted((FloodReport(
        id=row["pkey"], latitude=row["latitude"], longitude=row["longitude"], created_at=row["created_at"],
        flood_depth_cm=row["flood_depth"],
        distance_meters=round(distance_meters(lat, lon, row["latitude"], row["longitude"]), 1),
    ) for row in rows), key=lambda item: item.distance_meters)[:FLOOD_LIST_LIMIT]
    return FloodList(
        latitude=lat, longitude=lon, radius_meters=radius, since=since, items=items, source=adapter.source,
        fetched_at=succeeded, stale=attempted is not None and attempted > succeeded,
    )
