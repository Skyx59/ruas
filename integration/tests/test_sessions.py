from datetime import UTC, datetime, timedelta

from src.constants import SESSION_REUSE_WINDOW
from src.http import UpstreamError
from src.sessions import connection_to
from tests.conftest import INTEGRATION_KEY


def test_starting_needs_a_ruas_token(world):
    assert world.client.post("/api/certifications/sessions").status_code == 401
    response = world.client.post("/api/certifications/sessions", headers={"Authorization": "Bearer palsu"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "unauthorized"
    assert world.lumiseal.created == []


def test_blocked_accounts_cannot_start(world):
    account = world.user()
    world.core.inactive.add(account.id)
    assert world.start(account).status_code == 401


def test_lumiseal_not_configured_is_contract_unavailable(app):
    app.app.state.certifications.core.send = lambda *a, **k: {"id": "u-1", "is_active": True}
    response = app.post("/api/certifications/sessions", headers={"Authorization": "Bearer t"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
    assert "LUMISEAL_BASE_URL" in response.json()["error"]["message"]


def test_guide_not_configured_on_core_is_contract_unavailable(world):
    world.core.guide_error = UpstreamError("HTTP 503", 503, {"error": {
        "code": "CONTRACT_UNAVAILABLE", "message": "The certification guide is not configured yet."}})
    response = world.start(world.user())
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
    assert response.json()["error"]["message"] == "The certification guide is not configured yet."


def test_core_unreachable_is_service_unavailable(world):
    world.core.down = True
    response = world.start(world.user())
    assert response.status_code == 503 and response.json()["error"]["code"] == "service_unavailable"


def test_session_is_created_on_the_current_guide(world):
    account = world.user()
    response = world.start(account)
    assert response.status_code == 201
    body = response.json()
    assert body["session_id"] == "ls-1" and body["session_url"] == "https://lumiseal.test/s/ls-1"
    assert body["guide_version"] == "v1"
    created = world.lumiseal.created[0]
    assert created.reference == account.id  # only the RUAS account ID, no email or name
    assert created.guide_pdf_url == "https://files.test/panduan-v1.pdf" and created.guide_version == "v1"
    assert created.callback_url == "https://int.test/api/webhooks/lumiseal"
    assert all("X-API-Key" not in call.headers for call in world.core.calls)  # user calls use the user's token


def test_unfinished_session_is_reused(world):
    account = world.user()
    first = world.start(account).json()
    again = world.start(account)
    assert again.status_code == 200 and again.json()["session_id"] == first["session_id"]
    assert len(world.lumiseal.created) == 1
    assert world.start(world.user()).json()["session_id"] != first["session_id"]


def test_old_or_finished_sessions_are_not_reused(world):
    account = world.user()
    first = world.start(account).json()["session_id"]
    old = (datetime.now(UTC) - SESSION_REUSE_WINDOW - timedelta(seconds=1)).isoformat(timespec="microseconds")
    with connection_to(world.settings.db_path) as connection:
        connection.execute("UPDATE certification_sessions SET created_at = ?", (old,))
    second = world.start(account)
    assert second.status_code == 201 and second.json()["session_id"] != first


def test_already_certified_accounts_are_refused(world):
    account = world.user(status="certified", guide_version="v1")
    response = world.start(account)
    assert response.status_code == 409
    assert world.lumiseal.created == []
    world.core.guide = {"version": "v2", "pdf_url": "https://files.test/panduan-v2.pdf"}
    assert world.start(account).status_code == 201  # a new guide version needs a new certification


def test_failed_attempt_waits_for_the_retry_time(world):
    later = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    response = world.start(world.user(status="failed", guide_version="v1", retry_available_at=later))
    assert response.status_code == 409 and "retried after" in response.json()["error"]["message"]
    earlier = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    assert world.start(world.user(status="failed", guide_version="v1", retry_available_at=earlier)).status_code == 201


def test_status_is_only_for_the_session_owner(world):
    owner, other = world.user(), world.user()
    session_id = world.start(owner).json()["session_id"]
    assert world.client.get(f"/api/certifications/sessions/{session_id}", headers=other.headers).status_code == 404
    assert world.client.get("/api/certifications/sessions/tidak-ada", headers=owner.headers).status_code == 404
    assert world.client.get(f"/api/certifications/sessions/{session_id}").status_code == 401


def test_pending_status_forwards_nothing(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    body = world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers).json()
    assert body["status"] == "pending" and body["certification"] is None
    assert world.core.submissions() == []


def test_completed_status_forwards_the_result_to_core(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    world.complete(session_id, score=82.5, misconceptions=["detail_lokasi"])
    body = world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers).json()
    assert body["status"] == "completed"
    assert body["certification"]["passed"] is True and body["certification"]["tier"] == "tersertifikasi"
    [submission] = world.core.submissions()
    assert submission.headers == {"X-API-Key": INTEGRATION_KEY}
    assert submission.body == {"session_id": session_id, "user_id": owner.id, "guide_version": "v1",
                               "score": 82.5, "misconceptions": ["detail_lokasi"]}
    # Asking again forwards again; the core answers idempotently per session ID.
    assert world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers).status_code == 200


def test_result_rejected_by_core_is_a_conflict(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    world.complete(session_id)
    world.core.submit_error = UpstreamError("HTTP 409", 409, {"error": {
        "code": "conflict", "message": "The session used a guide version that is not the current one."}})
    response = world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers)
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "The session used a guide version that is not the current one."


def test_missing_integration_key_is_contract_unavailable(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    world.complete(session_id)
    world.service.core.api_key = None
    response = world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers)
    assert response.status_code == 503 and "RUAS_INTEGRATION_API_KEY" in response.json()["error"]["message"]


def test_rejected_integration_key_is_a_bad_gateway(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    world.complete(session_id)
    world.core.submit_error = UpstreamError("HTTP 403", 403, None)
    assert world.client.get(f"/api/certifications/sessions/{session_id}", headers=owner.headers).status_code == 502
