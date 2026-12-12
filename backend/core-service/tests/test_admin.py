import json
from uuid import uuid4

import pytest

from conftest import DEMO_PASSWORD
from src.config.database import connection_to
from src.modules.identity.constants import API_KEY_DAILY_QUOTA_BY_KIND, API_KEY_PREFIX
from src.modules.identity.models import Role
from src.modules.identity.security import hash_secret_token

KEYS = "/api/admin/api-keys"
TOKEN = "/api/auth/token"
REFRESH = "/api/auth/refresh"
ME = "/api/auth/me"
REASON = "Akses Risk API untuk mitra uji"


def status_path(user_id):
    return f"/api/admin/users/{user_id}/status"


def moderation_logs(settings):
    with connection_to(settings.db_path) as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM moderation_logs ORDER BY created_at")]


def create_key(client, headers, **overrides):
    payload = {"name": "Mitra Uji", "kind": "mitra", "reason": REASON, **overrides}
    return client.post(KEYS, json=payload, headers=headers)


# --- access control -----------------------------------------------------------------------


def test_admin_endpoints_require_an_admin(anonymous, make_user, authenticate):
    target = make_user("target.user")
    user_headers = authenticate(anonymous, "target.user")
    calls = [
        ("get", KEYS, None),
        ("post", KEYS, {"name": "x", "kind": "mitra", "reason": REASON}),
        ("delete", f"{KEYS}/{uuid4()}", {"reason": REASON}),
        ("patch", status_path(target.id), {"status": "blocked", "reason": REASON}),
    ]
    for method, path, body in calls:
        kwargs = {"json": body} if body is not None else {}
        anonymous_response = anonymous.request(method, path, **kwargs)
        assert anonymous_response.status_code == 401
        user_response = anonymous.request(method, path, headers=user_headers, **kwargs)
        assert user_response.status_code == 403
        assert user_response.json()["error"]["code"] == "forbidden"


# --- API keys -----------------------------------------------------------------------------


def test_created_key_is_shown_once_and_stored_hashed(anonymous, admin_headers, settings):
    response = create_key(anonymous, admin_headers)
    assert response.status_code == 201
    created = response.json()
    key = created["api_key"]
    assert key.startswith(API_KEY_PREFIX) and len(key) > 40
    assert created["key_prefix"] == key[:len(created["key_prefix"])]
    assert created["kind"] == "mitra"
    assert created["scopes"] == ["risk:read"]
    assert created["daily_quota"] == API_KEY_DAILY_QUOTA_BY_KIND["mitra"] == 1000
    assert created["requests_today"] == 0 and created["revoked_at"] is None

    listed = anonymous.get(KEYS, headers=admin_headers).json()
    assert [item["id"] for item in listed] == [created["id"]]
    assert "api_key" not in listed[0] and "key_hash" not in listed[0]
    with connection_to(settings.db_path) as connection:
        row = connection.execute("SELECT key_hash FROM api_clients").fetchone()
        dump = "\n".join(map(str, connection.execute("SELECT * FROM api_clients").fetchone()))
    assert row["key_hash"] == hash_secret_token(key)
    assert key not in dump


@pytest.mark.parametrize(
    ("kind", "scopes", "quota"),
    [("mitra", ["risk:read"], 1000), ("bisnis", ["risk:read"], 50000), ("integrasi", ["certifications:write"], 10000)],
)
def test_kind_defaults(anonymous, admin_headers, kind, scopes, quota):
    created = create_key(anonymous, admin_headers, kind=kind).json()
    assert created["scopes"] == scopes
    assert created["daily_quota"] == quota


def test_explicit_quota_and_allowed_scope(anonymous, admin_headers):
    response = create_key(anonymous, admin_headers, kind="bisnis", daily_quota=25, scopes=["risk:read"])
    assert response.status_code == 201, response.json()
    created = response.json()
    assert created["daily_quota"] == 25 and created["scopes"] == ["risk:read"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"kind": "mitra", "scopes": ["certifications:write"]},
        {"kind": "integrasi", "scopes": ["risk:read"]},
        {"scopes": ["admin:*"]},
        {"scopes": []},
        {"kind": "unknown"},
        {"daily_quota": 0},
        {"reason": "   "},
        {"reason": "abc"},
        {"name": ""},
        {"api_key": "ruas_chosen_by_client"},
    ],
)
def test_invalid_key_requests_are_validation_errors(anonymous, admin_headers, settings, overrides):
    response = create_key(anonymous, admin_headers, **overrides)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert moderation_logs(settings) == []


def test_reason_is_required(anonymous, admin_headers):
    response = anonymous.post(KEYS, json={"name": "Mitra", "kind": "mitra"}, headers=admin_headers)
    assert response.status_code == 422
    assert ["body", "reason"] in [issue["field"] for issue in response.json()["error"]["issues"]]


def test_key_creation_and_revocation_are_logged_with_reason(anonymous, admin_headers, settings):
    created = create_key(anonymous, admin_headers).json()
    revoke = anonymous.request("DELETE", f"{KEYS}/{created['id']}", json={"reason": "Kontrak mitra selesai"}, headers=admin_headers)
    assert revoke.status_code == 200
    assert revoke.json()["revoked_at"] is not None
    assert "api_key" not in revoke.json()

    logs = moderation_logs(settings)
    assert [log["action"] for log in logs] == ["api_key.create", "api_key.revoke"]
    assert [log["reason"] for log in logs] == [REASON, "Kontrak mitra selesai"]
    admin_id = anonymous.get(ME, headers=admin_headers).json()["id"]
    assert {log["actor_id"] for log in logs} == {admin_id}
    assert {log["target_id"] for log in logs} == {created["id"]}
    assert json.loads(logs[0]["details"]) == {"daily_quota": 1000, "kind": "mitra", "name": "Mitra Uji", "scopes": ["risk:read"]}
    assert created["api_key"] not in json.dumps(logs)

    again = anonymous.request("DELETE", f"{KEYS}/{created['id']}", json={"reason": "Kontrak mitra selesai"}, headers=admin_headers)
    assert again.status_code == 404
    assert len(moderation_logs(settings)) == 2
    assert anonymous.get(KEYS, headers=admin_headers).json()[0]["revoked_at"] is not None


def test_revoke_requires_reason_and_known_key(anonymous, admin_headers):
    created = create_key(anonymous, admin_headers).json()
    assert anonymous.request("DELETE", f"{KEYS}/{created['id']}", headers=admin_headers).status_code == 422
    assert anonymous.request("DELETE", f"{KEYS}/{created['id']}", json={"reason": "x"}, headers=admin_headers).status_code == 422
    assert anonymous.request("DELETE", f"{KEYS}/{uuid4()}", json={"reason": REASON}, headers=admin_headers).status_code == 404


# --- account status -------------------------------------------------------------------------


def test_blocking_an_account_ends_all_its_access(anonymous, admin_headers, make_user, settings):
    user = make_user()
    pair = anonymous.post(TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD}).json()
    headers = {"Authorization": f"Bearer {pair['access_token']}"}

    response = anonymous.patch(status_path(user.id), json={"status": "blocked", "reason": "Spam laporan berulang"}, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert anonymous.get(ME, headers=headers).status_code == 401
    assert anonymous.post(REFRESH, json={"refresh_token": pair["refresh_token"]}).status_code == 401
    assert anonymous.post(TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD}).status_code == 401
    with connection_to(settings.db_path) as connection:
        assert connection.execute(
            "SELECT revoked_reason FROM refresh_tokens WHERE user_id = ?", (str(user.id),)
        ).fetchone()[0] == "account_blocked"

    log = moderation_logs(settings)[-1]
    assert (log["action"], log["target_type"], log["target_id"], log["reason"]) == (
        "user.block", "user", str(user.id), "Spam laporan berulang"
    )
    assert json.loads(log["details"]) == {"refresh_tokens_revoked": 1}


def test_reactivated_account_can_log_in_again(anonymous, admin_headers, make_user, settings):
    user = make_user()
    anonymous.patch(status_path(user.id), json={"status": "blocked", "reason": "Pemeriksaan akun"}, headers=admin_headers)
    response = anonymous.patch(status_path(user.id), json={"status": "active", "reason": "Pemeriksaan selesai"}, headers=admin_headers)
    assert response.status_code == 200 and response.json()["is_active"] is True
    assert anonymous.post(TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD}).status_code == 200
    assert [log["action"] for log in moderation_logs(settings)] == ["user.block", "user.activate"]


def test_unchanged_status_is_not_logged(anonymous, admin_headers, make_user, settings):
    user = make_user()
    response = anonymous.patch(status_path(user.id), json={"status": "active", "reason": "Tidak ada perubahan"}, headers=admin_headers)
    assert response.status_code == 200
    assert moderation_logs(settings) == []


def test_admin_cannot_change_own_status_or_unknown_accounts(anonymous, admin_headers):
    admin_id = anonymous.get(ME, headers=admin_headers).json()["id"]
    own = anonymous.patch(status_path(admin_id), json={"status": "blocked", "reason": "Uji blokir diri"}, headers=admin_headers)
    assert own.status_code == 409
    assert anonymous.get(ME, headers=admin_headers).status_code == 200
    missing = anonymous.patch(status_path(uuid4()), json={"status": "blocked", "reason": "Akun tidak ada"}, headers=admin_headers)
    assert missing.status_code == 404


@pytest.mark.parametrize("body", [{"status": "deleted", "reason": "Status tidak dikenal"}, {"status": "blocked", "reason": "x" * 501}, {"status": "blocked", "reason": "Alasan cukup panjang", "role": "ADMIN"}])
def test_status_change_needs_a_valid_status_and_note(anonymous, admin_headers, make_user, settings, body):
    user = make_user()
    response = anonymous.patch(status_path(user.id), json=body, headers=admin_headers)
    assert response.status_code == 422
    assert moderation_logs(settings) == []


def test_blocked_admin_loses_admin_access(anonymous, admin_headers, make_user, authenticate):
    second = make_user("second.admin", Role.ADMIN)
    second_headers = authenticate(anonymous, "second.admin")
    anonymous.patch(status_path(second.id), json={"status": "blocked", "reason": "Akun admin bocor"}, headers=admin_headers)
    assert anonymous.get(KEYS, headers=second_headers).status_code == 401


def test_blocking_without_a_note_is_allowed_and_still_logged(anonymous, admin_headers, make_user, settings):
    user = make_user("tanpa.catatan")
    assert anonymous.patch(status_path(user.id), json={"status": "blocked"}, headers=admin_headers).status_code == 200
    logs = moderation_logs(settings)
    assert len(logs) == 1 and logs[0]["reason"] == ""
