import json
import threading
from types import SimpleNamespace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from src.config.database import connection_to
from src.events import IncidentStatusChanged, ReportModerated, ReportSubmitted
from src.modules.credibility.constants import TIER_WEIGHTS
from src.modules.credibility.standing import Certification, ContributorStanding
from src.modules.identity.models import Role
from src.modules.road_conditions.constants import CONFIRMATIONS_PER_HOUR, REPORTS_PER_HOUR_BY_TIER
from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE, distance_meters

REPORTS = "/api/road-reports"
INCIDENTS = "/api/incidents"
LAT, LON = -6.9147, 107.6098
REASON = "Keputusan moderator setelah pemeriksaan"


def north(meters):
    return LAT + meters / METERS_PER_DEGREE_LATITUDE


def at(lat=LAT, lon=LON, accuracy=10):
    """A GPS fix of the sender (reports and confirmations must come from within 300 m)."""
    return {"latitude": lat, "longitude": lon, "accuracy_meters": accuracy}


def report(kind="traffic", severity="medium", lat=LAT, lon=LON, **extra):
    return {"latitude": lat, "longitude": lon, "description": "Uji kejadian", "incident_type": kind, "severity": severity,
            "position": at(lat, lon), **extra}


class Tiers:
    """Test standing provider: every account is "baru" unless set otherwise."""

    def __init__(self):
        self.tiers = {}

    def standing_for(self, user_id):
        tier = self.tiers.get(str(user_id), "baru")
        return ContributorStanding(tier=tier, weight=TIER_WEIGHTS[tier], certification=Certification(status="not_certified"))


@pytest.fixture
def world(anonymous, make_user):
    """Accounts with ready access tokens (no password hashing per login) and an event log."""
    tiers = Tiers()
    service = anonymous.app.state.road_conditions
    service.standing = tiers
    events = []
    for event_type in (ReportSubmitted, IncidentStatusChanged, ReportModerated):
        anonymous.app.state.event_bus.subscribe(event_type, events.append)
    security = anonymous.app.state.identity_security

    class World:
        client = anonymous
        log = events

        @staticmethod
        def account(name, role=Role.USER, tier="baru"):
            user = make_user(name, role)
            tiers.tiers[str(user.id)] = tier
            return SimpleNamespace(
                id=user.id, username=user.username,
                headers={"Authorization": f"Bearer {security.issue_access(user.id)}"},
            )

        @staticmethod
        def post(user, **fields):
            return anonymous.post(REPORTS, json=report(**fields), headers=user.headers)

        @staticmethod
        def confirm(user, incident_id, state, position=None):
            if position is None:
                incident = anonymous.get(f"{INCIDENTS}/{incident_id}").json()
                position = at(incident["latitude"], incident["longitude"]) if "latitude" in incident else at()
            return anonymous.post(f"{INCIDENTS}/{incident_id}/confirmations", json={"state": state, "position": position}, headers=user.headers)

        @staticmethod
        def incident(incident_id, user=None):
            return anonymous.get(f"{INCIDENTS}/{incident_id}", headers=user.headers if user else None).json()

    return World


def shift(settings, incident_id, delta):
    """Move every timestamp of an incident into the past by `delta`."""
    with connection_to(settings.db_path) as connection:
        for table, columns in [("incidents", ["created_at", "last_activity_at"]), ("road_reports", ["created_at"]), ("confirmations", ["created_at", "updated_at", "ongoing_at"])]:
            key = "id" if table == "incidents" else "incident_id"
            for row in connection.execute(f"SELECT rowid, {', '.join(columns)} FROM {table} WHERE {key} = ?", (incident_id,)).fetchall():
                values = [
                    (datetime.fromisoformat(row[column]) - delta).isoformat(timespec="microseconds") if row[column] else None
                    for column in columns
                ]
                connection.execute(f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in columns)} WHERE rowid = ?", (*values, row[0]))


def logs(settings):
    with connection_to(settings.db_path) as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM moderation_logs ORDER BY created_at")]


# --- merging ------------------------------------------------------------------------------


def test_reports_of_the_same_type_within_150_m_join_one_incident(world):
    a, b, c = world.account("a.user"), world.account("b.user"), world.account("c.user")
    first = world.post(a).json()
    second = world.post(b, lat=north(140)).json()
    assert second["incident_id"] == first["incident_id"]
    third = world.post(c, lat=north(160)).json()
    assert third["incident_id"] != first["incident_id"]  # 160 m from the first incident's center
    other_type = world.post(c, kind="flood").json()
    assert other_type["incident_id"] not in {first["incident_id"], third["incident_id"]}
    incident = world.incident(first["incident_id"])
    assert incident["report_count"] == 2 and incident["latitude"] == LAT  # center stays at the first report


def test_report_joins_the_nearest_of_several_candidates(world):
    a, b, c = world.account("a.user"), world.account("b.user"), world.account("c.user")
    west = world.post(a, lon=LON - 0.0012).json()   # ~132 m west
    east = world.post(b, lon=LON + 0.0010).json()   # ~110 m east
    assert west["incident_id"] != east["incident_id"]
    middle = world.post(c, lon=LON + 0.0001).json()
    assert middle["incident_id"] == east["incident_id"]


def test_expired_or_resolved_incidents_do_not_absorb_new_reports(world, settings):
    a, b = world.account("a.user"), world.account("b.user")
    old = world.post(a).json()
    shift(settings, old["incident_id"], timedelta(hours=2))
    assert world.incident(old["incident_id"])["status"] == "expired"
    fresh = world.post(b).json()
    assert fresh["incident_id"] != old["incident_id"]


def test_new_report_restarts_the_validity_window(world, settings):
    a, b = world.account("a.user"), world.account("b.user")
    first = world.post(a).json()
    shift(settings, first["incident_id"], timedelta(minutes=110))
    world.post(b)
    incident = world.incident(first["incident_id"])
    expires = datetime.fromisoformat(incident["expires_at"])
    assert expires - datetime.now(UTC) > timedelta(minutes=115)


def test_incident_severity_is_the_highest_reported(world):
    a, b = world.account("a.user"), world.account("b.user")
    first = world.post(a, kind="obstacle", severity="low").json()
    world.post(b, kind="obstacle", severity="high")
    assert world.incident(first["incident_id"])["severity"] == "high"


def test_concurrent_reports_at_one_spot_create_a_single_incident(world, settings):
    from src.modules.road_conditions.models import ReportCreate

    users = [world.account(f"crowd{index}") for index in range(6)]
    service = world.client.app.state.road_conditions
    barrier, results = threading.Barrier(len(users)), []

    def submit(user):
        barrier.wait()
        results.append(service.create_report(user.id, ReportCreate(**report())))

    threads = [threading.Thread(target=submit, args=(user,)) for user in users]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    from src.modules.road_conditions.service import Outcome

    assert len(results) == len(users)  # a worker that raised (e.g. "database is locked") appends nothing
    assert all(result.outcome is Outcome.OK for result in results)
    assert len({result.value.incident_id for result in results}) == 1
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM road_reports").fetchone()[0] == len(users)


# --- report limits ------------------------------------------------------------------------


@pytest.mark.parametrize("tier", ["baru", "tersertifikasi", "terpercaya"])
def test_hourly_report_limit_depends_on_tier(world, tier):
    user = world.account("limited.user", tier=tier)
    limit = REPORTS_PER_HOUR_BY_TIER[tier]
    for index in range(limit):
        response = world.post(user, lat=LAT + index * 0.01)
        assert response.status_code == 201
        assert response.headers["ratelimit-limit"] == str(limit)
        assert response.headers["ratelimit-remaining"] == str(limit - index - 1)
    blocked = world.post(user, lat=LAT + 1)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_requests"
    assert 3500 < int(blocked.headers["retry-after"]) <= 3600


def test_report_limit_values_match_the_domain_rules():
    assert REPORTS_PER_HOUR_BY_TIER == {"baru": 3, "tersertifikasi": 6, "terpercaya": 10}
    assert CONFIRMATIONS_PER_HOUR == 30


def test_report_limit_frees_up_after_an_hour(world, settings):
    user = world.account("limited.user")
    for index in range(3):
        world.post(user, lat=LAT + index * 0.01)
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE road_reports SET created_at = ?", ((datetime.now(UTC) - timedelta(minutes=61)).isoformat(timespec="microseconds"),))
    assert world.post(user, lat=LAT + 1).status_code == 201


# --- confirmations ------------------------------------------------------------------------


def test_reporters_cannot_confirm_their_incident(world):
    reporter = world.account("reporter")
    incident_id = world.post(reporter).json()["incident_id"]
    response = world.confirm(reporter, incident_id, "ongoing")
    assert response.status_code == 403
    assert world.incident(incident_id, reporter)["can_confirm"] is False


def test_confirmations_move_an_incident_to_confirmed_and_can_be_changed(world, settings):
    reporter, x, y = world.account("reporter"), world.account("x.user"), world.account("y.user")
    incident_id = world.post(reporter).json()["incident_id"]
    assert world.incident(incident_id, x)["can_confirm"] is True
    assert world.incident(incident_id)["can_confirm"] is None  # anonymous

    after_x = world.confirm(x, incident_id, "ongoing").json()
    assert after_x["status"] == "unconfirmed" and after_x["my_confirmation"] == "ongoing"
    after_y = world.confirm(y, incident_id, "ongoing").json()
    assert after_y["status"] == "confirmed" and after_y["ongoing_weight"] == 3.0 and after_y["ongoing_accounts"] == 3

    changed = world.confirm(y, incident_id, "cleared").json()
    assert changed["my_confirmation"] == "cleared"
    assert (changed["ongoing_weight"], changed["cleared_weight"]) == (2.0, 1.0)
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM confirmations WHERE incident_id = ?", (incident_id,)).fetchone()[0] == 2


def test_crowd_resolution_closes_the_incident(world):
    reporter, x, y, z = (world.account(name) for name in ["reporter", "x.user", "y.user", "z.user"])
    incident_id = world.post(reporter).json()["incident_id"]
    world.confirm(x, incident_id, "cleared")
    resolved = world.confirm(y, incident_id, "cleared").json()
    assert resolved["status"] == "resolved"
    late = world.confirm(z, incident_id, "ongoing")
    assert late.status_code == 409
    assert world.incident(incident_id, z)["can_confirm"] is False
    # A new report at the same spot starts a new incident.
    assert world.post(z).json()["incident_id"] != incident_id


def test_verified_needs_a_trusted_account(world):
    reporter = world.account("reporter", tier="tersertifikasi")
    trusted = world.account("trusted.user", tier="terpercaya")
    other = world.account("other.user", tier="tersertifikasi")
    incident_id = world.post(reporter).json()["incident_id"]
    world.confirm(other, incident_id, "ongoing")
    assert world.incident(incident_id)["status"] == "confirmed"  # 3.0 from 2 accounts
    verified = world.confirm(trusted, incident_id, "ongoing").json()
    assert verified["status"] == "verified" and verified["ongoing_weight"] == 5.0


def test_expired_incidents_cannot_be_confirmed(world, settings):
    reporter, x = world.account("reporter"), world.account("x.user")
    incident_id = world.post(reporter).json()["incident_id"]
    shift(settings, incident_id, timedelta(hours=3))
    response = world.confirm(x, incident_id, "ongoing")
    assert response.status_code == 409
    assert "expired" in response.json()["error"]["message"]


def test_ongoing_confirmation_extends_validity_but_cleared_does_not(world, settings):
    reporter, x, y = world.account("reporter"), world.account("x.user"), world.account("y.user")
    incident_id = world.post(reporter).json()["incident_id"]
    shift(settings, incident_id, timedelta(minutes=100))
    before = datetime.fromisoformat(world.incident(incident_id)["expires_at"])
    assert datetime.fromisoformat(world.confirm(x, incident_id, "cleared").json()["expires_at"]) == before
    after = datetime.fromisoformat(world.confirm(y, incident_id, "ongoing").json()["expires_at"])
    assert after - datetime.now(UTC) > timedelta(minutes=115)


def test_confirmation_limit_is_thirty_per_hour(world):
    confirmer = world.account("busy.user")
    reporters = [world.account(f"rep{index}", tier="terpercaya") for index in range(4)]
    incident_ids = []
    for index in range(31):
        owner = reporters[index % 4]
        incident_ids.append(world.post(owner, lat=LAT + index * 0.01).json()["incident_id"])
    for incident_id in incident_ids[:30]:
        assert world.confirm(confirmer, incident_id, "ongoing").status_code == 200
    blocked = world.confirm(confirmer, incident_ids[30], "ongoing")
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


@pytest.mark.parametrize("body", [{}, {"state": "maybe"}, {"state": "ongoing", "weight": 5}])
def test_invalid_confirmation_body(world, body):
    reporter, x = world.account("reporter"), world.account("x.user")
    incident_id = world.post(reporter).json()["incident_id"]
    response = world.client.post(f"{INCIDENTS}/{incident_id}/confirmations", json=body, headers=x.headers)
    assert response.status_code == 422


def test_confirming_requires_login_and_an_existing_incident(world):
    x = world.account("x.user")
    assert world.client.post(f"{INCIDENTS}/{uuid4()}/confirmations", json={"state": "ongoing"}).status_code == 401
    assert world.confirm(x, uuid4(), "ongoing").status_code == 404


# --- ADMIN decisions ----------------------------------------------------------------------


def make_disputed(world):
    reporter = world.account("reporter")
    supporters = [world.account(f"sup{index}") for index in range(2)]
    doubters = [world.account(f"dbt{index}") for index in range(3)]
    incident_id = world.post(reporter).json()["incident_id"]
    for user in supporters:
        world.confirm(user, incident_id, "ongoing")
    for user in doubters:
        world.confirm(user, incident_id, "cleared")
    assert world.incident(incident_id)["status"] == "disputed"
    return incident_id


@pytest.mark.parametrize("decision", ["confirmed", "resolved"])
def test_admin_decides_disputed_incidents_with_a_logged_reason(world, settings, decision):
    incident_id = make_disputed(world)
    admin = world.account("mod.admin", Role.ADMIN)
    response = world.client.patch(f"{INCIDENTS}/{incident_id}/resolution", json={"decision": decision, "reason": REASON}, headers=admin.headers)
    assert response.status_code == 200
    assert response.json()["status"] == decision
    log = logs(settings)[-1]
    assert (log["action"], log["target_type"], log["target_id"], log["reason"], log["actor_id"]) == (
        f"incident.{'confirm' if decision == 'confirmed' else 'resolve'}", "incident", incident_id, REASON, str(admin.id)
    )
    again = world.client.patch(f"{INCIDENTS}/{incident_id}/resolution", json={"decision": decision, "reason": REASON}, headers=admin.headers)
    assert again.status_code == 409


def test_admin_can_only_decide_disputed_incidents_and_never_verify(world, settings):
    reporter, admin = world.account("reporter"), world.account("mod.admin", Role.ADMIN)
    incident_id = world.post(reporter).json()["incident_id"]
    path = f"{INCIDENTS}/{incident_id}/resolution"
    assert world.client.patch(path, json={"decision": "resolved", "reason": REASON}, headers=admin.headers).status_code == 409
    assert world.client.patch(path, json={"decision": "verified", "reason": REASON}, headers=admin.headers).status_code == 422
    assert world.client.patch(path, json={"decision": "resolved"}, headers=admin.headers).status_code == 422
    assert world.client.patch(path, json={"decision": "resolved", "reason": REASON}, headers=reporter.headers).status_code == 403
    assert world.client.patch(f"{INCIDENTS}/{uuid4()}/resolution", json={"decision": "resolved", "reason": REASON}, headers=admin.headers).status_code == 404
    assert logs(settings) == []


def test_admin_who_took_part_cannot_decide(world, settings):
    # ADMIN accounts cannot report any more; reports filed before an account became ADMIN still
    # bar it from deciding that incident.
    incident_id = make_disputed(world)
    admin = world.account("mod.admin")
    assert world.post(admin).status_code == 201  # joins the incident as a reporter while still a USER
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE users SET role = 'ADMIN' WHERE id = ?", (str(admin.id),))
    response = world.client.patch(f"{INCIDENTS}/{incident_id}/resolution", json={"decision": "confirmed", "reason": REASON}, headers=admin.headers)
    assert response.status_code == 403


def test_admin_accounts_cannot_report_or_confirm(world):
    reporter, admin = world.account("reporter"), world.account("mod.admin", Role.ADMIN)
    incident_id = world.post(reporter).json()["incident_id"]
    created = world.post(admin)
    assert created.status_code == 403 and "moderation only" in created.json()["error"]["message"]
    assert world.confirm(admin, incident_id, "ongoing").status_code == 403


# --- witness radius -------------------------------------------------------------------------


def test_witness_rules_are_public():
    from src.modules.road_conditions.constants import MAX_POSITION_ACCURACY_METERS, MAX_POSITION_AGE_SECONDS, WITNESS_RADIUS_METERS
    assert (WITNESS_RADIUS_METERS, MAX_POSITION_ACCURACY_METERS, MAX_POSITION_AGE_SECONDS) == (300, 100, 120)


def test_reports_are_accepted_only_near_the_sender(world):
    from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE
    assert world.client.get(f"{REPORTS}/rules").json() == {"radius_meters": 300, "max_accuracy_meters": 100, "max_age_seconds": 120}
    user = world.account("near.user")
    north = lambda meters: LAT + meters / METERS_PER_DEGREE_LATITUDE
    far = world.post(user, position=at(north(320), LON, accuracy=10))
    assert far.status_code == 422
    issue = far.json()["error"]["issues"][0]
    assert issue["field"] == ["body", "position"] and "320 m" in issue["message"]
    assert world.post(user, position=at(north(290), LON)).status_code == 201
    # GPS accuracy widens the allowance, but fixes worse than 100 m are refused outright.
    assert world.post(user, kind="obstacle", position=at(north(380), LON, accuracy=90)).status_code == 201
    vague = world.post(user, kind="flood", position=at(LAT, LON, accuracy=150))
    assert vague.status_code == 422 and vague.json()["error"]["issues"][0]["field"] == ["body", "position", "accuracy_meters"]
    assert world.post(user, kind="flood", position=None).status_code == 422


def test_confirmations_are_accepted_only_near_the_incident(world):
    from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE
    reporter, witness = world.account("reporter"), world.account("witness")
    incident_id = world.post(reporter).json()["incident_id"]
    away = at(LAT + 2_000 / METERS_PER_DEGREE_LATITUDE, LON)
    response = world.confirm(witness, incident_id, "cleared", position=away)
    assert response.status_code == 422 and response.json()["error"]["issues"][0]["field"] == ["body", "position"]
    assert world.confirm(witness, incident_id, "cleared").status_code == 200
    assert world.client.post(f"{INCIDENTS}/{uuid4()}/confirmations", json={"state": "ongoing", "position": at()}, headers=witness.headers).status_code == 404


def test_incident_detail_marks_only_the_callers_reports(world):
    a, b = world.account("a.user"), world.account("b.user")
    incident_id = world.post(a).json()["incident_id"]
    world.post(b)
    path = f"{INCIDENTS}/{incident_id}"
    assert [item["is_mine"] for item in world.client.get(path, headers=a.headers).json()["reports"]] == [True, False]
    assert [item["is_mine"] for item in world.client.get(path, headers=b.headers).json()["reports"]] == [False, True]
    public = world.client.get(path).json()["reports"]
    assert [item["is_mine"] for item in public] == [False, False] and all(item["reporter"] is None for item in public)


# --- spam moderation ----------------------------------------------------------------------


def test_spam_report_is_hidden_and_stops_counting(world, settings):
    a, b, admin = world.account("a.user"), world.account("b.user"), world.account("mod.admin", Role.ADMIN)
    first = world.post(a).json()
    spam = world.post(b).json()
    assert world.incident(first["incident_id"])["report_count"] == 2
    response = world.client.patch(f"{REPORTS}/{spam['id']}/moderation", json={"status": "spam", "reason": "Iklan, bukan kondisi jalan"}, headers=admin.headers)
    assert response.status_code == 204
    assert world.client.get(f"{REPORTS}/{spam['id']}").status_code == 404
    assert spam["id"] not in [item["id"] for item in world.client.get(REPORTS).json()["items"]]
    assert world.client.get(f"{REPORTS}/mine", headers=b.headers).json()["items"] == []
    incident = world.incident(first["incident_id"])
    assert incident["report_count"] == 1 and incident["ongoing_weight"] == 1.0
    log = logs(settings)[-1]
    assert (log["action"], log["target_id"], log["reason"]) == ("report.spam", spam["id"], "Iklan, bukan kondisi jalan")
    assert json.loads(log["details"]) == {"incident_id": first["incident_id"]}
    # The spam report still counts toward its author's hourly limit and report total.
    assert world.client.get("/api/auth/me/profile", headers=b.headers).json()["statistics"]["reports"] == 1


def test_incident_whose_only_report_is_spam_disappears(world):
    a, admin = world.account("a.user"), world.account("mod.admin", Role.ADMIN)
    created = world.post(a).json()
    # Catatan moderasi opsional: hapus spam tanpa catatan tetap diterima.
    assert world.client.patch(f"{REPORTS}/{created['id']}/moderation", json={"status": "spam"}, headers=admin.headers).status_code == 204
    assert world.client.get(f"{INCIDENTS}/{created['incident_id']}").status_code == 404
    assert world.client.get(INCIDENTS).json()["items"] == []


# --- reads and filters --------------------------------------------------------------------


def test_incident_listing_filters_and_distance_order(world, settings):
    a, b, c = world.account("a.user"), world.account("b.user"), world.account("c.user")
    near = world.post(a).json()["incident_id"]
    far = world.post(b, lat=north(1500)).json()["incident_id"]
    flood = world.post(c, kind="flood", lat=north(600)).json()["incident_id"]
    items = world.client.get(INCIDENTS, params={"lat": LAT, "lon": LON, "radius": 2000}).json()["items"]
    assert [item["id"] for item in items] == [near, flood, far]
    assert items[0]["distance_meters"] == 0.0
    assert [i["id"] for i in world.client.get(INCIDENTS, params={"lat": LAT, "lon": LON, "radius": 1000}).json()["items"]] == [near, flood]
    assert [i["id"] for i in world.client.get(INCIDENTS, params={"type": "flood"}).json()["items"]] == [flood]

    shift(settings, near, timedelta(hours=3))
    assert near not in [i["id"] for i in world.client.get(INCIDENTS).json()["items"]]
    expired = world.client.get(INCIDENTS, params={"status": "expired"}).json()["items"]
    assert [i["id"] for i in expired] == [near]
    both = world.client.get(INCIDENTS, params=[("status", "expired"), ("status", "unconfirmed")]).json()["items"]
    assert {i["id"] for i in both} == {near, far, flood}


@pytest.mark.parametrize(
    "params",
    [{"lat": LAT}, {"lon": LON}, {"radius": 100}, {"lat": LAT, "lon": LON, "radius": 0},
     {"lat": LAT, "lon": LON, "radius": 20_001}, {"lat": 91, "lon": LON}, {"status": "pending"}, {"type": "fire"}],
)
def test_invalid_area_and_filter_parameters(world, params):
    for path in [INCIDENTS, REPORTS]:
        if path == REPORTS and "status" in params:
            continue
        response = world.client.get(path, params=params)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"


def test_report_listing_filters_by_area_type_and_since(world, settings):
    a, b = world.account("a.user"), world.account("b.user")
    near = world.post(a).json()
    far = world.post(b, kind="flood", lat=north(3000)).json()
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE road_reports SET created_at = ? WHERE id = ?", ("2026-01-01T00:00:00.000000+00:00", far["id"]))
    ids = lambda params: [item["id"] for item in world.client.get(REPORTS, params=params).json()["items"]]
    assert ids({"lat": LAT, "lon": LON, "radius": 1000}) == [near["id"]]
    assert ids({"type": "flood"}) == [far["id"]]
    assert ids({"since": "2026-06-01T00:00:00Z"}) == [near["id"]]
    assert set(ids({})) == {near["id"], far["id"]}


def test_report_responses_carry_the_incident_status(world):
    reporter, x, y = world.account("reporter"), world.account("x.user"), world.account("y.user")
    created = world.post(reporter).json()
    world.confirm(x, created["incident_id"], "ongoing")
    world.confirm(y, created["incident_id"], "ongoing")
    assert world.client.get(f"{REPORTS}/{created['id']}").json()["incident_status"] == "confirmed"
    assert world.client.get(f"{REPORTS}/mine", headers=reporter.headers).json()["items"][0]["incident_status"] == "confirmed"


def test_invalid_token_on_optional_endpoints_is_rejected(world):
    reporter = world.account("reporter")
    incident_id = world.post(reporter).json()["incident_id"]
    bad = {"Authorization": "Bearer not-a-token"}
    assert world.client.get(INCIDENTS, headers=bad).status_code == 401
    assert world.client.get(f"{INCIDENTS}/{incident_id}", headers=bad).status_code == 401


def test_distance_helper_is_accurate_enough():
    assert abs(distance_meters(LAT, LON, north(150), LON) - 150) < 0.5


# --- profile statistics and events --------------------------------------------------------


def test_profile_statistics_count_verified_reports_and_confirmations(world):
    reporter = world.account("reporter", tier="tersertifikasi")
    trusted, other = world.account("trusted.user", tier="terpercaya"), world.account("other.user", tier="tersertifikasi")
    incident_id = world.post(reporter).json()["incident_id"]
    world.confirm(other, incident_id, "ongoing")
    world.confirm(trusted, incident_id, "ongoing")
    stats = world.client.get("/api/auth/me/profile", headers=reporter.headers).json()["statistics"]
    assert stats == {"reports": 1, "verified": 1, "confirmations": 0}
    assert world.client.get("/api/auth/me/profile", headers=trusted.headers).json()["statistics"]["confirmations"] == 1


def test_domain_events_are_published(world):
    reporter, x, y, admin = world.account("reporter"), world.account("x.user"), world.account("y.user"), world.account("mod.admin", Role.ADMIN)
    created = world.post(reporter).json()
    world.confirm(x, created["incident_id"], "ongoing")
    world.confirm(y, created["incident_id"], "ongoing")
    world.client.patch(f"{REPORTS}/{created['id']}/moderation", json={"status": "spam", "reason": "Uji event moderasi"}, headers=admin.headers)
    kinds = [type(event).__name__ for event in world.log]
    assert kinds == ["ReportSubmitted", "IncidentStatusChanged", "IncidentStatusChanged", "ReportModerated", "IncidentStatusChanged"]
    changes = [(event.previous, event.current) for event in world.log if isinstance(event, IncidentStatusChanged)]
    assert changes == [(None, "unconfirmed"), ("unconfirmed", "confirmed"), ("confirmed", "unconfirmed")]


def test_milestones_are_recorded_for_later_credibility_rules(world, settings):
    reporter, x, y = world.account("reporter"), world.account("x.user"), world.account("y.user")
    incident_id = world.post(reporter).json()["incident_id"]
    world.confirm(x, incident_id, "ongoing")
    world.confirm(y, incident_id, "ongoing")
    with connection_to(settings.db_path) as connection:
        row = connection.execute("SELECT supported_at, crowd_resolved_at FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    assert row["supported_at"] is not None and row["crowd_resolved_at"] is None


def test_removed_verification_endpoint_is_gone(world):
    admin = world.account("mod.admin", Role.ADMIN)
    response = world.client.patch(f"{REPORTS}/{uuid4()}/verification", json={"verification_status": "verified"}, headers=admin.headers)
    assert response.status_code in (404, 405)


def test_phase1_database_gains_incident_tables_without_backfilling_old_reports(settings):
    import sqlite3

    from src.config.database import initialize_database

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    typed, untyped = str(uuid4()), str(uuid4())
    with sqlite3.connect(settings.db_path) as raw:
        raw.execute(
            "CREATE TABLE road_reports (id TEXT PRIMARY KEY NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, "
            "description TEXT NOT NULL, created_at TEXT NOT NULL, verification_status TEXT NOT NULL DEFAULT 'pending', "
            "incident_type TEXT, severity TEXT, location_label TEXT, owner_id TEXT)"
        )
        raw.execute("INSERT INTO road_reports (id, latitude, longitude, description, created_at, incident_type, severity) VALUES (?, -6.9, 107.6, 'Lama bertipe', '2026-11-24T00:00:00.000000+00:00', 'flood', 'low')", (typed,))
        raw.execute("INSERT INTO road_reports (id, latitude, longitude, description, created_at) VALUES (?, -6.9, 107.6, 'Lama tanpa tipe', '2026-11-24T00:00:00.000000+00:00')", (untyped,))
    for _ in range(2):
        initialize_database(settings.db_path)
    with connection_to(settings.db_path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"incidents", "confirmations", "account_actions"} <= tables
        rows = connection.execute("SELECT id, incident_id, moderation_status FROM road_reports ORDER BY description").fetchall()
        assert [tuple(row) for row in rows] == [(typed, None, "visible"), (untyped, None, "visible")]
        assert connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0] == 0
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


# --- regressions from the phase 2 review --------------------------------------------------


def test_account_whose_report_was_removed_as_spam_still_cannot_confirm(world):
    a, b, admin = world.account("a.user"), world.account("b.user"), world.account("mod.admin", Role.ADMIN)
    incident_id = world.post(a).json()["incident_id"]
    spam = world.post(b).json()
    world.client.patch(f"{REPORTS}/{spam['id']}/moderation", json={"status": "spam", "reason": "Laporan iklan"}, headers=admin.headers)
    assert world.incident(incident_id, b)["can_confirm"] is False
    assert world.confirm(b, incident_id, "ongoing").status_code == 403
    assert world.incident(incident_id)["ongoing_weight"] == 1.0


def test_retry_after_uses_the_report_that_frees_a_slot_after_a_tier_drop(world, settings):
    user = world.account("falling.user", tier="terpercaya")
    for index in range(10):
        assert world.post(user, lat=LAT + index * 0.01).status_code == 201
    with connection_to(settings.db_path) as connection:
        first = connection.execute("SELECT id FROM road_reports ORDER BY created_at LIMIT 1").fetchone()[0]
        connection.execute("UPDATE road_reports SET created_at = ? WHERE id = ?",
                           ((datetime.now(UTC) - timedelta(minutes=59)).isoformat(timespec="microseconds"), first))
    world.client.app.state.road_conditions.standing.tiers[str(user.id)] = "baru"
    blocked = world.post(user, lat=LAT + 1)
    assert blocked.status_code == 429
    # 9 reports remain inside the hour after the oldest leaves; the 3-per-hour budget frees only
    # when the 8th most recent one ages out, close to a full hour from now.
    assert int(blocked.headers["retry-after"]) > 3000


def test_reports_of_a_deleted_account_count_as_one_voice(world, settings):
    a, x = world.account("a.user"), world.account("x.user")
    incident_id = world.post(a).json()["incident_id"]
    world.post(a)
    world.confirm(x, incident_id, "ongoing")
    before = world.incident(incident_id)
    assert (before["status"], before["ongoing_weight"], before["ongoing_accounts"]) == ("unconfirmed", 2.0, 2)
    with connection_to(settings.db_path) as connection:
        connection.execute("DELETE FROM users WHERE id = ?", (str(a.id),))
    after = world.incident(incident_id)
    assert (after["status"], after["ongoing_weight"], after["ongoing_accounts"]) == ("unconfirmed", 2.0, 2)


def test_since_without_offset_is_read_as_utc(world, settings):
    user = world.account("a.user")
    created = world.post(user).json()
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE road_reports SET created_at = '2026-12-01T03:00:00.000000+00:00' WHERE id = ?", (created["id"],))
    ids = lambda since: [item["id"] for item in world.client.get(REPORTS, params={"since": since}).json()["items"]]
    assert ids("2026-12-01T08:00:00") == []
    assert ids("2026-12-01T02:00:00") == [created["id"]]
    assert ids("2026-12-01T08:00:00+07:00") == [created["id"]]  # 01:00 UTC


def test_switching_from_ongoing_to_cleared_does_not_shorten_validity(world, settings):
    reporter, x = world.account("reporter"), world.account("x.user")
    incident_id = world.post(reporter).json()["incident_id"]
    shift(settings, incident_id, timedelta(minutes=110))
    world.confirm(x, incident_id, "ongoing")
    extended = datetime.fromisoformat(world.incident(incident_id)["expires_at"])
    shift(settings, incident_id, timedelta(minutes=15))  # the report is now 2h05 old
    after = world.confirm(x, incident_id, "cleared").json()
    assert after["status"] == "unconfirmed"
    assert datetime.fromisoformat(after["expires_at"]) == extended - timedelta(minutes=15)


def test_inactive_incidents_are_listed_only_within_the_lookback(world, settings):
    reporter = world.account("reporter")
    recent = world.post(reporter).json()["incident_id"]
    old = world.post(reporter, lat=north(5000)).json()["incident_id"]
    shift(settings, recent, timedelta(days=1))
    shift(settings, old, timedelta(days=8))
    assert [i["id"] for i in world.client.get(INCIDENTS, params={"status": "expired"}).json()["items"]] == [recent]
    assert world.incident(old)["status"] == "expired"  # still readable directly


def test_listing_stops_scanning_once_the_page_is_full(world, monkeypatch):
    service = world.client.app.state.road_conditions
    reporters = [world.account(f"rep{index}", tier="terpercaya") for index in range(3)]
    for index in range(25):
        world.post(reporters[index % 3], lat=LAT + index * 0.01)
    monkeypatch.setattr("src.modules.road_conditions.service.LIST_SCAN_CHUNK", 5)
    scanned = []
    original = service._assess
    monkeypatch.setattr(service, "_assess", lambda connection, rows, now, cache=None: scanned.append(len(rows)) or original(connection, rows, now, cache))
    page = world.client.get(INCIDENTS, params={"limit": 3}).json()["items"]
    assert len(page) == 3 and scanned == [5]
