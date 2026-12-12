from datetime import datetime
from typing import Literal

from pydantic import UUID4, BaseModel, ConfigDict, Field

from src.modules.moderation.models import Note, Reason
from src.openapi_docs import SAMPLE_LAT, SAMPLE_LON

from .constants import MAX_POSITION_ACCURACY_METERS, MAX_POSITION_AGE_SECONDS, WITNESS_RADIUS_METERS

IncidentType = Literal["flood", "traffic", "obstacle"]
Severity = Literal["low", "medium", "high"]
IncidentStatus = Literal["unconfirmed", "confirmed", "verified", "disputed", "resolved", "expired"]


class DevicePosition(BaseModel):
    """The sender's own GPS fix. Used only to check that they are near the incident, never stored."""

    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(strict=True, ge=-90, le=90)
    longitude: float = Field(strict=True, ge=-180, le=180)
    accuracy_meters: float = Field(gt=0, le=MAX_POSITION_ACCURACY_METERS, description="GPS accuracy radius")


SAMPLE_POSITION = {"latitude": SAMPLE_LAT, "longitude": SAMPLE_LON, "accuracy_meters": 12}


class WitnessRules(BaseModel):
    """Reports and confirmations are accepted only from people near the incident."""

    radius_meters: int = Field(description="Farthest distance from the sender's GPS fix to the incident, plus its accuracy")
    max_accuracy_meters: int = Field(description="Fixes less accurate than this are rejected")
    max_age_seconds: int = Field(description="Oldest GPS fix the app should send (checked by the app)")


WITNESS_RULES = WitnessRules(
    radius_meters=WITNESS_RADIUS_METERS, max_accuracy_meters=MAX_POSITION_ACCURACY_METERS,
    max_age_seconds=MAX_POSITION_AGE_SECONDS,
)


class ReportCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{
            "latitude": SAMPLE_LAT,
            "longitude": SAMPLE_LON,
            "description": "Genangan setinggi mata kaki di lajur kiri",
            "incident_type": "flood",
            "severity": "medium",
            "location_label": "Jl. Asia Afrika",
            "position": SAMPLE_POSITION,
        }]},
    )

    latitude: float = Field(strict=True, ge=-90, le=90)
    longitude: float = Field(strict=True, ge=-180, le=180)
    description: str = Field(min_length=1, max_length=500)
    incident_type: IncidentType
    severity: Severity
    location_label: str | None = Field(default=None, min_length=1, max_length=200)
    position: DevicePosition = Field(description=f"The reporter's GPS fix; must be within {WITNESS_RADIUS_METERS} m of the report")


class RoadReport(BaseModel):
    id: UUID4
    latitude: float
    longitude: float
    description: str
    # Null only on reports stored before v1.0.0, which never join an incident.
    incident_type: IncidentType | None
    severity: Severity | None
    location_label: str | None
    created_at: datetime
    incident_id: UUID4 | None
    incident_status: IncidentStatus | None


class ReportPage(BaseModel):
    items: list[RoadReport]
    limit: int
    offset: int


class Incident(BaseModel):
    id: UUID4
    incident_type: IncidentType
    severity: Severity
    latitude: float
    longitude: float
    location_label: str | None
    status: IncidentStatus
    report_count: int
    ongoing_weight: float
    cleared_weight: float
    ongoing_accounts: int
    cleared_accounts: int
    created_at: datetime
    last_activity_at: datetime | None
    expires_at: datetime | None
    distance_meters: float | None = None
    can_confirm: bool | None = Field(
        default=None, description="Filled only when the request carries an access token."
    )
    my_confirmation: Literal["ongoing", "cleared"] | None = None


class Reporter(BaseModel):
    """Who filed a report. Included only for ADMIN requests, never in public responses."""

    id: UUID4
    display_name: str | None
    level: Literal["baru", "tersertifikasi", "terpercaya"]
    refuted_ratio: float


class IncidentReport(BaseModel):
    id: UUID4
    created_at: datetime
    severity: Severity | None
    description: str
    has_photo: bool = Field(description="Always false until report photos (P2) exist")
    reporter: Reporter | None = Field(default=None, description="ADMIN only; null for others and for deleted accounts")
    is_mine: bool = Field(default=False, description="True when the caller filed this report; identifies no one else")


class IncidentDetail(Incident):
    reports: list[IncidentReport] = Field(description="Reports in this incident, oldest first; spam removed")


class IncidentPage(BaseModel):
    items: list[Incident]
    limit: int
    offset: int


class ConfirmationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"state": "ongoing", "position": SAMPLE_POSITION}]})

    state: Literal["ongoing", "cleared"]
    position: DevicePosition = Field(description=f"The sender's GPS fix; must be within {WITNESS_RADIUS_METERS} m of the incident")


class IncidentResolution(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"decision": "resolved", "reason": "Dicek petugas, genangan sudah surut"}]},
    )

    decision: Literal["confirmed", "resolved"]
    reason: Reason


class ReportModeration(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"status": "spam", "reason": "Isi dan lokasi laporan tidak sesuai"}]},
    )

    status: Literal["spam"]
    reason: Note = ""
