from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse

from src.middleware.errors import ErrorResponse
from src.modules.identity.api_keys import require_api_key
from src.modules.identity.constants import SCOPE_CERTIFICATIONS_WRITE
from src.modules.identity.dependencies import CurrentUser
from src.modules.identity.models import ApiClient

from .constants import GUIDE_PDF_PATH, GUIDE_PDF_VERSION
from .models import CertificationResult, CertificationSubmit, CredibilityProfile, Guide, ReportQuota
from .service import CredibilityService, Recording, progress_for

router = APIRouter(prefix="/credibility", tags=["Contributor credibility"])


def get_service(request: Request) -> CredibilityService:
    return request.app.state.credibility


Service = Annotated[CredibilityService, Depends(get_service)]


@router.get("/me", responses={401: {"model": ErrorResponse}})
def my_credibility(request: Request, service: Service, user: CurrentUser) -> CredibilityProfile:
    """Tier, weight, certification, track record, progress toward Terpercaya, and the remaining
    hourly report quota."""
    standing, record = service.assess(user.id)
    limit, remaining, frees_at = request.app.state.road_conditions.report_quota(user.id, standing.tier)
    return CredibilityProfile(
        tier=standing.tier, weight=standing.weight, certification=standing.certification, track_record=record,
        report_quota=ReportQuota(limit=limit, remaining=remaining, resets_at=frees_at),
        progress=progress_for(standing.tier, standing.certification.status == "certified", record),
    )


@router.get("/guide", responses={503: {"model": ErrorResponse}})
def certification_guide(service: Service) -> Guide:
    """Current guide version and PDF used for reporter certification."""
    return service.guide()


@router.get("/guide/pdf", response_class=FileResponse,
            responses={200: {"content": {"application/pdf": {}}, "description": "Panduan Pelaporan RUAS (PDF)"}})
def certification_guide_pdf() -> FileResponse:
    """The reporting guide bundled with the core (version 1.0). Point RUAS_CERTIFICATION_GUIDE_URL
    at this endpoint to use it."""
    return FileResponse(GUIDE_PDF_PATH, media_type="application/pdf",
                        filename=f"panduan-pelaporan-ruas-{GUIDE_PDF_VERSION}.pdf",
                        headers={"Cache-Control": "public, max-age=3600"})


@router.post(
    "/certifications",
    status_code=201,
    responses={
        200: {"model": CertificationResult, "description": "This session was already recorded with the same result"},
        **{status: {"model": ErrorResponse} for status in (401, 403, 404, 409, 422, 429, 503)},
    },
)
def record_certification(
    payload: CertificationSubmit,
    response: Response,
    service: Service,
    client: Annotated[ApiClient, Depends(require_api_key(SCOPE_CERTIFICATIONS_WRITE))],
) -> CertificationResult:
    """Record a LumiSeal session result (integration API key). Idempotent per session ID.

    Passing needs a score of at least 75 and no misconception on the key concepts (incident
    type and severity). Only the score, pass status, session ID and guide version are stored.
    """
    service.guide()  # 503 until a guide version is configured
    result = service.record_certification(payload)
    match result.outcome:
        case Recording.UNKNOWN_USER:
            raise HTTPException(404, "User not found.")
        case Recording.ADMIN_ACCOUNT:
            raise HTTPException(403, "Admin accounts are for moderation only and cannot be certified as reporters.")
        case Recording.WRONG_GUIDE:
            raise HTTPException(409, "The session used a guide version that is not the current one.")
        case Recording.SESSION_CONFLICT:
            raise HTTPException(409, "This session ID was already recorded with a different result.")
        case Recording.RETRY_TOO_SOON:
            raise HTTPException(409, f"A failed attempt can be retried after {result.retry_available_at.isoformat()}.")
        case Recording.REPEATED:
            response.status_code = 200
    return result.result
