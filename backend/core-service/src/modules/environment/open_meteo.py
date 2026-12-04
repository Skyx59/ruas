import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.config.database import connection_to

from .constants import (
    WEATHER_CACHE_RETENTION,
    WEATHER_CACHE_TTL,
    WEATHER_FORECAST_DAYS,
    WEATHER_GRID_DEGREES,
    WEATHER_VARIABLES,
)
from .http import Fetch, SourceError

logger = logging.getLogger("ruas")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def grid_point(latitude: float, longitude: float) -> tuple[float, float]:
    step = WEATHER_GRID_DEGREES
    return round(round(latitude / step) * step, 4), round(round(longitude / step) * step, 4)


@dataclass(frozen=True)
class HourlyWeather:
    at: datetime
    temperature_c: float | None
    precipitation_mm: float | None
    precipitation_probability: float | None
    weather_code: int | None
    wind_speed_kmh: float | None


@dataclass(frozen=True)
class Forecast:
    latitude: float
    longitude: float
    hours: dict[datetime, HourlyWeather]
    fetched_at: datetime
    stale: bool  # served from cache because the source could not be refreshed


class SourceUnavailable(Exception):
    """The source failed and nothing is cached yet."""


def parse_forecast(payload: dict) -> dict[datetime, HourlyWeather]:
    """Turn an Open-Meteo hourly response (requested with timezone=UTC) into hourly values."""
    try:
        hourly = payload["hourly"]
        times = hourly["time"]
        columns = [hourly.get(name, [None] * len(times)) for name in WEATHER_VARIABLES]
        if not isinstance(times, list) or any(not isinstance(column, list) or len(column) != len(times) for column in columns):
            raise ValueError("hourly arrays have different lengths")
        hours = {}
        for index, text in enumerate(times):
            at = datetime.fromisoformat(text).replace(tzinfo=UTC)
            temperature, precipitation, probability, code, wind = (column[index] for column in columns)
            hours[at] = HourlyWeather(
                at, temperature, precipitation, probability, int(code) if code is not None else None, wind
            )
        return hours
    except (KeyError, TypeError, ValueError) as exc:
        raise SourceError("unexpected Open-Meteo response") from exc


class OpenMeteoAdapter:
    """Hourly forecasts from Open-Meteo, cached per ~5.5 km grid cell in SQLite."""

    source = "Open-Meteo"

    def __init__(self, db_path: Path, base_url: str, fetch: Fetch) -> None:
        self.db_path = db_path
        self.base_url = base_url
        self.fetch = fetch

    def forecast(self, latitude: float, longitude: float) -> Forecast:
        now = datetime.now(UTC)
        lat, lon = grid_point(latitude, longitude)
        with connection_to(self.db_path) as connection:
            cached = connection.execute(
                "SELECT payload, fetched_at FROM weather_cache WHERE latitude = ? AND longitude = ?", (lat, lon)
            ).fetchone()
        if cached is not None and now - datetime.fromisoformat(cached["fetched_at"]) < WEATHER_CACHE_TTL:
            return Forecast(lat, lon, parse_forecast(json.loads(cached["payload"])), datetime.fromisoformat(cached["fetched_at"]), False)
        try:
            payload = self.fetch(self.base_url, {
                "latitude": lat, "longitude": lon, "hourly": ",".join(WEATHER_VARIABLES),
                "timezone": "UTC", "forecast_days": WEATHER_FORECAST_DAYS,
            })
            hours = parse_forecast(payload)
        except SourceError as exc:
            if cached is None:
                raise SourceUnavailable(self.source) from exc
            logger.warning("Open-Meteo refresh failed (%s); serving cached forecast", exc)
            return Forecast(lat, lon, parse_forecast(json.loads(cached["payload"])), datetime.fromisoformat(cached["fetched_at"]), True)
        stored = json.dumps({"hourly": payload["hourly"]})
        with connection_to(self.db_path) as connection:
            connection.execute(
                "INSERT INTO weather_cache (latitude, longitude, payload, fetched_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (latitude, longitude) DO UPDATE SET payload = excluded.payload, fetched_at = excluded.fetched_at",
                (lat, lon, stored, _stamp(now)),
            )
            connection.execute("DELETE FROM weather_cache WHERE fetched_at < ?", (_stamp(now - WEATHER_CACHE_RETENTION),))
        return Forecast(lat, lon, hours, now, False)

    def at(self, latitude: float, longitude: float, moment: datetime) -> tuple[HourlyWeather | None, Forecast]:
        """Weather for the hour containing `moment` (None if outside the forecast range)."""
        forecast = self.forecast(latitude, longitude)
        hour = moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        return forecast.hours.get(hour), forecast
