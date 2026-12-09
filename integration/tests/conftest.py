import json
import uuid
from datetime import UTC, datetime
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
    """Stands in for the LumiSeal HTTP API (send_json signature), shaped like its OpenAPI 0.3.0."""

    def __init__(self):
        self.calls = []
        self.overall = 82
        self.down = False

    def __call__(self, method, url, params=None, body=None, headers=None):
        self.calls.append(SimpleNamespace(method=method, url=url, body=body))
        if self.down:
            raise UpstreamError("TimeoutError")
        for message in body["messages"]:
            assert {"id", "sender", "text", "createdAt"} <= set(message), message
        if url.endswith("/student/reply"):
            turn = sum(1 for m in body["messages"] if m["sender"] == "user")
            return {"text": f"Pertanyaan Lumi ke-{turn + 1}?", "replyType": "probe-deeper" if turn else "clarify"}
        if url.endswith("/assessment/evaluate"):
            return {"overall": self.overall, "conceptualAccuracy": 80, "completeness": 75, "clarity": 90, "useOfExamples": 70,
                    "misconceptions": ["Ringan dan sedang masih tertukar."], "conceptsToImprove": ["Contoh hambatan berat."],
                    "recommendations": ["Tambahkan contoh nyata."]}
        raise AssertionError(f"unexpected LumiSeal call {method} {url}")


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
        service.lumiseal = LumiSealAdapter(LUMISEAL, lumiseal)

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
