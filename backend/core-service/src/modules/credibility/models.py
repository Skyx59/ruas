from datetime import datetime
from typing import Annotated

from pydantic import UUID4, BaseModel, ConfigDict, Field, StringConstraints

from .standing import Certification, Tier

SessionId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
GuideVersion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
ConceptCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class TrackRecord(BaseModel):
    reports: int = Field(description="Reports that joined an incident, including ones removed as spam")
    supported: int = Field(description="Reports whose incident was ever confirmed or verified")
    disputed: int = Field(description="Reports refuted by quick resolution, an ADMIN decision, or spam removal")
    disputed_ratio: float


class ReportQuota(BaseModel):
    limit: int
    remaining: int
    resets_at: datetime | None = Field(description="When the next report slot frees up; null while slots remain")


class Progress(BaseModel):
    """Where the account stands against the Terpercaya rule, with the thresholds from the domain constants."""

    certified: bool = Field(description="Certified for the current guide version")
    supported_reports: int
    supported_required: int = Field(description="Supported reports needed for Terpercaya")
    refuted_ratio: float
    refuted_max: float = Field(description="Terpercaya needs a refuted ratio below this; reaching it drops one level")
    next_level: Tier | None = Field(description="The next tier up, or null at Terpercaya")


class CredibilityProfile(BaseModel):
    tier: Tier
    weight: float
    certification: Certification
    track_record: TrackRecord
    report_quota: ReportQuota
    progress: Progress


class Guide(BaseModel):
    version: str
    pdf_url: str


class CertificationSubmit(BaseModel):
    """Result of one LumiSeal session, sent by the integration service."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{
            "session_id": "sesi-001",
            "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
            "guide_version": "1.0",
            "score": 82,
            "misconceptions": [],
        }]},
    )

    session_id: SessionId
    user_id: UUID4
    guide_version: GuideVersion
    score: float = Field(ge=0, le=100)
    misconceptions: list[ConceptCode] = Field(
        default_factory=list, max_length=50,
        description="Concepts the participant misunderstood. Used to decide the result, then discarded.",
    )


class CertificationResult(BaseModel):
    session_id: str
    user_id: UUID4
    guide_version: str
    score: float
    passed: bool
    completed_at: datetime
    tier: Tier
