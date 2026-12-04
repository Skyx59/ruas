import json

from src.http import UpstreamError
from src.sessions import connection_to
from tests.conftest import SIGNATURE


def deliver(world, payload, signature=SIGNATURE):
    return world.client.post("/api/webhooks/lumiseal", content=json.dumps(payload).encode(),
                             headers={"Content-Type": "application/json", "X-Test-Signature": signature})


def test_webhook_needs_a_valid_signature(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    response = deliver(world, {"session_id": session_id, "status": "completed", "score": 90}, signature="salah")
    assert response.status_code == 401
    assert world.core.submissions() == []


def test_webhook_is_contract_unavailable_while_lumiseal_is_not_configured(app):
    response = app.post("/api/webhooks/lumiseal", content=b"{}")
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


def test_completed_webhook_forwards_the_result(world):
    owner = world.user()
    session_id = world.start(owner).json()["session_id"]
    response = deliver(world, {"session_id": session_id, "status": "completed", "score": 70,
                               "misconceptions": ["severity"]})
    assert response.status_code == 200
    assert response.json()["certification"]["passed"] is False
    [submission] = world.core.submissions()
    assert submission.body["user_id"] == owner.id and submission.body["misconceptions"] == ["severity"]
    with connection_to(world.settings.db_path) as connection:
        assert connection.execute("SELECT forwarded_at FROM certification_sessions").fetchone()[0] is not None
    # Stored rows hold no score.
    with connection_to(world.settings.db_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(certification_sessions)")}
    assert "score" not in columns


def test_pending_webhook_is_acknowledged_without_forwarding(world):
    session_id = world.start(world.user()).json()["session_id"]
    response = deliver(world, {"session_id": session_id, "status": "pending"})
    assert response.status_code == 200 and response.json()["certification"] is None
    assert world.core.submissions() == []


def test_webhook_for_an_unknown_session_is_not_found(world):
    assert deliver(world, {"session_id": "bukan-milik-ruas", "status": "completed", "score": 90}).status_code == 404


def test_core_down_makes_the_webhook_fail_so_lumiseal_retries(world):
    session_id = world.start(world.user()).json()["session_id"]
    world.core.submit_error = UpstreamError("ConnectionRefusedError")
    response = deliver(world, {"session_id": session_id, "status": "completed", "score": 90})
    assert response.status_code == 503
    world.core.submit_error = None
    assert deliver(world, {"session_id": session_id, "status": "completed", "score": 90}).status_code == 200


def test_completed_result_without_score_is_rejected(world):
    session_id = world.start(world.user()).json()["session_id"]
    assert deliver(world, {"session_id": session_id, "status": "completed"}).status_code == 502
