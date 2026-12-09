import hashlib
import hmac
import json
import secrets
import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from src.config.database import connection_to, initialize_database
from src.config.settings import Settings
from src.events import SubscriptionActivated
from src.main import create_app
from src.modules.billing.constants import CHECKOUT_EXPIRY, PLUS_PERIOD, PLUS_PRICE, SAVED_ROUTE_LIMITS
from src.modules.billing.models import PaymentWebhook
from src.modules.identity.models import Role

WEBHOOK_SECRET = secrets.token_hex(32)
ROUTE = {"name": "Rute harian", "origin": {"latitude": -6.9, "longitude": 107.6},
         "destination": {"latitude": -6.91, "longitude": 107.61}}


def sign(body: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def billing(settings, make_user, authenticate):
    configured = settings.model_copy(update={"payment_webhook_secret": SecretStr(WEBHOOK_SECRET)})
    with TestClient(create_app(configured)) as client:
        make_user("pembeli.plus")
        client.buyer = authenticate(client, "pembeli.plus")
        client.settings = configured
        yield client


def checkout(client, headers=None):
    return client.post("/api/subscriptions/checkout", json={"plan": "plus"}, headers=headers or client.buyer)


def webhook(client, transaction_id, status="paid", amount=PLUS_PRICE, secret=WEBHOOK_SECRET, signature=None,
            paid_at=None):
    payload = {"transaction_id": transaction_id, "status": status, "amount": amount}
    if status == "paid":
        payload["paid_at"] = (paid_at or datetime.now(UTC)).isoformat()
    body = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "X-Signature": signature if signature is not None else sign(body, secret)}
    return client.post("/api/payments/webhook", content=body, headers=headers)


def subscription(client):
    return client.get("/api/subscriptions/me", headers=client.buyer).json()


def test_plans_list_price_period_and_entitlements(anonymous):
    plans = {plan["code"]: plan for plan in anonymous.get("/api/plans").json()}
    assert plans["gratis"]["price"] == 0 and plans["gratis"]["period_days"] is None
    assert plans["gratis"]["saved_route_limit"] == 1
    assert plans["plus"]["price"] == 15_000 and plans["plus"]["currency"] == "IDR"
    assert plans["plus"]["period_days"] == 30 and plans["plus"]["saved_route_limit"] == 10
    assert {"Peringatan rute", "Saran jam berangkat", "Rute lari melingkar", "Penilaian risiko jadwal lari"} <= set(
        plans["plus"]["features"]
    )


def test_checkout_needs_a_session(billing):
    assert billing.post("/api/subscriptions/checkout", json={"plan": "plus"}).status_code == 401


def test_checkout_returns_a_mock_qris_charge_and_reuses_the_pending_one(billing):
    first = checkout(billing)
    assert first.status_code == 201
    body = first.json()
    assert body["amount"] == PLUS_PRICE and body["currency"] == "IDR" and body["status"] == "pending"
    assert body["provider"] == "qris_tiruan"
    assert body["transaction_id"] in body["qr_payload"] and body["qr_payload"].startswith("RUAS-QRIS-TIRUAN|")
    created, expires = datetime.fromisoformat(body["created_at"]), datetime.fromisoformat(body["expires_at"])
    assert expires - created == CHECKOUT_EXPIRY
    again = checkout(billing)
    assert again.status_code == 200 and again.json()["transaction_id"] == body["transaction_id"]


def test_only_plus_can_be_bought(billing):
    response = billing.post("/api/subscriptions/checkout", json={"plan": "gratis"}, headers=billing.buyer)
    assert response.status_code == 422


def test_payments_are_unavailable_until_the_webhook_secret_is_set(client):
    response = client.post("/api/subscriptions/checkout", json={"plan": "plus"}, headers=client.headers)
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
    response = client.post("/api/payments/webhook", content=b"{}", headers={"X-Signature": "00"})
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


def test_webhook_rejects_missing_or_wrong_signatures(billing):
    transaction = checkout(billing).json()["transaction_id"]
    assert webhook(billing, transaction, signature="").status_code == 401
    assert webhook(billing, transaction, secret=secrets.token_hex(32)).status_code == 401
    body = json.dumps({"transaction_id": transaction, "status": "paid", "amount": PLUS_PRICE}).encode()
    tampered = body.replace(b'"paid"', b'"paid" ')
    response = billing.post("/api/payments/webhook", content=tampered, headers={"X-Signature": sign(body)})
    assert response.status_code == 401
    assert subscription(billing)["plan"] == "gratis"
    assert subscription(billing)["latest_transaction"]["status"] == "pending"


def test_paid_webhook_activates_plus_for_30_days(billing):
    transaction = checkout(billing).json()["transaction_id"]
    before = datetime.now(UTC)
    response = webhook(billing, transaction)
    assert response.status_code == 200
    active_until = datetime.fromisoformat(response.json()["active_until"])
    assert before + PLUS_PERIOD <= active_until <= datetime.now(UTC) + PLUS_PERIOD

    mine = subscription(billing)
    assert mine["plan"] == "plus" and datetime.fromisoformat(mine["active_until"]) == active_until
    assert mine["latest_transaction"]["status"] == "paid" and mine["latest_transaction"]["paid_at"]
    profile = billing.get("/api/auth/me/profile", headers=billing.buyer).json()
    assert profile["plan"]["code"] == "plus"


def test_plus_raises_the_saved_route_limit(billing):
    for _ in range(SAVED_ROUTE_LIMITS["gratis"]):
        assert billing.post("/api/saved-routes", json=ROUTE, headers=billing.buyer).status_code == 201
    assert billing.post("/api/saved-routes", json=ROUTE, headers=billing.buyer).status_code == 403
    webhook(billing, checkout(billing).json()["transaction_id"])
    assert billing.post("/api/saved-routes", json=ROUTE, headers=billing.buyer).status_code == 201
    # Past the plan check; the routes cannot be evaluated here because ORS is not configured.
    alerts = billing.get("/api/alerts", headers=billing.buyer)
    assert alerts.status_code == 503 and alerts.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


def test_repeated_webhook_changes_nothing(billing):
    transaction = checkout(billing).json()["transaction_id"]
    first = webhook(billing, transaction).json()
    again = webhook(billing, transaction)
    assert again.status_code == 200 and again.json() == first
    with connection_to(billing.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0] == 1


def test_concurrent_deliveries_activate_once(billing):
    transaction = checkout(billing).json()["transaction_id"]
    service = billing.app.state.billing
    payload = PaymentWebhook(transaction_id=transaction, status="paid", amount=PLUS_PRICE, paid_at=datetime.now(UTC))
    threads = [threading.Thread(target=service.apply_webhook, args=(payload,)) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with connection_to(billing.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM subscriptions").fetchone()[0] == 1


def test_paying_again_while_plus_is_active_renews_without_stacking(billing):
    webhook(billing, checkout(billing).json()["transaction_id"])
    before = datetime.now(UTC)
    second = datetime.fromisoformat(webhook(billing, checkout(billing).json()["transaction_id"]).json()["active_until"])
    assert before + PLUS_PERIOD <= second <= datetime.now(UTC) + PLUS_PERIOD
    assert datetime.fromisoformat(subscription(billing)["active_until"]) == second


def test_failed_payment_closes_the_charge_without_plus(billing):
    transaction = checkout(billing).json()["transaction_id"]
    response = webhook(billing, transaction, status="failed")
    assert response.status_code == 200 and response.json() == {
        "transaction_id": transaction, "status": "failed", "active_until": None,
    }
    late = webhook(billing, transaction, status="paid")  # settled transactions are final
    assert late.status_code == 200 and late.json()["status"] == "failed"
    assert subscription(billing)["plan"] == "gratis"
    assert checkout(billing).status_code == 201  # a closed charge is not reused


def test_webhook_checks_the_transaction_and_amount(billing):
    transaction = checkout(billing).json()["transaction_id"]
    assert webhook(billing, transaction, amount=PLUS_PRICE - 1).status_code == 409
    unknown = webhook(billing, "7a1f8d0e-2c1b-4b8e-9d3a-5f6e7a8b9c0d")
    assert unknown.status_code == 404
    body = b'{"transaction_id": "bukan-uuid", "status": "failed", "amount": 15000}'
    invalid = billing.post("/api/payments/webhook", content=body, headers={"X-Signature": sign(body)})
    assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "validation_error"
    assert invalid.json()["error"]["issues"][0]["field"][:2] == ["body", "transaction_id"]
    assert subscription(billing)["plan"] == "gratis"


def test_expired_qr_is_reported_on_read_and_a_new_charge_is_made(billing):
    transaction = checkout(billing).json()["transaction_id"]
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat(timespec="microseconds")
    with connection_to(billing.settings.db_path) as connection:
        connection.execute("UPDATE payment_transactions SET expires_at = ? WHERE id = ?", (past, transaction))
    assert subscription(billing)["latest_transaction"]["status"] == "expired"
    fresh = checkout(billing)
    assert fresh.status_code == 201 and fresh.json()["transaction_id"] != transaction


def test_payment_received_after_the_qr_expired_does_not_activate(billing):
    transaction = checkout(billing).json()
    late = datetime.fromisoformat(transaction["expires_at"]) + timedelta(seconds=1)
    response = webhook(billing, transaction["transaction_id"], paid_at=late)
    assert response.status_code == 200 and response.json()["status"] == "expired"
    assert response.json()["active_until"] is None
    assert subscription(billing)["plan"] == "gratis"
    assert webhook(billing, transaction["transaction_id"]).json()["status"] == "expired"


def test_payment_made_in_time_counts_even_if_the_webhook_arrives_late(billing):
    transaction = checkout(billing).json()
    paid_at = datetime.now(UTC) - timedelta(seconds=2)
    past = (paid_at + timedelta(seconds=1)).isoformat(timespec="microseconds")
    with connection_to(billing.settings.db_path) as connection:  # the QR expired while the webhook was in transit
        connection.execute("UPDATE payment_transactions SET expires_at = ? WHERE id = ?", (past, transaction["transaction_id"]))
    assert webhook(billing, transaction["transaction_id"], paid_at=paid_at).json()["status"] == "paid"
    mine = subscription(billing)
    assert mine["plan"] == "plus"
    assert datetime.fromisoformat(mine["latest_transaction"]["paid_at"]) == paid_at


def test_paid_result_needs_the_provider_payment_time(billing):
    transaction = checkout(billing).json()["transaction_id"]
    body = json.dumps({"transaction_id": transaction, "status": "paid", "amount": PLUS_PRICE}).encode()
    response = billing.post("/api/payments/webhook", content=body, headers={"X-Signature": sign(body)})
    assert response.status_code == 422
    naive = json.dumps({"transaction_id": transaction, "status": "paid", "amount": PLUS_PRICE,
                        "paid_at": "2026-12-04T10:00:00"}).encode()
    assert billing.post("/api/payments/webhook", content=naive, headers={"X-Signature": sign(naive)}).status_code == 422


def test_plus_ends_when_the_period_is_over(billing):
    webhook(billing, checkout(billing).json()["transaction_id"])
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat(timespec="microseconds")
    with connection_to(billing.settings.db_path) as connection:
        connection.execute("UPDATE subscriptions SET ends_at = ?", (past,))
    mine = subscription(billing)
    assert mine["plan"] == "gratis" and mine["active_until"] is None
    assert billing.get("/api/alerts", headers=billing.buyer).status_code == 403


def test_activation_publishes_subscription_activated(billing):
    events = []
    billing.app.state.event_bus.subscribe(SubscriptionActivated, events.append)
    transaction = checkout(billing).json()["transaction_id"]
    webhook(billing, transaction)
    webhook(billing, transaction)
    assert [(e.transaction_id, e.plan) for e in events] == [(transaction, "plus")]


def test_webhook_secret_must_be_long(settings):
    with pytest.raises(ValidationError):
        Settings(db_path=settings.db_path, jwt_secret=settings.jwt_secret, payment_webhook_secret="pendek")


def test_billing_migration_is_idempotent(settings):
    initialize_database(settings.db_path)
    initialize_database(settings.db_path)
    with connection_to(settings.db_path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"payment_transactions", "subscriptions"} <= tables


# --- developer usage ------------------------------------------------------------------------


@pytest.fixture
def developer(anonymous, make_user, authenticate):
    make_user("key.admin", Role.ADMIN)
    admin = authenticate(anonymous, "key.admin")
    created = anonymous.post("/api/admin/api-keys", json={"name": "Mitra Uji", "kind": "mitra", "reason": "Uji pemakaian"},
                             headers=admin).json()
    anonymous.admin, anonymous.key = admin, created
    return anonymous


def test_developer_usage_needs_a_valid_key(developer):
    assert developer.get("/api/developer/usage").status_code == 401
    assert developer.get("/api/developer/usage", headers={"X-API-Key": "ruas_salah"}).status_code == 401


def test_developer_usage_reports_quota_without_counting(developer):
    headers = {"X-API-Key": developer.key["api_key"]}
    first = developer.get("/api/developer/usage", headers=headers).json()
    assert first["requests_today"] == 0 and first["remaining_today"] == 1000 and first["kind"] == "mitra"
    assert developer.get("/api/developer/usage", headers=headers).json()["requests_today"] == 0
    developer.app.state.api_client_repository.authorize(developer.key["api_key"], "risk:read")
    usage = developer.get("/api/developer/usage", headers=headers).json()
    assert usage["requests_today"] == 1 and usage["remaining_today"] == 999 and usage["total_requests"] == 1
    resets = datetime.fromisoformat(usage["resets_at"])
    assert resets > datetime.now(UTC) and resets.utcoffset() == timedelta(hours=7)
    assert (resets.hour, resets.minute) == (0, 0)


def test_revoked_key_has_no_usage(developer):
    developer.request("DELETE", f"/api/admin/api-keys/{developer.key['id']}", json={"reason": "Kunci dicabut"},
                      headers=developer.admin)
    assert developer.get("/api/developer/usage", headers={"X-API-Key": developer.key["api_key"]}).status_code == 401


def test_admin_accounts_cannot_subscribe(billing, make_user, authenticate):
    make_user("mod.admin", Role.ADMIN)
    response = checkout(billing, authenticate(billing, "mod.admin"))
    assert response.status_code == 403 and "moderation only" in response.json()["error"]["message"]
