import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.http import UpstreamError
from src.lumiseal import LumiSealAdapter
from src.main import create_app
from src.settings import Settings

CORE = "https://core.test/api"
INTEGRATION_KEY = "ruas_integration_test_key"
LUMISEAL = "https://lumiseal.test/api"
LUMISEAL_KEY = "ls_test_key"


class FakeCore:
    """Stands in for the RUAS core HTTP API (send_json signature)."""

    def __init__(self):
        self.calls = []
        self.users = {}            # token -> user id
        self.inactive = set()
        self.certification = {}    # user id -> certification object
        self.guide = {"version": "v1", "pdf_url": "https://files.test/panduan-v1.pdf"}
        self.guide_error = None
        self.submit_error = None
        self.down = False

    def token_for(self, user_id=None):
        user_id = user_id or str(uuid.uuid4())
        token = f"token-{user_id}"
        self.users[token] = user_id
        return token, user_id

    def __call__(self, method, url, params=None, body=None, headers=None):
        self.calls.append(SimpleNamespace(method=method, url=url, body=body, headers=headers or {}))
        if self.down:
            raise UpstreamError("ConnectionRefusedError")
        path = url.removeprefix(CORE)
        if path in ("/auth/me", "/credibility/me"):
            token = (headers or {}).get("Authorization", "").removeprefix("Bearer ")
            user_id = self.users.get(token)
            if user_id is None:
                raise UpstreamError("HTTP 401", 401, {"error": {"code": "unauthorized", "message": "A valid access token is required."}})
            if path == "/auth/me":
                return {"id": user_id, "username": "pelapor", "role": "USER", "is_active": user_id not in self.inactive}
            return {"tier": "baru", "certification": self.certification.get(user_id, {"status": "not_certified"})}
        if path == "/credibility/guide":
            if self.guide_error:
                raise self.guide_error
            return self.guide
        if path == "/credibility/certifications":
            if self.submit_error:
                raise self.submit_error
            passed = body["score"] >= 75 and not {"incident_type", "severity"} & set(body["misconceptions"])
            return {"session_id": body["session_id"], "user_id": body["user_id"], "guide_version": body["guide_version"],
                    "score": body["score"], "passed": passed, "completed_at": datetime.now(UTC).isoformat(),
                    "tier": "tersertifikasi" if passed else "baru"}
        raise AssertionError(f"unexpected core call {method} {url}")

    def submissions(self):
        return [call for call in self.calls if call.url.endswith("/credibility/certifications")]


class FakeLumiSeal:
    """Stands in for LumiSeal's partner API /v1 (send_json signature), shaped like OpenAPI 0.4.0
    and the responses observed on 9 December 2026."""

    def __init__(self):
        self.calls = []
        self.sessions = {}
        self.overall = 82
        self.codes = ["severity"]
        self.down = False
        self.status = None         # HTTP status to answer every call with, e.g. 401 or 429
        self.opening_down = False  # only the opening greeting fails

    def __call__(self, method, url, params=None, body=None, headers=None, timeout=None):
        self.calls.append(SimpleNamespace(method=method, url=url, body=body, headers=headers or {}))
        if self.down:
            raise UpstreamError("TimeoutError")
        if self.status:
            raise UpstreamError(f"HTTP {self.status}", self.status, {"error": "Ditolak."})
        assert (headers or {}).get("X-API-Key") == LUMISEAL_KEY
        path = url.removeprefix(LUMISEAL)
        now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        if path == "/v1/student/reply":
            if self.opening_down:
                raise UpstreamError("HTTP 503", 503, {"error": "Sedang sibuk."})
            assert body["messages"] == []
            return {"text": "Halo! Aku Lumi. Boleh mulai jelasin?", "replyType": "clarify"}
        if path == "/v1/sessions":
            session = {"id": f"psess_{uuid.uuid4()}", "partnerKeyId": "key_test", **body, "hasCallback": False,
                       "status": "pending", "sessionUrl": "https://lumiseal.test/partner-session/x", "isExpired": False,
                       "expiresAt": (datetime.now(UTC) + timedelta(minutes=body["expiresInMinutes"])).isoformat(),
                       "createdAt": now, "updatedAt": now, "messages": [], "assessment": None, "score": None,
                       "misconceptionCodes": []}
            self.sessions[session["id"]] = session
            return {"session": session}
        session_id, _, action = path.removeprefix("/v1/sessions/").partition("/")
        session = self.sessions.get(session_id)
        if session is None:
            raise UpstreamError("HTTP 404", 404, {"error": "Partner session not found."})
        if action == "reply":
            if session["status"] != "pending":
                raise UpstreamError("HTTP 409", 409, {"error": "Partner session is no longer pending."})
            turn = sum(1 for m in session["messages"] if m["sender"] == "user")
            reply = {"text": f"Pertanyaan Lumi ke-{turn + 1}?", "replyType": "probe-deeper"}
            session["messages"] += [
                {"id": f"msg_{uuid.uuid4()}", "sender": "user", "text": body["text"], "createdAt": now},
                {"id": f"msg_{uuid.uuid4()}", "sender": "student", **reply, "createdAt": now},
            ]
            return {"reply": reply, "session": session}
        if action == "complete":
            if session["status"] == "pending":
                session.update(status="completed", completedAt=now, score=self.overall, misconceptionCodes=self.codes,
                               assessment={"overall": self.overall, "conceptualAccuracy": 80, "completeness": 75,
                                           "clarity": 90, "useOfExamples": 70,
                                           "misconceptions": ["Ringan dan sedang masih tertukar."],
                                           "conceptsToImprove": ["Contoh hambatan berat."],
                                           "recommendations": ["Tambahkan contoh nyata."]})
            return {"session": session, "webhookDelivery": {"attempted": False, "ok": True}}
        raise AssertionError(f"unexpected LumiSeal call {method} {url}")

    def lumiseal_calls(self, suffix):
        return [call for call in self.calls if call.url.endswith(suffix)]


@pytest.fixture
def settings(tmp_path):
    return Settings(db_path=tmp_path / "data" / "integration.sqlite3", core_base_url=CORE, outbound_enabled=False)


@pytest.fixture
def app(settings):
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def world(settings):
    configured = settings.model_copy(update={"core_api_key": None})
    with TestClient(create_app(configured)) as client:
        core, lumiseal = FakeCore(), FakeLumiSeal()
        service = client.app.state.certifications
        service.core.send = core
        service.core.api_key = INTEGRATION_KEY
        service.lumiseal = LumiSealAdapter(LUMISEAL, LUMISEAL_KEY, lumiseal)

        def user(**certification):
            token, user_id = core.token_for()
            if certification:
                core.certification[user_id] = certification
            return SimpleNamespace(id=user_id, headers={"Authorization": f"Bearer {token}"})

        def start(account):
            return client.post("/api/certifications/sessions", headers=account.headers)

        def explain(account, session_id, text="Banjir adalah genangan air yang menutup jalan."):
            return client.post(f"/api/certifications/sessions/{session_id}/messages", json={"text": text}, headers=account.headers)

        def finish(account, session_id):
            return client.post(f"/api/certifications/sessions/{session_id}/finish", headers=account.headers)

        yield SimpleNamespace(client=client, core=core, lumiseal=lumiseal, user=user, start=start, explain=explain,
                              finish=finish, settings=configured, service=service)
