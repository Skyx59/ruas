from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.config.database import connection_to
from src.events import CertificationCompleted
from src.main import create_app
from src.modules.credibility.constants import CERTIFICATION_PASS_SCORE, TIER_WEIGHTS
from src.modules.credibility.models import TrackRecord
from src.modules.credibility.service import tier_from
from src.modules.identity.models import Role

GUIDE = "panduan-2026.1"
CERTS = "/api/credibility/certifications"
REPORTS = "/api/road-reports"
INCIDENTS = "/api/incidents"
LAT, LON = -6.9147, 107.6098


def record(reports, supported, disputed):
    return TrackRecord(reports=reports, supported=supported, disputed=disputed, disputed_ratio=round(disputed / reports, 4) if reports else 0.0)


# --- tier rules -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("certified", "track", "tier"),
    [
        (False, record(20, 20, 0), "baru"),                   # not certified
        (True, record(0, 0, 0), "tersertifikasi"),
        (True, record(4, 4, 0), "tersertifikasi"),             # 4 supported < 5
        (True, record(5, 5, 0), "terpercaya"),
        (True, record(10, 5, 1), "terpercaya"),                # 10% refuted
        (True, record(10, 6, 2), "tersertifikasi"),            # 20% reached: one level below Terpercaya
        (True, record(5, 2, 1), "baru"),                       # 20% of 5 reports: one level below Tersertifikasi
        (True, record(4, 2, 1), "tersertifikasi"),             # 25% but fewer than 5 reports: no demotion
        (True, record(9, 7, 1), "terpercaya"),                 # 11%
    ],
)
def test_tier_rules(certified, track, tier):
    assert tier_from(certified, track) == tier


def test_weights_match_the_domain_rules():
    assert TIER_WEIGHTS == {"baru": 1.0, "tersertifikasi": 1.5, "terpercaya": 2.0}
    assert CERTIFICATION_PASS_SCORE == 75


# --- fixtures -----------------------------------------------------------------------------


@pytest.fixture
def guided(settings):
    configured = settings.model_copy(update={
        "certification_guide_version": GUIDE,
        "certification_guide_url": "https://example.org/panduan-ruas.pdf",
    })
    with TestClient(create_app(configured)) as client:
        yield client


@pytest.fixture
def app(guided, make_user):
    security = guided.app.state.identity_security
    events = []
    guided.app.state.event_bus.subscribe(CertificationCompleted, events.append)

    def account(name, role=Role.USER):
        user = make_user(name, role)
        return SimpleNamespace(id=user.id, headers={"Authorization": f"Bearer {security.issue_access(user.id)}"})

    admin = account("cred.admin", Role.ADMIN)
    key = guided.post(
        "/api/admin/api-keys", json={"name": "Layanan integrasi", "kind": "integrasi", "reason": "Uji sertifikasi"},
        headers=admin.headers,
    ).json()["api_key"]
    return SimpleNamespace(client=guided, account=account, admin=admin, integration={"X-API-Key": key}, events=events)


def submit(app, user, session=None, score=80.0, misconceptions=(), guide=GUIDE, headers=None):
    body = {"session_id": session or f"sess-{uuid4()}", "user_id": str(user.id), "guide_version": guide,
            "score": score, "misconceptions": list(misconceptions)}
    return app.client.post(CERTS, json=body, headers=app.integration if headers is None else headers)


def me(app, user):
    return app.client.get("/api/credibility/me", headers=user.headers).json()


def post_report(app, user, lat=LAT, kind="traffic"):
    return app.client.post(REPORTS, json={"latitude": lat, "longitude": LON, "description": "Uji", "incident_type": kind, "severity": "medium",
                                       "position": {"latitude": lat, "longitude": LON, "accuracy_meters": 10}}, headers=user.headers).json()


def confirm(app, user, incident_id, state):
    incident = app.client.get(f"{INCIDENTS}/{incident_id}").json()
    position = {"latitude": incident.get("latitude", LAT), "longitude": incident.get("longitude", LON), "accuracy_meters": 10}
    return app.client.post(f"{INCIDENTS}/{incident_id}/confirmations", json={"state": state, "position": position}, headers=user.headers)


# --- guide ----------------------------------------------------------------------------------


def test_guide_is_served_from_configuration(app):
    assert app.client.get("/api/credibility/guide").json() == {"version": GUIDE, "pdf_url": "https://example.org/panduan-ruas.pdf"}


def test_guide_and_certifications_are_unavailable_until_configured(anonymous, make_user, admin_headers):
    response = anonymous.get("/api/credibility/guide")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"
    key = anonymous.post("/api/admin/api-keys", json={"name": "Integrasi", "kind": "integrasi", "reason": "Uji tanpa panduan"}, headers=admin_headers).json()["api_key"]
    user = make_user("plain.user")
    blocked = anonymous.post(CERTS, json={"session_id": "s1", "user_id": str(user.id), "guide_version": "x", "score": 90}, headers={"X-API-Key": key})
    assert blocked.status_code == 503 and blocked.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


# --- certification --------------------------------------------------------------------------


def test_certification_needs_an_integration_key(app):
    user = app.account("warga")
    assert submit(app, user, headers={}).status_code == 401
    partner = app.client.post("/api/admin/api-keys", json={"name": "Mitra", "kind": "mitra", "reason": "Uji cakupan"}, headers=app.admin.headers).json()["api_key"]
    assert submit(app, user, headers={"X-API-Key": partner}).status_code == 403
    assert submit(app, user, headers=user.headers).status_code == 401  # a user token is not an API key


@pytest.mark.parametrize(
    ("score", "misconceptions", "passed"),
    [(75, [], True), (74.9, [], False), (100, ["incident_type"], False), (100, ["severity"], False), (90, ["route_planning"], True)],
)
def test_pass_rule(app, score, misconceptions, passed):
    user = app.account("warga")
    response = submit(app, user, score=score, misconceptions=misconceptions)
    assert response.status_code == 201
    body = response.json()
    assert body["passed"] is passed
    assert body["tier"] == ("tersertifikasi" if passed else "baru")


def test_only_score_pass_session_and_guide_are_stored(app, settings):
    user = app.account("warga")
    submit(app, user, session="sesi-rahasia", score=88, misconceptions=["route_planning"])
    with connection_to(settings.db_path) as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(certifications)")]
        row = dict(connection.execute("SELECT * FROM certifications").fetchone())
    assert columns == ["session_id", "user_id", "guide_version", "score", "passed", "completed_at"]
    assert (row["session_id"], row["guide_version"], row["score"], row["passed"]) == ("sesi-rahasia", GUIDE, 88.0, 1)
    assert "route_planning" not in str(row)


def test_certification_is_idempotent_per_session(app):
    user = app.account("warga")
    first = submit(app, user, session="sesi-1", score=90)
    again = submit(app, user, session="sesi-1", score=90)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["completed_at"] == first.json()["completed_at"]
    assert len(app.events) == 1
    assert submit(app, user, session="sesi-1", score=50).status_code == 409


def test_unknown_user_and_wrong_guide_version(app):
    user = app.account("warga")
    assert submit(app, SimpleNamespace(id=uuid4())).status_code == 404
    assert submit(app, user, guide="panduan-lama").status_code == 409


def test_failed_attempt_can_be_retried_after_24_hours(app, settings):
    user = app.account("warga")
    assert submit(app, user, score=60).json()["passed"] is False
    status = me(app, user)["certification"]
    assert status["status"] == "failed"
    retry_at = datetime.fromisoformat(status["retry_available_at"])
    assert timedelta(hours=23, minutes=59) < retry_at - datetime.now(UTC) <= timedelta(hours=24)
    blocked = submit(app, user, score=90)
    assert blocked.status_code == 409 and "retried after" in blocked.json()["error"]["message"]
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE certifications SET completed_at = ?", ((datetime.now(UTC) - timedelta(hours=24, seconds=1)).isoformat(timespec="microseconds"),))
    assert submit(app, user, score=90).json()["passed"] is True
    assert me(app, user)["tier"] == "tersertifikasi"


def test_certification_counts_only_for_the_current_guide_version(app, settings, make_user):
    user = app.account("warga")
    submit(app, user, score=95)
    assert me(app, user)["certification"]["status"] == "certified"
    newer = settings.model_copy(update={"certification_guide_version": "panduan-2027.1", "certification_guide_url": "https://example.org/baru.pdf"})
    with TestClient(create_app(newer)) as client:
        profile = client.get("/api/credibility/me", headers=user.headers).json()
    assert profile["certification"] == {"status": "not_certified", "guide_version": "panduan-2027.1", "score": None, "completed_at": None, "retry_available_at": None}
    assert profile["tier"] == "baru"


def test_certification_event_is_published_once(app):
    user = app.account("warga")
    submit(app, user, session="sesi-ev", score=80)
    assert [(event.user_id, event.session_id, event.passed) for event in app.events] == [(str(user.id), "sesi-ev", True)]


# --- tier effects in Road Condition ----------------------------------------------------------


def test_certified_reporter_weighs_more_and_gets_a_higher_report_limit(app):
    reporter, helper = app.account("reporter"), app.account("helper")
    submit(app, reporter, score=90)
    created = app.client.post(REPORTS, json={"latitude": LAT, "longitude": LON, "description": "Uji", "incident_type": "traffic", "severity": "medium",
                                                "position": {"latitude": LAT, "longitude": LON, "accuracy_meters": 10}}, headers=reporter.headers)
    assert created.headers["ratelimit-limit"] == "6"
    incident = app.client.get(f"{INCIDENTS}/{created.json()['incident_id']}").json()
    assert incident["ongoing_weight"] == 1.5
    confirmed = confirm(app, helper, created.json()["incident_id"], "ongoing").json()
    assert (confirmed["status"], confirmed["ongoing_weight"]) == ("unconfirmed", 2.5)


def test_credibility_me_reports_quota_and_track_record(app):
    user = app.account("warga")
    profile = me(app, user)
    assert profile["tier"] == "baru" and profile["weight"] == 1.0
    assert profile["report_quota"] == {"limit": 3, "remaining": 3, "resets_at": None}
    assert profile["track_record"] == {"reports": 0, "supported": 0, "disputed": 0, "disputed_ratio": 0.0}
    for index in range(3):
        post_report(app, user, lat=LAT + index * 0.01)
    quota = me(app, user)["report_quota"]
    assert quota["remaining"] == 0 and quota["resets_at"] is not None
    assert app.client.get("/api/credibility/me").status_code == 401


# --- track record ---------------------------------------------------------------------------


def test_supported_reports_are_those_whose_incident_was_ever_confirmed(app):
    reporter, x, y, z, w = (app.account(name) for name in ["reporter", "x", "y", "z", "w"])
    incident_id = post_report(app, reporter)["incident_id"]
    confirm(app, x, incident_id, "ongoing")
    confirm(app, y, incident_id, "ongoing")  # confirmed
    confirm(app, z, incident_id, "cleared")
    confirm(app, w, incident_id, "cleared")  # later no longer confirmed: "ever" still counts
    assert me(app, reporter)["track_record"]["supported"] == 1


def test_quick_unsupported_crowd_resolution_refutes_the_report(app):
    reporter, x, y = app.account("reporter"), app.account("x"), app.account("y")
    incident_id = post_report(app, reporter)["incident_id"]
    confirm(app, x, incident_id, "cleared")
    assert confirm(app, y, incident_id, "cleared").json()["status"] == "resolved"
    assert me(app, reporter)["track_record"] == {"reports": 1, "supported": 0, "disputed": 1, "disputed_ratio": 1.0}


def test_crowd_resolution_with_another_supporter_or_after_30_minutes_does_not_refute(app, settings):
    supported_reporter, late_reporter = app.account("supported"), app.account("late")
    helpers = [app.account(f"h{index}") for index in range(5)]
    first = post_report(app, supported_reporter)["incident_id"]
    confirm(app, helpers[0], first, "ongoing")
    for helper in helpers[1:3]:
        confirm(app, helper, first, "cleared")
    confirm(app, helpers[3], first, "cleared")
    second = post_report(app, late_reporter, lat=LAT + 0.05)["incident_id"]
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE road_reports SET created_at = ? WHERE incident_id = ?", ((datetime.now(UTC) - timedelta(minutes=31)).isoformat(timespec="microseconds"), second))
    for helper in helpers[3:5]:
        confirm(app, helper, second, "cleared")
    assert me(app, supported_reporter)["track_record"]["disputed"] == 0
    assert me(app, late_reporter)["track_record"]["disputed"] == 0


def test_spam_and_admin_resolution_refute_reports(app):
    spammer, a = app.account("spammer"), app.account("a")
    incident_id = post_report(app, a)["incident_id"]
    spam = post_report(app, spammer)
    app.client.patch(f"{REPORTS}/{spam['id']}/moderation", json={"status": "spam", "reason": "Laporan iklan"}, headers=app.admin.headers)
    assert me(app, spammer)["track_record"] == {"reports": 1, "supported": 0, "disputed": 1, "disputed_ratio": 1.0}

    supporters = [app.account(f"s{index}") for index in range(2)]
    doubters = [app.account(f"d{index}") for index in range(3)]
    for user in supporters:
        confirm(app, user, incident_id, "ongoing")
    for user in doubters:
        confirm(app, user, incident_id, "cleared")
    resolved = app.client.patch(f"{INCIDENTS}/{incident_id}/resolution", json={"decision": "resolved", "reason": "Kondisi sudah normal"}, headers=app.admin.headers)
    assert resolved.status_code == 200
    track = me(app, a)["track_record"]
    assert (track["supported"], track["disputed"]) == (1, 1)  # it was confirmed once, then resolved by the ADMIN


def test_profile_contributor_uses_the_real_tier(app):
    user = app.account("warga")
    submit(app, user, score=90)
    contributor = app.client.get("/api/auth/me/profile", headers=user.headers).json()["contributor"]
    assert (contributor["tier"], contributor["weight"], contributor["certification"]["status"]) == ("tersertifikasi", 1.5, "certified")


def test_admin_accounts_cannot_be_certified(app):
    response = submit(app, app.admin, score=95)
    assert response.status_code == 403
    assert "moderation only" in response.json()["error"]["message"]


def test_bundled_guide_pdf_is_public(anonymous):
    response = anonymous.get("/api/credibility/guide/pdf")
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
