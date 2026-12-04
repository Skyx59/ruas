from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .errors import ContractUnavailable, ServiceError
from .http import Send, UpstreamError


@dataclass(frozen=True)
class CoreUser:
    id: str
    is_active: bool


@dataclass(frozen=True)
class Guide:
    version: str
    pdf_url: str


@dataclass(frozen=True)
class CertificationState:
    status: str                       # not_certified, certified, failed
    guide_version: str | None
    retry_available_at: datetime | None


def unauthorized() -> ServiceError:
    return ServiceError(401, "A valid RUAS access token is required.", {"WWW-Authenticate": "Bearer"})


class CoreClient:
    """Calls to the RUAS core service. User calls carry the user's own token; certification
    results carry the integration API key."""

    def __init__(self, base_url: str, api_key: str | None, send: Send) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.send = send

    @staticmethod
    def _unavailable() -> ServiceError:
        return ServiceError(503, "RUAS core service is unavailable.")

    def _user_call(self, path: str, token: str) -> Any:
        try:
            return self.send("GET", f"{self.base_url}{path}", headers={"Authorization": f"Bearer {token}"})
        except UpstreamError as exc:
            if exc.status == 401:
                raise unauthorized() from None
            raise self._unavailable() from None

    def current_user(self, token: str) -> CoreUser:
        """Validate the RUAS JWT through GET /api/auth/me."""
        body = self._user_call("/auth/me", token)
        try:
            user = CoreUser(id=str(body["id"]), is_active=bool(body.get("is_active", True)))
        except (KeyError, TypeError):
            raise ServiceError(502, "RUAS core returned an unexpected account response.") from None
        if not user.is_active:
            raise unauthorized()
        return user

    def certification(self, token: str) -> CertificationState:
        body = self._user_call("/credibility/me", token)
        try:
            certification = body["certification"]
            retry = certification.get("retry_available_at")
            return CertificationState(
                status=certification["status"], guide_version=certification.get("guide_version"),
                retry_available_at=datetime.fromisoformat(retry) if retry else None,
            )
        except (KeyError, TypeError, ValueError):
            raise ServiceError(502, "RUAS core returned an unexpected credibility response.") from None

    def guide(self) -> Guide:
        try:
            body = self.send("GET", f"{self.base_url}/credibility/guide")
        except UpstreamError as exc:
            if exc.status == 503 and exc.error_code() == "CONTRACT_UNAVAILABLE":
                raise ContractUnavailable(exc.error_message() or "The certification guide is not configured.") from None
            raise self._unavailable() from None
        try:
            return Guide(version=body["version"], pdf_url=body["pdf_url"])
        except (KeyError, TypeError):
            raise ServiceError(502, "RUAS core returned an unexpected guide response.") from None

    def submit_certification(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST /api/credibility/certifications. Idempotent per session ID on the core side,
        so a result may be sent again safely (webhook and status check both forward)."""
        if not self.api_key:
            raise ContractUnavailable("Forwarding results is not configured yet (RUAS_INTEGRATION_API_KEY is empty).")
        try:
            return self.send("POST", f"{self.base_url}/credibility/certifications", body=payload,
                             headers={"X-API-Key": self.api_key})
        except UpstreamError as exc:
            if exc.status in (404, 409):
                raise ServiceError(409, exc.error_message() or "RUAS core did not accept this result.") from None
            if exc.status in (401, 403):
                raise ServiceError(502, "RUAS core rejected the integration API key.") from None
            if exc.status == 503 and exc.error_code() == "CONTRACT_UNAVAILABLE":
                raise ContractUnavailable(exc.error_message() or "Certification is not configured on RUAS core.") from None
            raise self._unavailable() from None

