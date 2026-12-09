from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from src.middleware.errors import ErrorResponse
from src.modules.identity.api_keys import api_key_header, quota_resets_at
from src.modules.identity.dependencies import USER_ONLY, CurrentUser

from .constants import WEBHOOK_SIGNATURE_HEADER
from .models import (
    Checkout,
    CheckoutRequest,
    DeveloperUsage,
    PaymentWebhook,
    PlanInfo,
    SubscriptionStatus,
    WebhookResult,
)
from .service import Applied, BillingService

router = APIRouter(tags=["Subscription and billing"])


def get_service(request: Request) -> BillingService:
    return request.app.state.billing


Service = Annotated[BillingService, Depends(get_service)]


@router.get("/plans")
def list_plans(service: Service) -> list[PlanInfo]:
    """Gratis and Plus, with price, period and what each includes."""
    return service.catalogue()


@router.post(
    "/subscriptions/checkout",
    status_code=201,
    dependencies=[USER_ONLY],
    responses={
        200: {"model": Checkout, "description": "An unexpired pending charge for this plan is returned again"},
        **{status: {"model": ErrorResponse} for status in (401, 403, 422, 503)},
    },
)
def checkout(payload: CheckoutRequest, response: Response, service: Service, user: CurrentUser) -> Checkout:
    """Create a QRIS charge (mock provider; USER accounts only, ADMIN accounts never subscribe).
    The QR payload and transaction ID are returned;
    Plus becomes active when the provider reports the payment through the webhook."""
    result, created = service.checkout(user.id, payload.plan)
    if not created:
        response.status_code = 200
    return result


@router.get("/subscriptions/me", responses={401: {"model": ErrorResponse}})
def my_subscription(service: Service, user: CurrentUser) -> SubscriptionStatus:
    """Current plan, end of the Plus period, and the latest payment (to follow a checkout)."""
    return service.subscription(user.id)


@router.post(
    "/payments/webhook",
    responses={status: {"model": ErrorResponse} for status in (401, 404, 409, 422, 503)},
    openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": PaymentWebhook.model_json_schema()}}},
        "parameters": [{
            "name": WEBHOOK_SIGNATURE_HEADER, "in": "header", "required": True, "schema": {"type": "string"},
            "description": "Hex HMAC-SHA256 of the raw request body with PAYMENT_WEBHOOK_SECRET",
        }],
    },
)
async def payment_webhook(request: Request, service: Service) -> WebhookResult:
    """Payment result from the provider, signed with HMAC-SHA256 over the raw body.
    Idempotent: a settled transaction is never changed again."""
    body = await request.body()
    if not service.signature_valid(body, request.headers.get(WEBHOOK_SIGNATURE_HEADER)):
        raise HTTPException(401, "Invalid webhook signature.")
    try:
        payload = PaymentWebhook.model_validate_json(body)
    except ValidationError as exc:
        raise RequestValidationError([{**issue, "loc": ("body", *issue["loc"])} for issue in exc.errors()]) from None
    outcome = await run_in_threadpool(service.apply_webhook, payload)
    match outcome.outcome:
        case Applied.NOT_FOUND:
            raise HTTPException(404, "Transaction not found.")
        case Applied.AMOUNT_MISMATCH:
            raise HTTPException(409, "The paid amount does not match the transaction.")
    return outcome.result


@router.get("/developer/usage", responses={401: {"model": ErrorResponse}})
def developer_usage(request: Request, key: Annotated[str | None, Depends(api_key_header)]) -> DeveloperUsage:
    """Today's usage and quota of the presented X-API-Key. Not counted against the quota."""
    client = request.app.state.api_client_repository.find_by_key(key) if key else None
    if client is None:
        raise HTTPException(401, "A valid API key is required.", headers={"WWW-Authenticate": "ApiKey"})
    return DeveloperUsage(
        name=client.name, kind=client.kind, scopes=client.scopes, daily_quota=client.daily_quota,
        requests_today=client.requests_today, remaining_today=max(0, client.daily_quota - client.requests_today),
        total_requests=client.total_requests, last_used_at=client.last_used_at,
        resets_at=quota_resets_at(datetime.now(UTC)),
    )
