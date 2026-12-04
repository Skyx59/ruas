import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .core_client import unauthorized
from .errors import ErrorResponse, ServiceError
from .models import CertificationSession, HealthResponse, SessionStatus, WebhookAck
from .service import CertificationService

logger = logging.getLogger("ruas.integration")
router = APIRouter()
bearer = HTTPBearer(scheme_name="RuasBearer", auto_error=False,
                    description="RUAS access token from POST /api/auth/token on the core service")


def get_service(request: Request) -> CertificationService:
    return request.app.state.certifications


def get_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credentials is None or not credentials.credentials:
        raise unauthorized()
    return credentials.credentials


Service = Annotated[CertificationService, Depends(get_service)]
Token = Annotated[str, Depends(get_token)]
SessionId = Annotated[str, Path(min_length=1, max_length=128)]
ERRORS = {status: {"model": ErrorResponse} for status in (401, 404, 409, 502, 503)}


@router.get("/health", tags=["Health"], responses={503: {"model": ErrorResponse}})
def health(request: Request) -> HealthResponse:
    try:
        request.app.state.session_store.check_readable()
    except sqlite3.Error as exc:
        logger.warning("SQLite readiness check failed (%s)", type(exc).__name__)
        raise ServiceError(503, "Session storage is unavailable.") from exc
    return HealthResponse()


@router.post(
    "/certifications/sessions", status_code=201, tags=["Certification"],
    responses={200: {"model": CertificationSession, "description": "An unfinished session is returned again"}, **ERRORS},
)
def start_session(response: Response, service: Service, token: Token) -> CertificationSession:
    """Validate the RUAS token with the core, then create a LumiSeal session on the current
    guide PDF and return its link."""
    session, created = service.start(token)
    if not created:
        response.status_code = 200
    return session


@router.get("/certifications/sessions/{session_id}", tags=["Certification"], responses=ERRORS)
def session_status(session_id: SessionId, service: Service, token: Token) -> SessionStatus:
    """Session status from LumiSeal (own sessions only). A completed result is forwarded to the
    core, as a fallback when the webhook is not available."""
    return service.status(token, session_id)


@router.post("/webhooks/lumiseal", tags=["Certification"], responses={**ERRORS, 422: {"model": ErrorResponse}})
async def lumiseal_webhook(request: Request, service: Service) -> WebhookAck:
    """Session result from LumiSeal. The signature is verified, then the result is forwarded to
    POST /api/credibility/certifications on the core with the integration API key."""
    body = await request.body()
    return await run_in_threadpool(service.webhook, body, request.headers)
