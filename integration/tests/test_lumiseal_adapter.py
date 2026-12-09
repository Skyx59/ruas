import pytest

from src.errors import ContractUnavailable, ServiceError
from src.http import UpstreamError
from src.lumiseal import LumiSealAdapter

SESSION = {"id": "ruas-1", "topic": "Panduan Pelaporan RUAS versi v1", "objectives": "Tujuan", "difficulty": "Beginner"}
MESSAGES = [{"id": "m1", "sender": "user", "text": "Penjelasan", "createdAt": "2026-12-09T10:00:00.000Z"}]


def adapter(response=None, error=None):
    calls = []

    def send(method, url, params=None, body=None, headers=None):
        calls.append((method, url, body))
        if error:
            raise error
        return response

    return LumiSealAdapter("https://lumiseal.test/api/", send), calls


def test_unconfigured_adapter_answers_contract_unavailable():
    unconfigured = LumiSealAdapter(None, send=None)
    assert unconfigured.configured is False
    with pytest.raises(ContractUnavailable):
        unconfigured.reply(SESSION, [])


def test_reply_posts_session_and_transcript():
    lumiseal, calls = adapter({"text": "  Boleh beri contoh?  ", "replyType": "ask-example"})
    reply = lumiseal.reply(SESSION, MESSAGES)
    assert (reply.text, reply.reply_type) == ("Boleh beri contoh?", "ask-example")
    assert calls == [("POST", "https://lumiseal.test/api/student/reply", {"session": SESSION, "messages": MESSAGES})]


def test_unknown_reply_type_is_dropped_and_empty_text_rejected():
    assert adapter({"text": "Apa?", "replyType": "baru"})[0].reply(SESSION, []).reply_type is None
    with pytest.raises(ServiceError) as error:
        adapter({"text": "  "})[0].reply(SESSION, [])
    assert error.value.status == 502


def test_evaluate_maps_the_assessment():
    body = {"overall": 85, "conceptualAccuracy": 77, "completeness": 90, "clarity": 72, "useOfExamples": 100,
            "misconceptions": [], "conceptsToImprove": ["Kasus lanjutan"], "recommendations": ["Pertahankan"]}
    lumiseal, calls = adapter(body)
    assessment = lumiseal.evaluate(SESSION, MESSAGES)
    assert assessment.overall == 85 and assessment.use_of_examples == 100
    assert assessment.concepts_to_improve == ("Kasus lanjutan",) and assessment.misconceptions == ()
    assert calls[0][1] == "https://lumiseal.test/api/assessment/evaluate"


@pytest.mark.parametrize("overall", [None, "85", 101, -1, True])
def test_assessment_without_valid_overall_is_502(overall):
    with pytest.raises(ServiceError) as error:
        adapter({"overall": overall})[0].evaluate(SESSION, MESSAGES)
    assert error.value.status == 502


@pytest.mark.parametrize(("error", "status"), [
    (UpstreamError("TimeoutError"), 503),
    (UpstreamError("HTTP 500", 500), 503),
    (UpstreamError("HTTP 400", 400, {"error": "Invalid request."}), 502),
])
def test_upstream_failures(error, status):
    with pytest.raises(ServiceError) as raised:
        adapter(error=error)[0].reply(SESSION, [])
    assert raised.value.status == status
