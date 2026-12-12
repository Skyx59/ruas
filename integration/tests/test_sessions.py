from datetime import UTC, datetime, timedelta

from src.constants import KEY_CONCEPTS, LUMISEAL_SESSION_MINUTES, MAX_USER_MESSAGES, MESSAGE_MAX_LENGTH, MIN_USER_MESSAGES_TO_FINISH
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


def expire(world, session_id):
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    with connection_to(world.settings.db_path) as connection:
        connection.execute("UPDATE certification_sessions SET expires_at = ? WHERE session_id = ?", (past, session_id))


# --- memulai sesi ---------------------------------------------------------------------------


def test_start_needs_a_valid_active_ruas_account(world):
    assert world.client.post("/api/certifications/sessions").status_code == 401
    account = world.user()
    world.core.inactive.add(account.id)
    assert world.start(account).status_code == 401
    assert world.lumiseal.calls == []


def test_start_opens_a_lumiseal_partner_session_without_the_reporters_identity(world):
    account, session = started(world)
    assert session["session_id"].startswith("psess_") and session["status"] == "active"
    assert session["guide_version"] == "v1" and session["topic"] == "Panduan Pelaporan RUAS versi v1"
    assert [(m["sender"], m["text"]) for m in session["messages"]] == [("student", "Halo! Aku Lumi. Boleh mulai jelasin?")]
    assert session["explanations"] == 0 and session["max_explanations"] == MAX_USER_MESSAGES
    call = world.lumiseal.calls[0]
    assert call.url == "https://lumiseal.test/api/v1/sessions" and call.headers["X-API-Key"] == "ls_test_key"
    assert call.body["guideVersion"] == "v1" and call.body["guidePdfUrl"] == "https://files.test/panduan-v1.pdf"
    assert call.body["keyConcepts"] == list(KEY_CONCEPTS) and call.body["expiresInMinutes"] == LUMISEAL_SESSION_MINUTES
    assert call.body["participantRef"].startswith("ruas-") and account.id not in str(call.body)


def test_opening_greeting_is_kept_before_lumiseals_transcript(world):
    account, session = started(world)
    body = explained(world, account, session["session_id"], 1)
    assert [m["sender"] for m in body["messages"]] == ["student", "user", "student"]
    assert body["messages"][0]["text"] == "Halo! Aku Lumi. Boleh mulai jelasin?"


def test_session_starts_without_greeting_when_the_opening_fails(world):
    world.lumiseal.opening_down = True
    account, session = started(world)
    assert session["messages"] == []


def test_active_session_is_reused_until_it_expires(world):
    account, session = started(world)
    again = world.start(account)
    assert again.status_code == 200 and again.json()["session_id"] == session["session_id"]
    assert len([call for call in world.lumiseal.calls if call.url.endswith("/v1/sessions")]) == 1
    expire(world, session["session_id"])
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


def test_missing_lumiseal_url_or_key_is_503_contract_unavailable(world):
    world.service.lumiseal.api_key = None
    response = world.start(world.user())
    assert response.status_code == 503 and response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
    world.service.lumiseal.api_key, world.service.lumiseal.base_url = "ls_test_key", None
    assert world.start(world.user()).json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


def test_lumiseal_down_at_start_is_503_and_nothing_stored(world):
    world.lumiseal.down = True
    assert world.start(world.user()).status_code == 503
    with connection_to(world.settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM certification_sessions").fetchone()[0] == 0


def test_rejected_key_is_502_and_used_up_quota_is_503(world):
    world.lumiseal.status = 401
    assert world.start(world.user()).status_code == 502
    world.lumiseal.status = 429
    response = world.start(world.user())
    assert response.status_code == 503 and "quota" in response.json()["error"]["message"]


# --- menjelaskan ----------------------------------------------------------------------------


def test_explanations_are_relayed_and_the_transcript_comes_from_lumiseal(world):
    account, session = started(world)
    body = explained(world, account, session["session_id"], 2)
    assert [m["sender"] for m in body["messages"]] == ["student", "user", "student", "user", "student"]
    assert body["messages"][-1]["text"] == "Pertanyaan Lumi ke-2?" and body["messages"][-1]["reply_type"] == "probe-deeper"
    assert body["explanations"] == 2
    reply = world.lumiseal.calls[-1]
    assert reply.url.endswith(f"/v1/sessions/{session['session_id']}/reply")
    assert reply.body == {"text": "Penjelasan ke-2 tentang jenis dan keparahan."}


def test_reading_a_session_uses_the_stored_copy(world):
    account, session = started(world)
    explained(world, account, session["session_id"], 1)
    calls = len(world.lumiseal.calls)
    body = world.client.get(f"/api/certifications/sessions/{session['session_id']}", headers=account.headers).json()
    assert len(body["messages"]) == 3 and len(world.lumiseal.calls) == calls


def test_only_the_owner_can_read_or_continue_a_session(world):
    owner, session = started(world)
    other = world.user()
    path = f"/api/certifications/sessions/{session['session_id']}"
    assert world.client.get(path, headers=other.headers).status_code == 404
    assert world.explain(other, session["session_id"]).status_code == 404
    assert world.finish(other, session["session_id"]).status_code == 404
    assert world.client.get(path, headers=owner.headers).json()["session_id"] == session["session_id"]


def test_explanation_text_is_validated(world):
    account, session = started(world)
    for text in ("   ", "x" * (MESSAGE_MAX_LENGTH + 1)):
        assert world.explain(account, session["session_id"], text).status_code == 422


def test_explanation_limit(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MAX_USER_MESSAGES)
    assert world.explain(account, session["session_id"]).status_code == 409


def test_expired_session_refuses_explanations_without_calling_lumiseal(world):
    account, session = started(world)
    expire(world, session["session_id"])
    calls = len(world.lumiseal.calls)
    response = world.explain(account, session["session_id"])
    assert response.status_code == 409 and "expired" in response.json()["error"]["message"]
    assert len(world.lumiseal.calls) == calls


def test_session_ended_at_lumiseal_is_409(world):
    account, session = started(world)
    world.lumiseal.sessions[session["session_id"]]["status"] = "cancelled"
    assert world.explain(account, session["session_id"]).status_code == 409


def test_lumiseal_down_keeps_the_transcript_unchanged(world):
    account, session = started(world)
    world.lumiseal.down = True
    assert world.explain(account, session["session_id"]).status_code == 503
    world.lumiseal.down = False
    path = f"/api/certifications/sessions/{session['session_id']}"
    assert [m["sender"] for m in world.client.get(path, headers=account.headers).json()["messages"]] == ["student"]


# --- menyelesaikan --------------------------------------------------------------------------


def test_finish_needs_enough_explanations(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH - 1)
    assert world.finish(account, session["session_id"]).status_code == 409


def test_finish_records_lumiseals_score_in_the_core(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    response = world.finish(account, session["session_id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert world.lumiseal.calls[-1].url.endswith(f"/v1/sessions/{session['session_id']}/complete")
    submission = world.core.submissions()[0]
    assert submission.headers["X-API-Key"] == "ruas_integration_test_key"
    assert submission.body == {"session_id": session["session_id"], "user_id": account.id, "guide_version": "v1",
                               "score": 82, "misconceptions": []}
    assert body["certification"]["passed"] is True and body["certification"]["score"] == 82
    assert body["feedback"]["misconceptions"] == ["Ringan dan sedang masih tertukar."]
    assert body["feedback"]["misconception_codes"] == ["severity"]
    assert body["session"]["status"] == "completed"
    assert world.finish(account, session["session_id"]).status_code == 409
    assert world.explain(account, session["session_id"]).status_code == 409


def test_low_score_is_recorded_as_not_passed(world):
    world.lumiseal.overall = 61
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    body = world.finish(account, session["session_id"]).json()
    assert body["certification"]["passed"] is False and body["feedback"]["overall"] == 61


def test_core_down_at_finish_keeps_the_session_active_and_a_retry_records_the_same_score(world):
    account, session = started(world)
    explained(world, account, session["session_id"], MIN_USER_MESSAGES_TO_FINISH)
    world.core.submit_error = UpstreamError("ConnectionRefusedError")
    assert world.finish(account, session["session_id"]).status_code == 503
    world.core.submit_error = None
    world.lumiseal.overall = 40       # LumiSeal keeps the first result of a completed session
    expire(world, session["session_id"])
    response = world.finish(account, session["session_id"])
    assert response.status_code == 200 and response.json()["certification"]["score"] == 82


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
