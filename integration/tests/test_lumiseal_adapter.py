import pytest

from src.errors import ContractUnavailable, ServiceError
from src.http import UpstreamError
from src.lumiseal import LumiSealAdapter

EXPIRES = "2026-12-09T16:33:17.487Z"


def partner_session(**changes):
    """Shaped like the session LumiSeal returned on 9 December 2026."""
    session = {
        "id": "psess_1", "partnerKeyId": "key_1", "participantRef": "ruas-abc", "topic": "Panduan", "objectives": "Tujuan",
        "difficulty": "Beginner", "guideVersion": "v1", "keyConcepts": ["incident_type", "severity"], "hasCallback": False,
        "status": "pending", "sessionUrl": "https://navyseal.stei.site/partner-session/psess_1", "isExpired": False,
        "expiresAt": EXPIRES, "createdAt": "2026-12-09T16:03:17.487Z", "updatedAt": "2026-12-09T16:03:17.487Z",
        "messages": [], "assessment": None, "score": None, "misconceptionCodes": [],
    }
    session.update(changes)
    return session


def adapter(response=None, error=None, key="ls_key"):
    calls = []

    def send(method, url, params=None, body=None, headers=None, timeout=None):
        calls.append((method, url, body, headers))
        if error:
            raise error
        return response

    return LumiSealAdapter("https://lumiseal.test/api/", key, send), calls


def create(lumiseal):
    return lumiseal.create_session(participant_ref="ruas-abc", topic="Panduan", objectives="Tujuan", difficulty="Beginner",
                                   guide_version="v1", guide_pdf_url=None, key_concepts=("incident_type", "severity"),
                                   expires_in_minutes=60)


def test_unconfigured_adapter_answers_contract_unavailable():
    for base_url, key in ((None, "ls_key"), ("https://lumiseal.test/api", None)):
        unconfigured = LumiSealAdapter(base_url, key, send=None)
        assert unconfigured.configured is False
        with pytest.raises(ContractUnavailable):
            unconfigured.reply("psess_1", "Penjelasan")


def test_create_session_sends_the_key_and_partner_fields():
    lumiseal, calls = adapter({"session": partner_session()})
    session = create(lumiseal)
    assert session.id == "psess_1" and session.messages == [] and session.expires_at.isoformat() == "2026-12-09T16:33:17.487000+00:00"
    method, url, body, headers = calls[0]
    assert (method, url, headers) == ("POST", "https://lumiseal.test/api/v1/sessions", {"X-API-Key": "ls_key"})
    assert body == {"participantRef": "ruas-abc", "topic": "Panduan", "objectives": "Tujuan", "difficulty": "Beginner",
                    "guideVersion": "v1", "keyConcepts": ["incident_type", "severity"], "expiresInMinutes": 60}


def test_reply_maps_the_transcript():
    messages = [
        {"id": "msg_1", "sender": "user", "text": "Penjelasan", "createdAt": "2026-12-09T16:03:17.702Z"},
        {"id": "msg_2", "sender": "student", "text": "Kenapa?", "replyType": "probe-deeper", "createdAt": "2026-12-09T16:03:17.707Z"},
    ]
    lumiseal, calls = adapter({"reply": {"text": "Kenapa?", "replyType": "probe-deeper"}, "session": partner_session(messages=messages)})
    session = lumiseal.reply("psess_1", "Penjelasan")
    assert calls[0][1] == "https://lumiseal.test/api/v1/sessions/psess_1/reply" and calls[0][2] == {"text": "Penjelasan"}
    assert [(m["sender"], m.get("replyType")) for m in session.messages] == [("user", None), ("student", "probe-deeper")]


def test_complete_maps_score_feedback_and_codes():
    assessment = {"overall": 74, "conceptualAccuracy": 70, "completeness": 70, "clarity": 72, "useOfExamples": 83,
                  "misconceptions": [], "conceptsToImprove": ["Kasus lanjutan"], "recommendations": ["Tambah contoh"]}
    lumiseal, calls = adapter({"session": partner_session(status="completed", score=74, assessment=assessment,
                                                          misconceptionCodes=["incident_type"]),
                               "webhookDelivery": {"attempted": False, "ok": True}})
    session = lumiseal.complete("psess_1")
    assert calls[0][1] == "https://lumiseal.test/api/v1/sessions/psess_1/complete" and calls[0][2] is None
    assert session.assessment.overall == 74 and session.assessment.use_of_examples == 83
    assert session.assessment.concepts_to_improve == ("Kasus lanjutan",) and session.misconception_codes == ("incident_type",)


@pytest.mark.parametrize("assessment", [None, {"overall": None}, {"overall": "85"}, {"overall": 101}, {"overall": True}])
def test_completion_without_a_valid_score_is_502(assessment):
    lumiseal, _ = adapter({"session": partner_session(status="completed", assessment=assessment)})
    with pytest.raises(ServiceError) as error:
        lumiseal.complete("psess_1")
    assert error.value.status == 502


@pytest.mark.parametrize("response", [
    None, {}, {"session": partner_session(id="")}, {"session": partner_session(expiresAt="kapan")},
    {"session": partner_session(messages=[{"id": "m", "sender": "admin", "text": "x", "createdAt": EXPIRES}])},
])
def test_unexpected_responses_are_502(response):
    with pytest.raises(ServiceError) as error:
        create(adapter(response)[0])
    assert error.value.status == 502


@pytest.mark.parametrize(("error", "status"), [
    (UpstreamError("TimeoutError"), 503),
    (UpstreamError("HTTP 500", 500), 503),
    (UpstreamError("HTTP 429", 429, {"error": "Kuota habis."}), 503),
    (UpstreamError("HTTP 401", 401, {"error": "Invalid API key."}), 502),
    (UpstreamError("HTTP 404", 404, {"error": "Partner session not found."}), 409),
    (UpstreamError("HTTP 409", 409, {"error": "Partner session is no longer pending."}), 409),
    (UpstreamError("HTTP 400", 400, {"error": "Invalid request."}), 502),
])
def test_upstream_failures(error, status):
    with pytest.raises(ServiceError) as raised:
        adapter(error=error)[0].reply("psess_1", "Penjelasan")
    assert raised.value.status == status
