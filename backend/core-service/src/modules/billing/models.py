from datetime import datetime
from typing import Literal

from pydantic import UUID4, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from src.modules.identity.models import ApiClientKind

from .plans import PlanSummary

PlanCode = Literal["gratis", "plus"]
TransactionStatus = Literal["pending", "paid", "failed", "expired"]


class PlanInfo(BaseModel):
    code: PlanCode
    name: str
    price: int = Field(description="Price per period in rupiah; 0 for the free plan")
    currency: str
    period_days: int | None = Field(description="Active days per payment; null for the free plan")
    saved_route_limit: int
    features: list[str]


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"plan": "plus"}]})

    plan: Literal["plus"] = "plus"


class Checkout(BaseModel):
    transaction_id: UUID4
    plan: PlanCode
    amount: int
    currency: str
    provider: str
    qr_payload: str = Field(description="Render as a QR code. Mock QRIS: no real payment is possible.")
    status: TransactionStatus
    created_at: datetime
    expires_at: datetime


class TransactionSummary(BaseModel):
    id: UUID4
    plan: PlanCode
    amount: int
    status: TransactionStatus
    created_at: datetime
    expires_at: datetime
    paid_at: datetime | None


class SubscriptionStatus(BaseModel):
    plan: PlanCode
    active_until: datetime | None
    latest_transaction: TransactionSummary | None


class PaymentWebhook(BaseModel):
    """Payment result sent by the payment provider (mock QRIS contract)."""

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "transaction_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
        "status": "paid",
        "amount": 15000,
        "paid_at": "2026-12-20T10:00:00+07:00",
    }]})

    transaction_id: UUID4
    status: Literal["paid", "failed", "expired"]
    amount: int = Field(ge=0)
    paid_at: AwareDatetime | None = Field(
        default=None, description="When the provider received the payment; required for status paid",
    )

    @model_validator(mode="after")
    def paid_needs_paid_at(self) -> "PaymentWebhook":
        if self.status == "paid" and self.paid_at is None:
            raise ValueError("paid_at is required when status is paid")
        return self


class WebhookResult(BaseModel):
    transaction_id: UUID4
    status: TransactionStatus
    active_until: datetime | None = Field(description="End of the Plus period this payment activated")


class DeveloperUsage(BaseModel):
    name: str
    kind: ApiClientKind
    scopes: list[str]
    daily_quota: int
    requests_today: int
    remaining_today: int
    total_requests: int
    last_used_at: datetime | None
    resets_at: datetime = Field(description="Next quota reset (00.00 WIB)")
