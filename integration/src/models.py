from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .constants import MESSAGE_MAX_LENGTH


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


class TeachingMessage(BaseModel):
    id: str
    sender: Literal["user", "student"] = Field(description="user = the reporter, student = Lumi (LumiSeal)")
    text: str
    created_at: datetime
    reply_type: str | None = None


class CertificationSession(BaseModel):
    session_id: str
    guide_version: str
    status: Literal["active", "completed"]
    topic: str
    objectives: str
    messages: list[TeachingMessage]
    explanations: int = Field(description="Explanations sent by the reporter so far")
    max_explanations: int
    min_explanations_to_finish: int
    created_at: datetime
    expires_at: datetime = Field(description="The session ends at LumiSeal after this time; start a new one then")


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LENGTH)]


class Feedback(BaseModel):
    """LumiSeal's assessment, shown to the reporter. Only the score is sent to the core."""

    overall: float
    conceptual_accuracy: float | None
    completeness: float | None
    clarity: float | None
    use_of_examples: float | None
    misconceptions: list[str]
    misconception_codes: list[str] = Field(description="Key concepts LumiSeal flagged (incident_type, severity); feedback only")
    concepts_to_improve: list[str]
    recommendations: list[str]


class FinishResult(BaseModel):
    session: CertificationSession
    certification: Certification
    feedback: Feedback
