from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import cos, radians

from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE, bounding_box

from .constants import (
    BALANCED_ETA_WEIGHT,
    BALANCED_RISK_WEIGHT,
    RISK_LEVELS,
    ROUTE_INCIDENT_BUFFER_METERS,
    THUNDERSTORM_CODES,
    THUNDERSTORM_POINTS,
    WEATHER_RISK_BY_PRECIPITATION,
)
from .ors import RouteGeometry

TYPE_LABELS = {"flood": "banjir", "traffic": "kemacetan", "obstacle": "hambatan"}
SEVERITY_LABELS = {"low": "ringan", "medium": "sedang", "high": "berat"}
STATUS_LABELS = {"unconfirmed": "belum terkonfirmasi", "confirmed": "terkonfirmasi", "verified": "terverifikasi",
                 "disputed": "diperdebatkan", "petabencana": "laporan PetaBencana"}


@dataclass(frozen=True)
class Hazard:
    """A road hazard that can add risk: an RUAS incident or an unmatched PetaBencana flood."""

    source: str                 # "incident" or "petabencana"
    id: str
    incident_type: str
    severity: str
    status: str                 # incident status, or "petabencana"
    points: float               # severity points
    factor: float               # confidence factor
    latitude: float
    longitude: float
    expires_at: datetime | None

    @property
    def risk(self) -> float:
        return round(self.points * self.factor, 4)


@dataclass(frozen=True)
class HazardOnRoute:
    hazard: Hazard
    distance_meters: float
    arrival_at: datetime


@dataclass
class RouteRisk:
    hazards: list[HazardOnRoute] = field(default_factory=list)
    incident_risk: float = 0.0
    weather_risk: float = 0.0
    weather_note: str | None = None

    @property
    def score(self) -> float:
        return round(self.incident_risk + self.weather_risk, 4)


def level_for(score: float) -> str:
    for threshold, label in RISK_LEVELS:
        if score >= threshold:
            return label
    return RISK_LEVELS[-1][1]


def weather_points(precipitation_mm: float | None, weather_code: int | None) -> int:
    points = 0
    for minimum, value in WEATHER_RISK_BY_PRECIPITATION:
        if precipitation_mm is not None and precipitation_mm >= minimum:
            points = value
            break
    if weather_code is not None and weather_code in THUNDERSTORM_CODES:
        points = max(points, THUNDERSTORM_POINTS)
    return points


def precipitation_label(points: int) -> str:
    return {1: "hujan ringan", 2: "hujan sedang", 4: "hujan lebat atau badai petir"}.get(points, "cuaca buruk")


def _local_meters(latitude: float, longitude: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    scale = METERS_PER_DEGREE_LATITUDE
    return (longitude - origin_lon) * scale * cos(radians(origin_lat)), (latitude - origin_lat) * scale


def nearest_point(route: RouteGeometry, latitude: float, longitude: float) -> tuple[float, float]:
    """(distance in meters, seconds from departure) at the closest point of the route line."""
    best_distance, best_seconds = float("inf"), 0.0
    points = [_local_meters(lat, lon, latitude, longitude) for lon, lat in route.coordinates]
    if len(points) == 1:
        x, y = points[0]
        return (x * x + y * y) ** 0.5, route.seconds_at[0]
    for index in range(len(points) - 1):
        (x1, y1), (x2, y2) = points[index], points[index + 1]
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        t = 0.0 if length == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length))
        px, py = x1 + t * dx, y1 + t * dy
        distance = (px * px + py * py) ** 0.5
        if distance < best_distance:
            start, end = route.seconds_at[index], route.seconds_at[index + 1]
            best_distance, best_seconds = distance, start + t * (end - start)
    return best_distance, best_seconds


def route_box(route: RouteGeometry, margin: float = ROUTE_INCIDENT_BUFFER_METERS) -> tuple[float, float, float, float]:
    lats = [lat for _, lat in route.coordinates]
    lons = [lon for lon, _ in route.coordinates]
    south, _, west, _ = bounding_box(min(lats), min(lons), margin)
    _, north, _, east = bounding_box(max(lats), max(lons), margin)
    return south, north, west, east


def hazards_on_route(route: RouteGeometry, hazards: list[Hazard], depart_at: datetime) -> list[HazardOnRoute]:
    """Hazards within 30 m of the line that are still active when the traveller arrives there."""
    found = []
    for hazard in hazards:
        distance, seconds = nearest_point(route, hazard.latitude, hazard.longitude)
        if distance > ROUTE_INCIDENT_BUFFER_METERS:
            continue
        arrival = depart_at + timedelta(seconds=seconds)
        if hazard.expires_at is not None and hazard.expires_at <= arrival:
            continue  # expires before the traveller gets there
        found.append(HazardOnRoute(hazard, round(distance, 1), arrival))
    return found


def passage_times(route: RouteGeometry, depart_at: datetime) -> list[tuple[float, float, datetime]]:
    """(lat, lon, time) for each route point."""
    return [(lat, lon, depart_at + timedelta(seconds=seconds)) for (lon, lat), seconds in zip(route.coordinates, route.seconds_at)]


def rank(options: list[dict], preference: str) -> list[dict]:
    """fastest: by ETA; safest: by risk then ETA; balanced: ETA and risk, each divided by the
    largest value among the alternatives, combined with the weights in constants.py."""
    if preference == "fastest":
        return sorted(options, key=lambda o: (o["eta_seconds"], o["risk_score"]))
    if preference == "safest":
        return sorted(options, key=lambda o: (o["risk_score"], o["eta_seconds"]))
    etas = [o["eta_seconds"] for o in options]
    risks = [o["risk_score"] for o in options]

    def normalized(value, values):
        # Share of the largest value (0..1). Min-max scaling would make any two alternatives
        # tie (fast: 0 + 1, safe: 1 + 0), so the relative size of the differences is kept.
        high = max(values)
        return 0.0 if high <= 0 else value / high

    for option in options:
        option["balanced_score"] = round(
            BALANCED_ETA_WEIGHT * normalized(option["eta_seconds"], etas)
            + BALANCED_RISK_WEIGHT * normalized(option["risk_score"], risks), 4
        )
    return sorted(options, key=lambda o: (o["balanced_score"], o["eta_seconds"]))
