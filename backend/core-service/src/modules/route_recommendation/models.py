from datetime import datetime
from typing import Annotated, Literal

from pydantic import UUID4, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from src.openapi_docs import SAMPLE_DEST_LAT, SAMPLE_DEST_LON, SAMPLE_LAT, SAMPLE_LON

from .constants import RUNNING_MAX_DISTANCE_METERS, RUNNING_MIN_DISTANCE_METERS

Mode = Literal["driving", "foot"]
Preference = Literal["fastest", "safest", "balanced"]
RiskLevel = Literal["Rendah", "Sedang", "Tinggi"]


class Point(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class RoundTrip(BaseModel):
    model_config = ConfigDict(extra="forbid")

    length_meters: float = Field(ge=RUNNING_MIN_DISTANCE_METERS, le=RUNNING_MAX_DISTANCE_METERS)
    seed: int = Field(default=1, ge=0, le=1000)


class RouteRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{
            "origin": {"latitude": SAMPLE_LAT, "longitude": SAMPLE_LON, "label": "Alun-alun Bandung"},
            "destination": {"latitude": SAMPLE_DEST_LAT, "longitude": SAMPLE_DEST_LON, "label": "Gedung Sate"},
            "mode": "driving",
            "preference": "safest",
        }]},
    )

    origin: Point
    destination: Point | None = Field(default=None, description="Required unless round_trip is given")
    mode: Mode = "driving"
    preference: Preference = "balanced"
    depart_at: datetime | None = Field(default=None, description="Default now; UTC when no offset is given")
    round_trip: RoundTrip | None = Field(default=None, description="Loop route from the origin (foot only, Plus)")

    @model_validator(mode="after")
    def destination_or_round_trip(self) -> "RouteRequest":
        if self.round_trip is None and self.destination is None:
            raise ValueError("destination is required unless round_trip is given")
        if self.round_trip is not None and self.mode != "foot":
            raise ValueError("round_trip is only available for mode foot")
        return self


class HazardSummary(BaseModel):
    source: Literal["incident", "petabencana"]
    id: str
    incident_type: str
    severity: str
    status: str
    points: float
    factor: float
    risk: float
    distance_meters: float
    arrival_at: datetime


class RouteOption(BaseModel):
    eta_seconds: float = Field(description="Travel time from ORS, with no fixed minutes added")
    distance_meters: float
    arrival_at: datetime
    risk_score: float
    risk_level: RiskLevel
    incident_risk: float
    weather_risk: float
    hazards: list[HazardSummary]
    reasons: list[str]
    passes_closure: bool
    avoids_hazards: bool = Field(default=False, description="Found by asking ORS to avoid the incidents on the other routes")
    geometry: list[tuple[float, float]] = Field(description="[longitude, latitude] points")


class DataFreshness(BaseModel):
    incidents_evaluated_at: datetime
    weather_fetched_at: datetime | None
    floods_fetched_at: datetime | None


class DepartureSuggestion(BaseModel):
    depart_at: datetime
    arrival_at: datetime
    risk_score: float
    risk_level: RiskLevel


class RouteEvaluation(BaseModel):
    mode: Mode
    preference: Preference
    depart_at: datetime
    avoided_closures: int
    routes: list[RouteOption]
    departure_suggestions: list[DepartureSuggestion] | None = Field(
        default=None, description="Plus only: later departures (up to 3 hours) with lower risk on the first route",
    )
    departure_note: str | None = None
    data_updated_at: DataFreshness


class Place(BaseModel):
    label: str
    latitude: float
    longitude: float


class RoadRisk(BaseModel):
    latitude: float
    longitude: float
    radius_meters: float
    at: datetime
    risk_score: float
    risk_level: RiskLevel
    incident_risk: float
    weather_risk: float
    hazards: list[HazardSummary]
    reasons: list[str]
    data_updated_at: DataFreshness


class SavedRouteCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{
            "name": "Rumah ke Kantor",
            "origin": {"latitude": SAMPLE_LAT, "longitude": SAMPLE_LON, "label": "Alun-alun Bandung"},
            "destination": {"latitude": SAMPLE_DEST_LAT, "longitude": SAMPLE_DEST_LON, "label": "Gedung Sate"},
            "mode": "driving",
            "preference": "balanced",
        }]},
    )

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    origin: Point
    destination: Point
    mode: Mode = "driving"
    preference: Preference = "balanced"


class SavedRoute(SavedRouteCreate):
    model_config = ConfigDict(json_schema_extra=None)

    id: UUID4
    created_at: datetime


class SavedRouteList(BaseModel):
    items: list[SavedRoute]
    limit: int = Field(description="Saved routes allowed by your plan")


class Alert(BaseModel):
    saved_route_id: UUID4
    name: str
    risk_level: RiskLevel
    risk_score: float
    reasons: list[str]
    evaluated_at: datetime


class AlertList(BaseModel):
    items: list[Alert]


class RunningRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{
            "latitude": SAMPLE_DEST_LAT,
            "longitude": SAMPLE_DEST_LON,
            "start_at": "2026-12-20T06:00:00+07:00",
            "average_distance_meters": 5000,
            "pace_minutes_per_km": 7,
        }]},
    )

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    start_at: datetime
    average_distance_meters: float = Field(ge=RUNNING_MIN_DISTANCE_METERS, le=RUNNING_MAX_DISTANCE_METERS)
    pace_minutes_per_km: float = Field(gt=2, le=20)


class HourSuggestion(BaseModel):
    start_at: datetime
    risk_score: float
    risk_level: RiskLevel


class RunningAssessment(BaseModel):
    start_at: datetime
    duration_minutes: float
    radius_meters: float
    area: RoadRisk
    better_hours: list[HourSuggestion]
    loop_route: RouteOption | None = Field(description="Plus only: a walking loop of the average distance")
    loop_route_note: str | None = None
