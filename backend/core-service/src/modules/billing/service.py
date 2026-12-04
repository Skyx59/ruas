import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from uuid import UUID, uuid4

from src.config.database import connection_to
from src.events import EventBus, SubscriptionActivated
from src.middleware.errors import ContractUnavailable

from .constants import (
    CHECKOUT_EXPIRY,
    CURRENCY,
    PLAN_FEATURES,
    PLAN_FREE,
    PLAN_NAMES,
    PLAN_PLUS,
    PLUS_PERIOD,
    PLUS_PRICE,
    SAVED_ROUTE_LIMITS,
)
from .models import Checkout, PaymentWebhook, PlanInfo, SubscriptionStatus, TransactionSummary, WebhookResult
from .plans import SubscriptionPlans
from .provider import PaymentProvider

PLAN_PRICES = {PLAN_PLUS: PLUS_PRICE}

logger = logging.getLogger("ruas")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def _status(row, now: datetime) -> str:
    """A pending charge whose QR has passed its expiry is reported as expired (evaluated on read).
    The stored status stays pending until the provider's result arrives."""
    if row["status"] == "pending" and datetime.fromisoformat(row["expires_at"]) <= now:
        return "expired"
    return row["status"]


class Applied(Enum):
    ACTIVATED = "activated"
    CLOSED = "closed"            # failed or expired, nothing activated
    UNCHANGED = "unchanged"      # the transaction was already settled; webhooks are idempotent
    NOT_FOUND = "not_found"
    AMOUNT_MISMATCH = "amount_mismatch"


@dataclass(frozen=True)
class WebhookOutcome:
    outcome: Applied
    result: WebhookResult | None = None


class BillingService:
    def __init__(self, db_path: Path, provider: PaymentProvider, webhook_secret: str | None,
                 plans: SubscriptionPlans, event_bus: EventBus) -> None:
        self.db_path = db_path
        self.provider = provider
        self.webhook_secret = webhook_secret
        self.plans = plans
        self.events = event_bus

    # --- plans ----------------------------------------------------------------------------

    @staticmethod
    def catalogue() -> list[PlanInfo]:
        return [
            PlanInfo(code=PLAN_FREE, name=PLAN_NAMES[PLAN_FREE], price=0, currency=CURRENCY, period_days=None,
                     saved_route_limit=SAVED_ROUTE_LIMITS[PLAN_FREE], features=list(PLAN_FEATURES[PLAN_FREE])),
            PlanInfo(code=PLAN_PLUS, name=PLAN_NAMES[PLAN_PLUS], price=PLUS_PRICE, currency=CURRENCY,
                     period_days=PLUS_PERIOD.days, saved_route_limit=SAVED_ROUTE_LIMITS[PLAN_PLUS],
                     features=list(PLAN_FEATURES[PLAN_FREE] + PLAN_FEATURES[PLAN_PLUS])),
        ]

    # --- checkout -------------------------------------------------------------------------

    def _require_webhook(self) -> str:
        if not self.webhook_secret:
            # Without the secret no payment result can be verified, so no charge is created.
            raise ContractUnavailable("Payments are not configured yet (PAYMENT_WEBHOOK_SECRET is empty).")
        return self.webhook_secret

    def checkout(self, user_id: UUID, plan: str) -> tuple[Checkout, bool]:
        """A QRIS charge for the plan. An unexpired pending charge of the same plan is returned
        again instead of a new one. Returns (checkout, created)."""
        self._require_webhook()
        now = datetime.now(UTC)
        amount = PLAN_PRICES[plan]
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM payment_transactions WHERE user_id = ? AND plan = ? AND status = 'pending' "
                "AND expires_at > ? ORDER BY created_at DESC LIMIT 1",
                (str(user_id), plan, _stamp(now)),
            ).fetchone()
            created = row is None
            if created:
                transaction_id = str(uuid4())
                charge = self.provider.create_charge(transaction_id, amount, CURRENCY)
                connection.execute(
                    "INSERT INTO payment_transactions (id, user_id, plan, amount, currency, provider, qr_payload, "
                    "status, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                    (transaction_id, str(user_id), plan, amount, CURRENCY, charge.provider, charge.qr_payload,
                     _stamp(now), _stamp(now + CHECKOUT_EXPIRY)),
                )
                row = connection.execute("SELECT * FROM payment_transactions WHERE id = ?", (transaction_id,)).fetchone()
        return Checkout(
            transaction_id=row["id"], plan=row["plan"], amount=row["amount"], currency=row["currency"],
            provider=row["provider"], qr_payload=row["qr_payload"], status=_status(row, now),
            created_at=row["created_at"], expires_at=row["expires_at"],
        ), created

    # --- subscription ---------------------------------------------------------------------

    def subscription(self, user_id: UUID) -> SubscriptionStatus:
        now = datetime.now(UTC)
        plan = self.plans.plan_for(user_id)
        with connection_to(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM payment_transactions WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 1",
                (str(user_id),),
            ).fetchone()
        latest = None if row is None else TransactionSummary(
            id=row["id"], plan=row["plan"], amount=row["amount"], status=_status(row, now),
            created_at=row["created_at"], expires_at=row["expires_at"], paid_at=row["paid_at"],
        )
        return SubscriptionStatus(plan=plan.code, active_until=plan.active_until, latest_transaction=latest)

    # --- webhook --------------------------------------------------------------------------

    def signature_valid(self, body: bytes, signature: str | None) -> bool:
        secret = self._require_webhook()
        if not signature:
            return False
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip().lower())

    def apply_webhook(self, payload: PaymentWebhook) -> WebhookOutcome:
        """Settle a charge, as payment gateways do:

        - A payment counts only if the provider received it before the QR expired (its own
          paid_at, so network delay before the webhook arrives does not matter).
        - A successful payment renews Plus: active for 30 days from the webhook, replacing the
          end of a period that is still running (no stacking).
        - Settled transactions (paid, failed, expired) are final. Repeated or conflicting
          deliveries are acknowledged with the stored result so the provider stops retrying.
        """
        now = datetime.now(UTC)
        transaction_id = str(payload.transaction_id)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM payment_transactions WHERE id = ?", (transaction_id,)).fetchone()
            if row is None:
                return WebhookOutcome(Applied.NOT_FOUND)
            if payload.amount != row["amount"]:
                return WebhookOutcome(Applied.AMOUNT_MISMATCH)
            if row["status"] != "pending":
                if payload.status != row["status"]:
                    logger.warning("Payment %s is already %s; %s notification ignored",
                                   transaction_id, row["status"], payload.status)
                ends = connection.execute(
                    "SELECT ends_at FROM subscriptions WHERE transaction_id = ?", (transaction_id,)
                ).fetchone()
                return WebhookOutcome(Applied.UNCHANGED, WebhookResult(
                    transaction_id=transaction_id, status=row["status"], active_until=ends["ends_at"] if ends else None,
                ))
            status = payload.status
            if status == "paid" and payload.paid_at > datetime.fromisoformat(row["expires_at"]):
                logger.warning("Payment %s reported paid after its QR expired; not activated", transaction_id)
                status = "expired"
            if status != "paid":
                connection.execute("UPDATE payment_transactions SET status = ? WHERE id = ?", (status, transaction_id))
                return WebhookOutcome(Applied.CLOSED, WebhookResult(
                    transaction_id=transaction_id, status=status, active_until=None,
                ))
            ends = now + PLUS_PERIOD
            connection.execute(
                "INSERT INTO subscriptions (id, user_id, transaction_id, plan, starts_at, ends_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (str(uuid4()), row["user_id"], transaction_id, row["plan"], _stamp(now), _stamp(ends), _stamp(now)),
            )
            connection.execute(
                "UPDATE payment_transactions SET status = 'paid', paid_at = ? WHERE id = ?",
                (_stamp(payload.paid_at), transaction_id),
            )
            activated = SubscriptionActivated(
                user_id=row["user_id"], transaction_id=transaction_id, plan=row["plan"], active_until=ends, at=now,
            )
        self.events.publish(activated)
        return WebhookOutcome(Applied.ACTIVATED, WebhookResult(
            transaction_id=transaction_id, status="paid", active_until=ends,
        ))
