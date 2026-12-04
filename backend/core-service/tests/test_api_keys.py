import threading
from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from src.config.database import connection_to
from src.main import create_app
from src.modules.identity.api_keys import (
    ApiClientRepository,
    Authorization,
    quota_day,
    require_api_key,
    seconds_until_quota_reset,
)
from src.modules.identity.constants import SCOPE_CERTIFICATIONS_WRITE, SCOPE_RISK_READ
from src.modules.identity.models import ApiClient, Role

RISK = "/api/test-only/risk"
CERT = "/api/test-only/certifications"


@pytest.fixture
def keyed(settings, make_user, authenticate):
    """An app with two probe routes guarded by the API key scope layer."""
    app = create_app(settings)

    @app.get(RISK)
    def risk(client: Annotated[ApiClient, Depends(require_api_key(SCOPE_RISK_READ))]):
        return {"client": client.name, "requests_today": client.requests_today}

    @app.post(CERT)
    def cert(client: Annotated[ApiClient, Depends(require_api_key(SCOPE_CERTIFICATIONS_WRITE))]):
        return {"client": client.name}

    with TestClient(app) as client:
        make_user("key.admin", Role.ADMIN)
        client.admin = authenticate(client, "key.admin")
        yield client


def new_key(client, kind="mitra", **extra):
    response = client.post(
        "/api/admin/api-keys",
        json={"name": f"Klien {kind}", "kind": kind, "reason": "Uji kunci API", **extra},
        headers=client.admin,
    )
    assert response.status_code == 201
    return response.json()


def test_missing_or_unknown_key_is_unauthorized(keyed):
    for headers in [{}, {"X-API-Key": ""}, {"X-API-Key": "ruas_not_a_real_key"}]:
        response = keyed.get(RISK, headers=headers)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "ApiKey"
        assert response.json()["error"]["code"] == "unauthorized"


def test_bearer_token_does_not_substitute_for_an_api_key(keyed):
    assert keyed.get(RISK, headers=keyed.admin).status_code == 401


def test_key_with_the_right_scope_is_served_and_counted(keyed):
    created = new_key(keyed)
    for expected in [1, 2, 3]:
        response = keyed.get(RISK, headers={"X-API-Key": created["api_key"]})
        assert response.status_code == 200
        assert response.json() == {"client": "Klien mitra", "requests_today": expected}
    listed = keyed.get("/api/admin/api-keys", headers=keyed.admin).json()[0]
    assert listed["requests_today"] == 3 and listed["total_requests"] == 3
    assert listed["last_used_at"] is not None


def test_wrong_scope_is_forbidden_and_not_counted(keyed):
    partner = new_key(keyed, "mitra")
    integration = new_key(keyed, "integrasi")
    assert keyed.post(CERT, headers={"X-API-Key": partner["api_key"]}).status_code == 403
    assert keyed.get(RISK, headers={"X-API-Key": integration["api_key"]}).status_code == 403
    assert keyed.post(CERT, headers={"X-API-Key": integration["api_key"]}).status_code == 200
    usage = {item["kind"]: item["total_requests"] for item in keyed.get("/api/admin/api-keys", headers=keyed.admin).json()}
    assert usage == {"mitra": 0, "integrasi": 1}


def test_daily_quota_is_enforced_with_retry_after(keyed):
    created = new_key(keyed, daily_quota=2)
    headers = {"X-API-Key": created["api_key"]}
    assert [keyed.get(RISK, headers=headers).status_code for _ in range(2)] == [200, 200]
    blocked = keyed.get(RISK, headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_requests"
    assert 0 < int(blocked.headers["retry-after"]) <= 24 * 3600
    listed = keyed.get("/api/admin/api-keys", headers=keyed.admin).json()[0]
    assert listed["requests_today"] == 2 and listed["total_requests"] == 2


def test_quota_resets_on_a_new_day(keyed, settings):
    created = new_key(keyed, daily_quota=1)
    headers = {"X-API-Key": created["api_key"]}
    assert keyed.get(RISK, headers=headers).status_code == 200
    assert keyed.get(RISK, headers=headers).status_code == 429
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE api_clients SET usage_day = '2000-01-01'")
    assert keyed.get("/api/admin/api-keys", headers=keyed.admin).json()[0]["requests_today"] == 0
    response = keyed.get(RISK, headers=headers)
    assert response.status_code == 200 and response.json()["requests_today"] == 1


def test_revoked_key_stops_working_immediately(keyed):
    created = new_key(keyed)
    headers = {"X-API-Key": created["api_key"]}
    assert keyed.get(RISK, headers=headers).status_code == 200
    keyed.request("DELETE", f"/api/admin/api-keys/{created['id']}", json={"reason": "Key bocor ke publik"}, headers=keyed.admin)
    assert keyed.get(RISK, headers=headers).status_code == 401


def test_concurrent_requests_never_exceed_the_quota(keyed, settings):
    created = new_key(keyed, daily_quota=5)
    repository = ApiClientRepository(settings.db_path)
    outcomes, barrier = [], threading.Barrier(12)

    def call():
        barrier.wait()
        outcomes.append(repository.authorize(created["api_key"], SCOPE_RISK_READ).outcome)

    threads = [threading.Thread(target=call) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert outcomes.count(Authorization.OK) == 5
    assert outcomes.count(Authorization.QUOTA_EXCEEDED) == 7
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT requests_today, total_requests FROM api_clients").fetchone()[:] == (5, 5)


def test_quota_day_follows_wib_midnight():
    wib = timezone(timedelta(hours=7))
    just_before = datetime(2026, 12, 1, 23, 59, 30, tzinfo=wib)
    assert quota_day(just_before) == "2026-12-01"
    assert quota_day(just_before + timedelta(seconds=31)) == "2026-12-02"
    # 16:59:30 UTC is 23:59:30 WIB.
    assert quota_day(datetime(2026, 12, 1, 16, 59, 30, tzinfo=UTC)) == "2026-12-01"
    assert seconds_until_quota_reset(just_before) == 30
    assert seconds_until_quota_reset(datetime(2026, 12, 2, 0, 0, 0, tzinfo=wib)) == 24 * 3600


def test_openapi_documents_the_api_key_scheme(keyed):
    spec = keyed.get("/api/openapi.json").json()
    assert spec["components"]["securitySchemes"]["RuasApiKey"] == {"type": "apiKey", "in": "header", "name": "X-API-Key"}
    assert spec["paths"][RISK]["get"]["security"] == [{"RuasApiKey": []}]
