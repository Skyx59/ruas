import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .core_client import unauthorized
from .errors import ErrorResponse, ServiceError
from .models import CertificationSession, FinishResult, HealthResponse, MessageRequest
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
    responses={200: {"model": CertificationSession, "description": "A recent active session is returned again"}, **ERRORS},
)
def start_session(response: Response, service: Service, token: Token) -> CertificationSession:
    """Start teaching the RUAS reporting guide to LumiSeal's AI student. The RUAS token is checked
    with the core, and a LumiSeal partner session is opened (empty transcript: the reporter starts)."""
    session, created = service.start(token)
    if not created:
        response.status_code = 200
    return session


@router.get("/certifications/sessions/{session_id}", tags=["Certification"], responses=ERRORS)
def get_session(session_id: SessionId, service: Service, token: Token) -> CertificationSession:
    """One of your own sessions, with its transcript."""
    return service.get(token, session_id)


@router.post("/certifications/sessions/{session_id}/messages", tags=["Certification"],
             responses={**ERRORS, 422: {"model": ErrorResponse}})
def send_explanation(session_id: SessionId, payload: MessageRequest, service: Service, token: Token) -> CertificationSession:
    """Send one explanation. The student's follow-up question is added to the transcript."""
    return service.explain(token, session_id, payload.text)


@router.post("/certifications/sessions/{session_id}/finish", tags=["Certification"], responses=ERRORS)
def finish_session(session_id: SessionId, service: Service, token: Token) -> FinishResult:
    """Have LumiSeal score the session, then record the score in the RUAS core, which decides the
    result (pass at 75 or more). LumiSeal's feedback is returned with it."""
    return service.finish(token, session_id)
