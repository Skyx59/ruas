from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from src.modules.billing.plans import PlanSummary
from src.modules.credibility.standing import ContributorStanding
from src.modules.moderation.models import Note, Reason

from .constants import (
    API_CLIENT_KINDS,
    API_KEY_MAX_DAILY_QUOTA,
    API_KEY_NAME_MAX_LENGTH,
    API_KEY_SCOPES_BY_KIND,
    DISPLAY_NAME_MAX_LENGTH,
    DISPLAY_NAME_MIN_LENGTH,
    EMAIL_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from .identifiers import is_valid_email, normalize_email


class Role(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


DisplayName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=DISPLAY_NAME_MIN_LENGTH, max_length=DISPLAY_NAME_MAX_LENGTH)
]
Password = Annotated[str, Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)]


class User(BaseModel):
    """An account as seen by its owner or an ADMIN. Never part of a public response."""

    id: UUID4
    username: str
    email: str | None = None
    display_name: str | None = Field(default=None, description="Null only for accounts created before v1.0.0")
    role: Role
    is_active: bool
    created_at: datetime


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"email": "budi@example.com", "password": "PasswordRahasia123", "display_name": "Budi"}]},
    )

    email: str = Field(max_length=EMAIL_MAX_LENGTH + 64)
    password: Password
    display_name: DisplayName

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        email = normalize_email(value)
        if not is_valid_email(email):
            raise ValueError("Enter a valid email address.")
        return email


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"display_name": "Budi S."}]})

    display_name: DisplayName


class PasswordChange(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"current_password": "PasswordRahasia123", "new_password": "PasswordBaru45678"}]},
    )

    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    new_password: Password

    @model_validator(mode="after")
    def differs(self) -> "PasswordChange":
        if self.new_password == self.current_password:
            raise ValueError("The new password must differ from the current one.")
        return self


class TokenPair(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str
    refresh_expires_in: int


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"refresh_token": "<refresh_token dari login>"}]})

    refresh_token: str = Field(min_length=20, max_length=256)


class ContributionStatistics(BaseModel):
    reports: int = Field(ge=0)
    verified: int = Field(ge=0)
    confirmations: int | None = None


class UserProfile(BaseModel):
    account: User
    statistics: ContributionStatistics
    contributor: ContributorStanding
    plan: PlanSummary


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"status": "blocked", "reason": "Mengirim laporan palsu berulang"}]},
    )

    status: Literal["active", "blocked"]
    reason: Note = ""


ApiClientKind = Literal[API_CLIENT_KINDS]
ApiClientName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=API_KEY_NAME_MAX_LENGTH)
]


class ApiClient(BaseModel):
    id: UUID4
    name: str
    kind: ApiClientKind
    key_prefix: str
    scopes: list[str]
    daily_quota: int
    requests_today: int
    total_requests: int
    last_used_at: datetime | None
    created_at: datetime
    revoked_at: datetime | None


class ApiClientCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"name": "Kelompok 5", "kind": "mitra", "reason": "Akses Risk API untuk tugas integrasi"}]},
    )

    name: ApiClientName
    kind: ApiClientKind
    reason: Reason
    scopes: list[str] | None = Field(
        default=None, min_length=1,
        description="Defaults to every scope allowed for the kind.",
    )
    daily_quota: int | None = Field(
        default=None, ge=1, le=API_KEY_MAX_DAILY_QUOTA,
        description="Defaults to the quota of the kind.",
    )

    @model_validator(mode="after")
    def scopes_fit_kind(self) -> "ApiClientCreate":
        allowed = API_KEY_SCOPES_BY_KIND[self.kind]
        if self.scopes is None:
            self.scopes = list(allowed)
        else:
            unknown = sorted(set(self.scopes) - set(allowed))
            if unknown:
                raise ValueError(f"Scopes not allowed for {self.kind} keys: {', '.join(unknown)}.")
            self.scopes = sorted(set(self.scopes))
        return self


class ApiClientCreated(ApiClient):
    api_key: str = Field(description="Shown only in this response; store it securely.")


class ApiKeyRevoke(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"reason": "Kelompok sudah selesai memakai"}]})

    reason: Reason
