from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from src.middleware.errors import ErrorResponse
from src.openapi_docs import SAMPLE_LAT, SAMPLE_LON, sample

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
