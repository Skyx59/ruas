from datetime import UTC, datetime, timedelta

from src.constants import MAX_USER_MESSAGES, MESSAGE_MAX_LENGTH, MIN_USER_MESSAGES_TO_FINISH, SESSION_REUSE_WINDOW
from src.http import UpstreamError
from src.sessions import connection_to


def started(world, account=None):
    account = account or world.user()
    response = world.start(account)
    assert response.status_code == 201, response.text
    return account, response.json()


def explained(world, account, session_id, times):
    for index in range(times):
        response = world.explain(account, session_id, f"Penjelasan ke-{index + 1} tentang jenis dan keparahan.")
        assert response.status_code == 200, response.text
    return response.json()


# --- memulai sesi ---------------------------------------------------------------------------


def test_start_needs_a_valid_active_ruas_account(world):
    assert world.client.post("/api/certifications/sessions").status_code == 401
    account = world.user()
    world.core.inactive.add(account.id)
    assert world.start(account).status_code == 401


def test_start_opens_with_lumis_question_on_the_current_guide(world):
    account, session = started(world)
    assert session["status"] == "active" and session["guide_version"] == "v1"
    assert session["topic"] == "Panduan Pelaporan RUAS versi v1"
    assert [m["sender"] for m in session["messages"]] == ["student"]
    assert session["explanations"] == 0 and session["max_explanations"] == MAX_USER_MESSAGES
    call = world.lumiseal.calls[0]
    assert call.url == "https://lumiseal.test/api/student/reply" and call.body["messages"] == []
    assert call.body["session"]["id"] == session["session_id"] and call.body["session"]["difficulty"] == "Beginner"


def test_recent_active_session_is_reused_and_old_one_is_not(world):
    account, session = started(world)
    again = world.start(account)
    assert again.status_code == 200 and again.json()["session_id"] == session["session_id"]
    with connection_to(world.settings.db_path) as connection:
        old = (datetime.now(UTC) - SESSION_REUSE_WINDOW - timedelta(minutes=1)).isoformat()
        connection.execute("UPDATE teaching_sessions SET updated_at = ?", (old,))
    fresh = world.start(account)
    assert fresh.status_code == 201 and fresh.json()["session_id"] != session["session_id"]


def test_certified_or_waiting_accounts_get_409(world):
    certified = world.user(status="certified", guide_version="v1")
    assert world.start(certified).status_code == 409
    retry_at = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    waiting = world.user(status="failed", guide_version="v1", retry_available_at=retry_at)
    assert world.start(waiting).status_code == 409
    old_pass = world.user(status="certified", guide_version="v0")
    assert world.start(old_pass).status_code == 201


def test_unconfigured_lumiseal_is_503_contract_unavailable(world):
    world.service.lumiseal.base_url = None
    response = world.start(world.user())
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


def test_lumiseal_down_at_start_is_503_and_nothing_stored(world):
    world.lumiseal.down = True
    assert world.start(world.user()).status_code == 503
    with connection_to(world.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM teaching_sessions").fetchone()[0] == 0


# --- menjelaskan ----------------------------------------------------------------------------


def test_explanation_gets_a_follow_up_and_lumiseal_sees_the_whole_transcript(world):
    account, session = started(world)
    body = explained(world, account, session["session_id"], 2)
    assert [m["sender"] for m in body["messages"]] == ["student", "user", "student", "user", "student"]
    assert body["explanations"] == 2
    last_call = world.lumiseal.calls[-1].body["messages"]
    assert [m["sender"] for m in last_call] == ["student", "user", "student", "user"]


def test_only_the_owner_can_read_or_continue_a_session(world):
    owner, session = started(world)
    other = world.user()
    path = f"/api/certifications/sessions/{session['session_id']}"
    assert world.client.get(path, headers=other.headers).status_code == 404
    assert world.explain(other, session["session_id"]).status_code == 404
    assert world.client.get(path, headers=owner.headers).json()["session_id"] == session["session_id"]


def test_explanation_text_is_validated(world):
    account, session = started(world)
    for text in ("   ", "x" * (MESSAGE_MAX_LENGTH + 1)):
        assert world.explain(account, session["session_id"], text).status_code == 422


def test_explanation_limit(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MAX_USER_MESSAGES)
    assert world.explain(account, session["session_id"]).status_code == 409


def test_lumiseal_down_keeps_the_transcript_unchanged(world):
    account, session = started(world)
    world.lumiseal.down = True
    assert world.explain(account, session["session_id"]).status_code == 503
    world.lumiseal.down = False
    path = f"/api/certifications/sessions/{session['session_id']}"
    assert len(world.client.get(path, headers=account.headers).json()["messages"]) == 1


# --- menyelesaikan --------------------------------------------------------------------------


def test_finish_needs_enough_explanations(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH - 1)
    assert world.finish(account, session["session_id"]).status_code == 409


def test_finish_records_lumiseals_overall_score_in_the_core(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    response = world.finish(account, session["session_id"])
    assert response.status_code == 200, response.text
    body = response.json()
    submission = world.core.submissions()[0]
    assert submission.headers["X-API-Key"] == "ruas_integration_test_key"
    assert submission.body == {"session_id": session["session_id"], "user_id": account.id, "guide_version": "v1",
                               "score": 82, "misconceptions": []}
    assert body["certification"]["passed"] is True and body["certification"]["score"] == 82
    assert body["feedback"]["misconceptions"] == ["Ringan dan sedang masih tertukar."]
    assert body["session"]["status"] == "completed"
    evaluated = world.lumiseal.calls[-1]
    assert evaluated.url.endswith("/assessment/evaluate") and len(evaluated.body["messages"]) == 5
    assert world.finish(account, session["session_id"]).status_code == 409
    assert world.explain(account, session["session_id"]).status_code == 409


def test_low_score_is_recorded_as_not_passed(world):
    world.lumiseal.overall = 61
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    body = world.finish(account, session["session_id"]).json()
    assert body["certification"]["passed"] is False and body["feedback"]["overall"] == 61


def test_core_down_at_finish_keeps_the_session_active_for_a_retry(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    world.core.submit_error = UpstreamError("ConnectionRefusedError")
    assert world.finish(account, session["session_id"]).status_code == 503
    world.core.submit_error = None
    assert world.finish(account, session["session_id"]).status_code == 200


def test_core_rejection_is_409_with_its_message(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    world.core.submit_error = UpstreamError("HTTP 409", 409, {"error": {"code": "conflict", "message": "Guide version changed."}})
    response = world.finish(account, session["session_id"])
    assert response.status_code == 409 and response.json()["error"]["message"] == "Guide version changed."


def test_missing_integration_key_is_503_contract_unavailable(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    world.service.core.api_key = None
    response = world.finish(account, session["session_id"])
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
