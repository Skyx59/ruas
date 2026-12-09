"""GET /admin/moderation-queue (P2): kejadian diperdebatkan dan akun dengan rasio terbantah tinggi."""
from types import SimpleNamespace

import pytest

from src.modules.credibility.constants import DISPUTED_RATIO_LIMIT
from src.modules.identity.models import Role
from src.modules.moderation.constants import RISKY_ACCOUNT_MIN_REPORTS
from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE

QUEUE = "/api/admin/moderation-queue"
LAT, LON = -6.9147, 107.6098
REASON = "Isi laporan bukan kondisi jalan"


def north(meters):
    return LAT + meters / METERS_PER_DEGREE_LATITUDE


@pytest.fixture
def people(anonymous, make_user):
    security = anonymous.app.state.identity_security

    def account(name, role=Role.USER, display_name=None):
        user = make_user(name, role)
        if display_name:
            anonymous.app.state.user_repository.set_display_name(user.id, display_name)
        return SimpleNamespace(id=user.id, headers={"Authorization": f"Bearer {security.issue_access(user.id)}"})

    return account


def report(client, user, lat=LAT, kind="flood"):
    body = {"latitude": lat, "longitude": LON, "description": "Uji antrean", "incident_type": kind, "severity": "medium",
            "position": {"latitude": lat, "longitude": LON, "accuracy_meters": 10}}
    response = client.post("/api/road-reports", json=body, headers=user.headers)
    assert response.status_code == 201, response.text
    return response.json()


def confirm(client, user, incident_id, state, lat=LAT):
    body = {"state": state, "position": {"latitude": lat, "longitude": LON, "accuracy_meters": 10}}
    response = client.post(f"/api/incidents/{incident_id}/confirmations", json=body, headers=user.headers)
    assert response.status_code == 200, response.text


def test_queue_is_admin_only(anonymous, people):
    assert anonymous.get(QUEUE).status_code == 401
    assert anonymous.get(QUEUE, headers=people("warga").headers).status_code == 403


def test_empty_queue_reports_its_thresholds(anonymous, people):
    body = anonymous.get(QUEUE, headers=people("moderator", Role.ADMIN).headers).json()
    assert body == {"disputed": [], "risky_accounts": [], "refuted_ratio_threshold": DISPUTED_RATIO_LIMIT, "min_reports": RISKY_ACCOUNT_MIN_REPORTS}


def test_disputed_incident_is_listed(anonymous, people):
    admin = people("moderator", Role.ADMIN)
    reporters = [people(f"pelapor{index}") for index in range(3)]
    incident_id = report(anonymous, reporters[0])["incident_id"]
    for reporter in reporters[1:]:
        assert report(anonymous, reporter)["incident_id"] == incident_id
    for index in range(3):
        confirm(anonymous, people(f"warga{index}"), incident_id, "cleared")
    body = anonymous.get(QUEUE, headers=admin.headers).json()
    assert [item["id"] for item in body["disputed"]] == [incident_id]
    assert body["disputed"][0]["status"] == "disputed"


def test_account_with_refuted_reports_is_listed_and_small_samples_are_not(anonymous, people):
    admin = people("moderator", Role.ADMIN)
    risky = people("pelapor.ragu", display_name="Akun Uji")
    created = [report(anonymous, risky, lat=north(1000 * index)) for index in range(RISKY_ACCOUNT_MIN_REPORTS)]
    few = people("pelapor.baru")
    few_reports = [report(anonymous, few, lat=north(10_000 + 1000 * index)) for index in range(RISKY_ACCOUNT_MIN_REPORTS - 1)]
    for spam in (created[0], few_reports[0]):
        response = anonymous.patch(f"/api/road-reports/{spam['id']}/moderation", json={"status": "spam", "reason": REASON}, headers=admin.headers)
        assert response.status_code == 204
    accounts = anonymous.get(QUEUE, headers=admin.headers).json()["risky_accounts"]
    assert len(accounts) == 1
    account = accounts[0]
    assert account["id"] == str(risky.id) and account["display_name"] == "Akun Uji" and account["is_active"] is True
    assert (account["reports"], account["refuted"], account["level"]) == (RISKY_ACCOUNT_MIN_REPORTS, 1, "baru")
    assert account["refuted_ratio"] == pytest.approx(1 / RISKY_ACCOUNT_MIN_REPORTS, abs=1e-4)
