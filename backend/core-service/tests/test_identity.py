from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from conftest import DEMO_PASSWORD
from src.config.database import connection_to
from src.config.settings import Settings
from src.main import create_app
from src.modules.identity.constants import (
    JWT_CLOCK_SKEW_SECONDS,
    LOGIN_MAX_ATTEMPTS_PER_ACCOUNT,
    LOGIN_MAX_ATTEMPTS_PER_IP,
    LOGIN_WINDOW_SECONDS,
)
from src.modules.identity.models import Role
from src.modules.identity.rate_limit import LoginLimiter
from src.modules.identity.security import AUDIENCE, ISSUER

REPORTS = "/api/road-reports"
TOKEN = "/api/auth/token"
ME = "/api/auth/me"
SAMPLE = {"latitude": -6.89, "longitude": 107.61, "description": "Laporan uji", "incident_type": "obstacle", "severity": "low",
          "position": {"latitude": -6.89, "longitude": 107.61, "accuracy_meters": 10}}
SPAM = {"status": "spam", "reason": "Laporan iklan berulang"}


@pytest.mark.parametrize("role", [Role.USER, Role.ADMIN])
def test_login_and_me(anonymous, make_user, role):
    user = make_user(role=role)
    response = anonymous.post(
        TOKEN, data={"grant_type": "password", "username": user.username, "password": DEMO_PASSWORD}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    token = response.json()
    assert token["token_type"] == "bearer"
    assert token["expires_in"] == 1800

    response = anonymous.get(ME, headers={"Authorization": f"Bearer {token['access_token']}"})
    assert response.status_code == 200
    assert response.json() == user.model_dump(mode="json")
    assert "password_hash" not in response.json()


def test_failed_login_is_identical_for_wrong_password_unknown_and_inactive(
    anonymous, make_user, settings
):
    make_user()
    inactive = make_user("demo.inactive")
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE users SET is_active = 0 WHERE id = ?", (str(inactive.id),))
        stored = connection.execute(
            "SELECT password_hash FROM users WHERE id = ?", (str(inactive.id),)
        ).fetchone()[0]
    assert stored.startswith("$argon2id$")
    assert DEMO_PASSWORD not in stored

    responses = [
        anonymous.post(TOKEN, data={"username": username, "password": password})
        for username, password in [
            ("demo.user", "wrong-password"),
            ("missing", DEMO_PASSWORD),
            (inactive.username, DEMO_PASSWORD),
        ]
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.json() == responses[0].json()


@pytest.mark.parametrize(
    "case", ["malformed", "expired", "signature", "audience", "issuer", "missing_exp", "use"]
)
def test_invalid_token_is_rejected(anonymous, make_user, jwt_secret, case):
    user = make_user()
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "iat": now - timedelta(hours=1),
        "exp": now + timedelta(minutes=5),
        "iss": ISSUER,
        "aud": AUDIENCE,
        "token_use": "access",
    }
    key = bytes.fromhex(jwt_secret)
    match case:
        case "expired":
            claims["exp"] = now - timedelta(seconds=JWT_CLOCK_SKEW_SECONDS + 1)
        case "signature":
            key = bytes(reversed(key))
        case "audience":
            claims["aud"] = "other-api"
        case "issuer":
            claims["iss"] = "other-issuer"
        case "missing_exp":
            del claims["exp"]
        case "use":
            claims["token_use"] = "refresh"

    token = "invalid" if case == "malformed" else jwt.encode(claims, key, algorithm="HS256")
    assert anonymous.get(ME, headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.parametrize("account_change", ["disabled", "removed"])
def test_issued_token_is_rejected_when_account_is_no_longer_active(
    anonymous, make_user, authenticate, settings, account_change
):
    user = make_user()
    headers = authenticate(anonymous)
    with connection_to(settings.db_path) as connection:
        if account_change == "disabled":
            connection.execute("UPDATE users SET is_active = 0 WHERE id = ?", (str(user.id),))
        else:
            connection.execute("DELETE FROM users WHERE id = ?", (str(user.id),))
    assert anonymous.get(ME, headers=headers).status_code == 401


def test_missing_token_and_client_identity_headers(anonymous):
    fake_identity = {"X-User-ID": str(uuid4()), "X-Role": "ADMIN"}
    for response in [
        anonymous.get(ME),
        anonymous.post(REPORTS, json=SAMPLE, headers=fake_identity),
        anonymous.patch(f"{REPORTS}/{uuid4()}/moderation", json=SPAM),
    ]:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"


def test_role_cannot_be_set_in_login_or_report_request(anonymous, make_user):
    make_user()
    token = anonymous.post(
        TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD, "role": "ADMIN"}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}", "X-Role": "ADMIN"}
    assert anonymous.get(ME, headers=headers).json()["role"] == "USER"
    assert anonymous.post(REPORTS, headers=headers, json={**SAMPLE, "role": "ADMIN"}).status_code == 422
    assert anonymous.post(
        REPORTS, headers=headers, json={**SAMPLE, "verification_status": "verified"}
    ).status_code == 422
    assert anonymous.patch(f"{REPORTS}/{uuid4()}/moderation", headers=headers, json=SPAM).status_code == 403


def test_rbac_admin_moderation_public_reads_and_restart(anonymous, make_user, authenticate, settings):
    make_user()
    make_user("demo.admin", Role.ADMIN)
    user_headers = authenticate(anonymous)
    admin_headers = authenticate(anonymous, "demo.admin")

    created = anonymous.post(REPORTS, headers=user_headers, json=SAMPLE)
    assert created.status_code == 201
    detail_path = created.headers["location"]
    moderation_path = f"{detail_path}/moderation"
    assert anonymous.patch(moderation_path, headers=user_headers, json=SPAM).status_code == 403
    assert anonymous.get(detail_path).status_code == 200

    # ADMIN accounts only moderate: they cannot add reports of their own.
    assert anonymous.post(REPORTS, headers=admin_headers, json=SAMPLE).status_code == 403
    away = {**SAMPLE, "latitude": -6.95, "position": {**SAMPLE["position"], "latitude": -6.95}}
    kept = anonymous.post(REPORTS, headers=user_headers, json=away)
    assert kept.status_code == 201
    assert anonymous.patch(moderation_path, headers=admin_headers, json={"status": "visible", "reason": "Bukan spam"}).status_code == 422
    assert anonymous.patch(moderation_path, headers=admin_headers, json=SPAM).status_code == 204
    assert anonymous.patch(moderation_path, headers=admin_headers, json=SPAM).status_code == 409
    assert anonymous.patch(f"{REPORTS}/{uuid4()}/moderation", headers=admin_headers, json=SPAM).status_code == 404

    with TestClient(create_app(settings)) as restarted:
        assert restarted.get("/api/health").status_code == 200
        assert restarted.get(detail_path).status_code == 404
        assert [item["id"] for item in restarted.get(REPORTS).json()["items"]] == [kept.json()["id"]]
        assert restarted.get(ME, headers=user_headers).json()["role"] == "USER"
        assert restarted.get(ME, headers=authenticate(restarted, "demo.admin")).json()["role"] == "ADMIN"


def test_role_is_loaded_from_database_for_each_request(anonymous, make_user, authenticate, settings):
    user = make_user("demo.admin", Role.ADMIN)
    headers = authenticate(anonymous, user.username)
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE users SET role = ? WHERE id = ?", ("USER", str(user.id)))
    assert anonymous.get(ME, headers=headers).json()["role"] == "USER"
    assert anonymous.patch(f"{REPORTS}/{uuid4()}/moderation", headers=headers, json=SPAM).status_code == 403


def test_openapi_oauth2_protects_only_required_operations(anonymous):
    spec = anonymous.get("/api/openapi.json").json()
    scheme = spec["components"]["securitySchemes"]["RuasOAuth2"]
    assert scheme["type"] == "oauth2"
    assert scheme["flows"]["password"]["tokenUrl"] == TOKEN
    paths = spec["paths"]
    assert "application/x-www-form-urlencoded" in paths[TOKEN]["post"]["requestBody"]["content"]

    patch = paths[f"{REPORTS}/{{report_id}}/moderation"]["patch"]
    assert f"{REPORTS}/{{report_id}}/verification" not in paths
    for operation in [paths[ME]["get"], paths[REPORTS]["post"], patch]:
        assert operation["security"] == [{"RuasOAuth2": []}]
    assert "403" in patch["responses"]
    for operation in [
        paths["/api/health"]["get"], paths[TOKEN]["post"], paths[REPORTS]["get"],
        paths[f"{REPORTS}/{{report_id}}"]["get"],
    ]:
        assert "security" not in operation


@pytest.fixture
def frozen_clock(monkeypatch):
    from src.modules.identity import rate_limit

    now = [100.0]
    monkeypatch.setattr(rate_limit, "monotonic", lambda: now[0])
    return now


@pytest.fixture
def behind_gateway(settings):
    # The Compose gateway reaches the core from a private Docker address and sets X-Real-IP.
    with TestClient(create_app(settings), client=("172.18.0.3", 50000)) as client:
        yield client


def login_from(client, ip, username, password=DEMO_PASSWORD, extra_headers=None):
    headers = {"X-Real-IP": ip, **(extra_headers or {})}
    return client.post(TOKEN, data={"username": username, "password": password}, headers=headers)


def test_login_limit_per_ip_spans_usernames_and_ignores_client_supplied_ip_headers(
    behind_gateway, frozen_clock
):
    for index in range(LOGIN_MAX_ATTEMPTS_PER_IP):
        assert login_from(behind_gateway, "198.51.100.7", f"unknown{index}").status_code == 401

    blocked = login_from(
        behind_gateway, "198.51.100.7", "different",
        extra_headers={"CF-Connecting-IP": "192.0.2.1", "X-Forwarded-For": "192.0.2.1"},
    )
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == str(LOGIN_WINDOW_SECONDS)
    assert blocked.json()["error"]["code"] == "too_many_requests"

    # Another client behind the same gateway keeps its own budget.
    assert login_from(behind_gateway, "203.0.113.9", "different").status_code == 401
    frozen_clock[0] += LOGIN_WINDOW_SECONDS
    assert login_from(behind_gateway, "198.51.100.7", "different").status_code == 401


def test_login_limit_per_account_spans_ips(behind_gateway, make_user, frozen_clock):
    make_user()
    for index in range(LOGIN_MAX_ATTEMPTS_PER_ACCOUNT):
        response = login_from(behind_gateway, f"198.51.100.{index + 1}", "demo.user", "wrong-password")
        assert response.status_code == 401

    # The real password is refused too while this account's budget is spent.
    blocked = login_from(behind_gateway, "203.0.113.50", "demo.user")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == str(LOGIN_WINDOW_SECONDS)
    # Other accounts from the same addresses are unaffected.
    assert login_from(behind_gateway, "198.51.100.1", "other.user").status_code == 401
    frozen_clock[0] += LOGIN_WINDOW_SECONDS
    assert login_from(behind_gateway, "203.0.113.50", "demo.user").status_code == 200


def test_accounts_differing_only_in_case_keep_separate_budgets(behind_gateway, make_user, frozen_clock):
    # Usernames are matched exactly, so "Budi" and "budi" are two accounts.
    make_user("Budi")
    make_user("budi")
    for index in range(LOGIN_MAX_ATTEMPTS_PER_ACCOUNT):
        assert login_from(behind_gateway, f"198.51.100.{index + 1}", "Budi", "wrong-password").status_code == 401
    assert login_from(behind_gateway, "203.0.113.4", "Budi").status_code == 429
    assert login_from(behind_gateway, "203.0.113.4", "budi").status_code == 200


def test_ipv6_clients_share_one_budget_per_64_prefix(behind_gateway, frozen_clock):
    for index in range(LOGIN_MAX_ATTEMPTS_PER_IP):
        address = f"2001:db8:1:2::{index + 1:x}"
        assert login_from(behind_gateway, address, f"spray{index}").status_code == 401
    # A new address in the same /64 does not bring a fresh budget...
    assert login_from(behind_gateway, "2001:db8:1:2:ffff::1", "spray.next").status_code == 429
    # ...while a different /64 does.
    assert login_from(behind_gateway, "2001:db8:1:3::1", "spray.next").status_code == 401


def test_x_real_ip_from_untrusted_peer_does_not_pick_the_bucket(anonymous, frozen_clock):
    # TestClient's default peer is not a private address, so X-Real-IP is ignored and every
    # request lands in the peer's own bucket whatever address the caller claims.
    for index in range(LOGIN_MAX_ATTEMPTS_PER_IP):
        assert login_from(anonymous, f"198.51.100.{index + 1}", f"user{index}").status_code == 401
    assert login_from(anonymous, "203.0.113.200", "fresh.user").status_code == 429


def test_missing_or_weak_secret_fails_without_echoing_value(monkeypatch):
    monkeypatch.delenv("RUAS_JWT_SECRET", raising=False)
    with pytest.raises(ValidationError, match="RUAS_JWT_SECRET"):
        Settings.from_environment()
    for bad_secret in ["test-invalid-secret", "a" * 64]:
        monkeypatch.setenv("RUAS_JWT_SECRET", bad_secret)
        with pytest.raises(ValidationError, match="RUAS_JWT_SECRET") as exc:
            Settings.from_environment()
        assert bad_secret not in str(exc.value)


def test_login_limiter_bounds_and_releases_parallel_hash_slots():
    limiter = LoginLimiter()
    with limiter.attempt("198.51.100.1", "first"):
        with limiter.attempt("198.51.100.2", "second"):
            with pytest.raises(HTTPException) as full, limiter.attempt("198.51.100.3", "third"):
                pytest.fail("A third parallel attempt was admitted")
            assert full.value.status_code == 429
            assert full.value.headers == {"Retry-After": "1"}
        with limiter.attempt("198.51.100.3", "third"):
            pass


def test_login_limiter_retry_after_uses_the_longest_wait_and_rejections_are_not_counted(
    frozen_clock,
):
    limiter = LoginLimiter(per_ip=2, per_account=3, window=60)
    with limiter.attempt("198.51.100.1", "x@example.test"):  # t=100
        pass
    frozen_clock[0] += 20  # t=120
    with limiter.attempt("198.51.100.1", "a@example.test"):
        pass
    frozen_clock[0] += 10  # t=130
    for ip in ["198.51.100.2", "198.51.100.3"]:
        with limiter.attempt(ip, "a@example.test"):
            pass
    # IP budget frees at t=160 (30 s), account budget at t=180 (50 s): the longer wait wins.
    with pytest.raises(HTTPException) as blocked, limiter.attempt("198.51.100.1", "a@example.test"):
        pytest.fail("Attempt admitted past both budgets")
    assert blocked.value.headers == {"Retry-After": "50"}

    frozen_clock[0] += 10  # t=140
    for _ in range(5):
        with pytest.raises(HTTPException), limiter.attempt("198.51.100.1", "b@example.test"):
            pass
    frozen_clock[0] += 20  # t=160: the t=100 attempt has left the IP window
    # Rejected attempts above were not recorded, so one IP slot is free again.
    with limiter.attempt("198.51.100.1", "b@example.test"):
        pass


def test_login_limiter_forgets_idle_keys(frozen_clock):
    limiter = LoginLimiter(window=60)
    for index in range(50):
        with limiter.attempt(f"198.51.100.{index}", f"user{index}"):
            pass
    assert limiter.tracked_keys() == 100
    frozen_clock[0] += 61
    with limiter.attempt("203.0.113.1", "fresh"):
        pass
    assert limiter.tracked_keys() == 2


def test_username_and_email_of_one_account_share_one_budget(behind_gateway, make_user, frozen_clock):
    make_user("ops.admin", Role.ADMIN, email="ops@example.test")
    for index in range(LOGIN_MAX_ATTEMPTS_PER_ACCOUNT):
        identifier = "ops.admin" if index % 2 else "OPS@example.test"
        assert login_from(behind_gateway, f"198.51.100.{index + 1}", identifier, "wrong-password").status_code == 401
    assert login_from(behind_gateway, "203.0.113.4", "ops.admin").status_code == 429
    assert login_from(behind_gateway, "203.0.113.5", "ops@example.test").status_code == 429


def test_limiter_refuses_unseen_keys_when_full_and_recovers_after_sweep(frozen_clock):
    from src.modules.identity.rate_limit import RegisterLimiter

    limiter = RegisterLimiter(per_ip=5, window=3600, max_keys=3)
    for index in range(3):
        with limiter.attempt(f"198.51.100.{index}"):
            pass
    with limiter.attempt("198.51.100.0"):  # a known key still works
        pass
    with pytest.raises(HTTPException) as full, limiter.attempt("203.0.113.1"):
        pytest.fail("Unseen key admitted past the cap")
    assert full.value.status_code == 429
    frozen_clock[0] += 3600
    with limiter.attempt("203.0.113.1"):  # old keys swept, room again
        pass
    assert limiter.tracked_keys() == 1


def test_register_limiter_sweeps_idle_keys_every_minute_not_every_window(frozen_clock):
    from src.modules.identity.rate_limit import RegisterLimiter

    limiter = RegisterLimiter(per_ip=5, window=90)
    with limiter.attempt("198.51.100.1"):
        pass
    frozen_clock[0] += 91  # past the window and past one sweep interval
    with limiter.attempt("198.51.100.2"):
        pass
    assert limiter.tracked_keys() == 1


@pytest.mark.parametrize(("issued_offset", "accepted"), [(10, True), (JWT_CLOCK_SKEW_SECONDS + 30, False)])
def test_small_clock_skew_on_iat_is_tolerated(anonymous, make_user, jwt_secret, issued_offset, accepted):
    # A clock that steps back slightly (WSL2/VM time sync) must not reject a fresh token.
    user = make_user()
    now = datetime.now(UTC)
    claims = {"sub": str(user.id), "iat": now + timedelta(seconds=issued_offset), "exp": now + timedelta(minutes=30),
              "iss": ISSUER, "aud": AUDIENCE, "token_use": "access"}
    token = jwt.encode(claims, bytes.fromhex(jwt_secret), algorithm="HS256")
    status = anonymous.get(ME, headers={"Authorization": f"Bearer {token}"}).status_code
    assert status == (200 if accepted else 401)
