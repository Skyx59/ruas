from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class Certification(BaseModel):
    """Result recorded by the RUAS core (from POST /api/credibility/certifications)."""

    session_id: str
    guide_version: str
    score: float
    passed: bool
    completed_at: datetime
    tier: str


class CertificationSession(BaseModel):
    session_id: str
    session_url: str = Field(description="Open this link to take the LumiSeal session")
    guide_version: str
    created_at: datetime


class SessionStatus(BaseModel):
    session_id: str
    status: Literal["pending", "completed", "cancelled"]
    guide_version: str
    session_url: str
    certification: Certification | None = Field(description="Set once the result is recorded by RUAS core")


class WebhookAck(BaseModel):
    session_id: str
    status: Literal["pending", "completed", "cancelled"]
    certification: Certification | None
