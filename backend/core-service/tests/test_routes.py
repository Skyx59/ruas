from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from fastapi.testclient import TestClient

from src.config.database import connection_to
from src.main import create_app
from src.modules.billing.plans import PlanSummary
from src.modules.environment.http import SourceError
from src.modules.identity.models import Role
from src.modules.road_conditions.geo import METERS_PER_DEGREE_LATITUDE
from src.modules.route_recommendation.constants import CONFIDENCE_FACTORS, RISK_LEVELS, SEVERITY_POINTS
from src.modules.route_recommendation.ors import parse_routes
from src.modules.route_recommendation.risk import level_for, weather_points

A = (-6.9000, 107.6000)       # (lat, lon)
B = (-6.9000, 107.6300)       # ~3.3 km east
NORTH_DETOUR = -6.8950        # a parallel road ~550 m north


def meters_north(lat, meters):
    return lat + meters / METERS_PER_DEGREE_LATITUDE


def line(lat_start, lon_start, lat_end, lon_end, points=31):
    return [[lon_start + (lon_end - lon_start) * i / (points - 1), lat_start + (lat_end - lat_start) * i / (points - 1)] for i in range(points)]


def feature(coords, distance, duration):
    """One route in the shape of an ORS directions GeoJSON feature."""
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {"summary": {"distance": distance, "duration": duration},
                           "segments": [{"distance": distance, "duration": duration,
                                         "steps": [{"distance": distance, "duration": duration, "way_points": [0, len(coords) - 1]}]}],
                           "way_points": [0, len(coords) - 1]}}


DIRECT = feature(line(*A, *B), 3300.0, 600.0)
DETOUR = feature(line(*A, NORTH_DETOUR, A[1]) + line(NORTH_DETOUR, A[1], NORTH_DETOUR, B[1])[1:] + line(NORTH_DETOUR, B[1], *B)[1:], 4400.0, 780.0)


class FakeOrs:
    def __init__(self):
        self.calls = []
        self.direction_responses = [{"type": "FeatureCollection", "features": [DIRECT, DETOUR]}]
        self.places = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [107.6026, -6.9147]},
             "properties": {"label": "Stasiun Bandung, Bandung, Indonesia", "name": "Stasiun Bandung"}}]}

    def __call__(self, method, url, params=None, body=None, headers=None):
        self.calls.append(SimpleNamespace(method=method, url=url, params=params, body=body, headers=headers))
        if "/search" in url or "/autocomplete" in url:
            return self.places
        response = self.direction_responses[min(len(self.directions_calls()) - 1, len(self.direction_responses) - 1)]
        if isinstance(response, Exception):
            raise response
        return response

    def directions_calls(self):
        return [call for call in self.calls if "/directions/" in call.url]


class Plans:
    def __init__(self):
        self.plus = set()

    def plan_for(self, user_id):
        return PlanSummary(code="plus" if str(user_id) in self.plus else "gratis")


def weather_payload(precip_by_hour=None, start=None):
    first = start or (datetime.now(UTC) - timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
    times = [first + timedelta(hours=i) for i in range(72)]
    precip_by_hour = precip_by_hour or {}
    return {"hourly": {
        "time": [t.strftime("%Y-%m-%dT%H:%M") for t in times],
        "temperature_2m": [25.0] * 72, "precipitation": [precip_by_hour.get(t, 0.0) for t in times],
        "precipitation_probability": [0] * 72, "weather_code": [61 if precip_by_hour.get(t) else 1 for t in times],
        "wind_speed_10m": [2.0] * 72,
    }}


@pytest.fixture
def world(settings, make_user):
    configured = settings.model_copy(update={"ors_api_key": SecretStr("test-ors-key")})
    with TestClient(create_app(configured)) as client:
        state = client.app.state
        ors, plans = FakeOrs(), Plans()
        state.ors.send = ors
        state.routes.plans = plans
        weather = SimpleNamespace(payload=weather_payload(), fail=False)

        def weather_fetch(url, params):
            if weather.fail:
                raise SourceError("down")
            return weather.payload
        state.open_meteo.fetch = weather_fetch
        floods = SimpleNamespace(features=[])
        state.flood_evidence.fetch = lambda url, params: {"statusCode": 200, "result": {"type": "FeatureCollection", "features": floods.features}}

        def account(name, role=Role.USER, plus=False):
            user = make_user(name, role)
            if plus:
                plans.plus.add(str(user.id))
            return SimpleNamespace(id=user.id, headers={"Authorization": f"Bearer {state.identity_security.issue_access(user.id)}"})

        def report(user, lat, lon, kind="traffic", severity="medium"):
            response = client.post("/api/road-reports", json={"latitude": lat, "longitude": lon, "description": "Uji rute",
                                                              "incident_type": kind, "severity": severity,
                                                              "position": {"latitude": lat, "longitude": lon, "accuracy_meters": 10}},
                                 headers=user.headers)
            assert response.status_code == 201, response.json()
            return response.json()

        def evaluate(user=None, **body):
            payload = {"origin": {"latitude": A[0], "longitude": A[1]}, "destination": {"latitude": B[0], "longitude": B[1]}, **body}
            return client.post("/api/routes/evaluate", json=payload, headers=user.headers if user else None)

        yield SimpleNamespace(client=client, ors=ors, plans=plans, weather=weather, floods=floods, account=account,
                              report=report, evaluate=evaluate, settings=configured)


# --- pure helpers ---------------------------------------------------------------------------


def test_route_times_are_spread_over_each_step_by_distance():
    route = parse_routes({"features": [DIRECT]})[0]
    assert route.seconds_at[0] == 0 and route.seconds_at[-1] == pytest.approx(600)
    assert route.seconds_at[15] == pytest.approx(300, rel=0.01)
    assert (route.distance_meters, route.duration_seconds) == (3300.0, 600.0)


def test_domain_values():
    assert SEVERITY_POINTS == {"low": 1, "medium": 2, "high": 4}
    assert CONFIDENCE_FACTORS == {"unconfirmed": 0.3, "disputed": 0.5, "confirmed": 0.8, "verified": 1.0}
    assert [level_for(s) for s in (0, 1.9, 2, 3.9, 4, 9)] == ["Rendah", "Rendah", "Sedang", "Sedang", "Tinggi", "Tinggi"]
    assert RISK_LEVELS[0] == (4.0, "Tinggi")
    assert [weather_points(p, 1) for p in (0.5, 1, 4.9, 5, 10)] == [0, 1, 1, 2, 4]
    assert weather_points(0, 95) == 4


# --- configuration and validation -----------------------------------------------------------


def test_routing_is_unavailable_until_the_ors_key_is_set(anonymous):
    response = anonymous.post("/api/routes/evaluate", json={"origin": {"latitude": A[0], "longitude": A[1]}, "destination": {"latitude": B[0], "longitude": B[1]}})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CONTRACT_UNAVAILABLE"


@pytest.mark.parametrize("body", [
    {"destination": None},
    {"mode": "bike"},
    {"preference": "cheapest"},
    {"round_trip": {"length_meters": 5000}},                       # round trip needs mode foot
    {"mode": "foot", "round_trip": {"length_meters": 100}},       # too short
])
def test_invalid_route_requests(world, body):
    response = world.evaluate(**body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- evaluation -----------------------------------------------------------------------------


def test_ors_request_uses_the_documented_path_header_and_alternatives(world):
    world.evaluate()
    call = world.ors.directions_calls()[0]
    assert call.url == "https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson"
    assert call.headers == {"Authorization": "test-ors-key"}  # no "Bearer" prefix
    assert call.body["coordinates"] == [[A[1], A[0]], [B[1], B[0]]]
    assert call.body["alternative_routes"]["target_count"] == 3
    world.evaluate(mode="foot")
    assert world.ors.directions_calls()[1].url.endswith("/v2/directions/foot-walking/geojson")


def test_eta_and_distance_come_from_ors_and_risk_is_separate(world):
    body = world.evaluate(preference="fastest").json()
    assert [r["eta_seconds"] for r in body["routes"]] == [600.0, 780.0]
    assert [r["distance_meters"] for r in body["routes"]] == [3300.0, 4400.0]
    first = body["routes"][0]
    assert first["risk_score"] == 0 and first["risk_level"] == "Rendah"
    assert first["reasons"] == ["Tidak ada kejadian aktif di sepanjang jalur."]
    assert set(body["data_updated_at"]) == {"incidents_evaluated_at", "weather_fetched_at", "floods_fetched_at"}


def test_incidents_within_30_m_add_severity_times_confidence(world):
    user = world.account("pelapor")
    world.report(user, meters_north(A[0], 20), 107.6150, "traffic", "high")   # 20 m from the direct road
    world.report(world.account("lain"), meters_north(A[0], 45), 107.6200, "traffic", "high")  # 45 m: ignored
    routes = world.evaluate(preference="fastest").json()["routes"]
    direct = routes[0]
    assert direct["incident_risk"] == 1.2  # high (4) x unconfirmed (0.3)
    assert [(h["status"], h["points"], h["factor"]) for h in direct["hazards"]] == [("unconfirmed", 4, 0.3)]
    assert "kemacetan" in direct["reasons"][0]
    assert routes[1]["incident_risk"] == 0


def test_incident_expiring_before_arrival_is_not_counted(world):
    user = world.account("pelapor")
    created = world.report(user, A[0], 107.6290, "traffic", "high")  # near the end of the direct road
    old = (datetime.now(UTC) - timedelta(hours=1, minutes=55)).isoformat(timespec="microseconds")
    with connection_to(world.settings.db_path) as connection:  # expires in ~5 minutes; arrival there ~10 minutes
        connection.execute("UPDATE road_reports SET created_at = ? WHERE id = ?", (old, created["id"]))
        connection.execute("UPDATE incidents SET last_activity_at = ? WHERE id = ?", (old, created["incident_id"]))
    direct = world.evaluate(preference="fastest").json()["routes"][0]
    assert direct["incident_risk"] == 0


def test_preferences_order_the_alternatives(world):
    for i in range(3):
        world.report(world.account(f"p{i}"), A[0], 107.6100 + i * 0.0001, "flood", "high")  # on the direct road
    fastest = world.evaluate(preference="fastest").json()["routes"]
    safest = world.evaluate(preference="safest").json()["routes"]
    balanced = world.evaluate(preference="balanced").json()["routes"]
    assert [r["eta_seconds"] for r in fastest] == [600.0, 780.0]
    assert [r["eta_seconds"] for r in safest] == [780.0, 600.0]
    assert fastest[0]["risk_score"] > 0 and safest[0]["risk_score"] == 0
    # The merged flood (one incident, weight 3 from 3 accounts = confirmed: 4 x 0.8) makes the
    # detour the balanced choice: its extra time is smaller than the risk gap (both normalized).
    assert fastest[0]["incident_risk"] == 3.2
    assert [r["eta_seconds"] for r in balanced] == [780.0, 600.0]


def test_high_obstacle_is_a_closed_road_avoided_by_rerouting(world):
    world.report(world.account("pelapor"), A[0], 107.6150, "obstacle", "high")
    world.ors.direction_responses = [
        {"type": "FeatureCollection", "features": [DIRECT]},
        {"type": "FeatureCollection", "features": [DETOUR]},
    ]
    body = world.evaluate().json()
    calls = world.ors.directions_calls()
    assert len(calls) == 2
    polygons = calls[1].body["options"]["avoid_polygons"]
    assert polygons["type"] == "MultiPolygon" and len(polygons["coordinates"]) == 1
    assert body["avoided_closures"] == 1
    assert [r["eta_seconds"] for r in body["routes"]] == [780.0]
    assert body["routes"][0]["passes_closure"] is False
    assert any("jalan tertutup" in reason for reason in body["routes"][0]["reasons"])


def test_unmatched_petabencana_flood_counts_with_factor_08(world):
    now = datetime.now(UTC)
    world.floods.features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [107.6150, A[0]]},
                              "properties": {"pkey": "pb-1", "created_at": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                                             "report_data": {"flood_depth": 30}}}]
    direct = world.evaluate(preference="fastest").json()["routes"][0]
    assert [(h["source"], h["risk"]) for h in direct["hazards"]] == [("petabencana", 1.6)]  # medium 2 x 0.8


def test_petabencana_flood_matching_an_incident_is_not_counted_twice(world):
    now = datetime.now(UTC)
    world.floods.features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [107.6151, A[0]]},
                              "properties": {"pkey": "pb-2", "created_at": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "report_data": {}}}]
    world.report(world.account("pelapor"), A[0], 107.6150, "flood", "low")
    direct = world.evaluate(preference="fastest").json()["routes"][0]
    assert [(h["source"], h["status"]) for h in direct["hazards"]] == [("incident", "verified")]  # corroborated, no extra


def test_weather_is_judged_at_the_hour_each_point_is_passed(world):
    depart = (datetime.now(UTC) + timedelta(hours=3)).replace(minute=55, second=0, microsecond=0)
    rain_hour = (depart + timedelta(hours=1)).replace(minute=0)
    world.weather.payload = weather_payload({rain_hour: 6.0})  # 6 mm/h only in the following hour
    direct = world.evaluate(preference="fastest", depart_at=depart.isoformat()).json()["routes"][0]
    assert direct["weather_risk"] == 2  # the trip (10 min) crosses into the rainy hour
    assert any("hujan sedang" in reason for reason in direct["reasons"])
    early = world.evaluate(preference="fastest", depart_at=depart.replace(minute=0).isoformat()).json()["routes"][0]
    assert early["weather_risk"] == 0


def test_weather_outage_is_reported_not_invented(world):
    world.weather.fail = True
    direct = world.evaluate().json()["routes"][0]
    assert direct["weather_risk"] == 0
    assert any("cuaca tidak tersedia" in reason for reason in direct["reasons"])


def test_ors_responses_are_cached(world):
    world.evaluate()
    world.evaluate()
    assert len(world.ors.directions_calls()) == 1


def test_no_route_and_ors_outage(world):
    world.ors.direction_responses = [SourceError("HTTP 404", status=404, body={"error": {"code": 2009, "message": "Route could not be found"}})]
    assert world.evaluate().status_code == 404
    world.ors.direction_responses = [SourceError("timeout")]
    assert world.evaluate(mode="foot").status_code == 503


# --- round trip and running -----------------------------------------------------------------


def test_round_trip_is_a_plus_feature(world):
    gratis, plus = world.account("gratis"), world.account("plus", plus=True)
    body = {"mode": "foot", "destination": None, "round_trip": {"length_meters": 5000}}
    assert world.evaluate(gratis, **body).status_code == 403
    assert world.evaluate(None, **body).status_code == 403
    assert world.evaluate(plus, **body).status_code == 200
    call = world.ors.directions_calls()[-1]
    assert call.body["coordinates"] == [[A[1], A[0]]]
    assert call.body["options"]["round_trip"] == {"length": 5000, "points": 3, "seed": 1}
    assert "alternative_routes" not in call.body


def test_running_assessment_and_better_hours(world):
    runner = world.account("pelari")
    start = (datetime.now(UTC) + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
    world.weather.payload = weather_payload({start: 12.0})  # heavy rain at the planned hour only
    body = world.client.post("/api/running/assess", json={
        "latitude": A[0], "longitude": A[1], "start_at": start.isoformat(),
        "average_distance_meters": 5000, "pace_minutes_per_km": 6,
    }, headers=runner.headers).json()
    assert body["radius_meters"] == 1500 and body["duration_minutes"] == 30  # 5 km / pi, batas atas 1,5 km
    assert body["area"]["weather_risk"] == 4 and body["area"]["risk_level"] == "Tinggi"
    assert body["better_hours"] and all(h["risk_score"] < 4 for h in body["better_hours"])
    assert body["loop_route"] is None and "Plus" in body["loop_route_note"]

    plus = world.account("pelari.plus", plus=True)
    world.ors.direction_responses = [{"type": "FeatureCollection", "features": [feature(line(*A, -6.89, 107.61) + line(-6.89, 107.61, *A)[1:], 5000, 3600)]}]
    loop = world.client.post("/api/running/assess", json={
        "latitude": A[0], "longitude": A[1], "start_at": start.isoformat(),
        "average_distance_meters": 5000, "pace_minutes_per_km": 6,
    }, headers=plus.headers).json()["loop_route"]
    assert loop["distance_meters"] == 5000


# --- places, risk API, saved routes, alerts ---------------------------------------------------


def test_place_search_uses_pelias_with_indonesia_boundary(world):
    user = world.account("warga")
    places = world.client.get("/api/places/search", params={"q": "Stasiun Bandung", "lat": A[0], "lon": A[1]}, headers=user.headers).json()
    assert places == [{"label": "Stasiun Bandung, Bandung, Indonesia", "latitude": -6.9147, "longitude": 107.6026}]
    call = world.ors.calls[-1]
    assert call.url == "https://api.heigit.org/pelias/v1/search"
    assert call.params == {"text": "Stasiun Bandung", "boundary.country": "IDN", "size": 5, "focus.point.lat": A[0], "focus.point.lon": A[1]}
    assert call.headers == {"Authorization": "test-ors-key"}
    assert world.client.get("/api/places/search", params={"q": "x"}, headers=user.headers).status_code == 422


def test_place_autocomplete_uses_pelias_autocomplete_for_partial_text(world):
    user = world.account("warga")
    many = world.ors.places["features"] * 8
    world.ors.places = {"type": "FeatureCollection", "features": many}
    places = world.client.get("/api/places/autocomplete", params={"q": "Stasiun Band", "lat": A[0], "lon": A[1]}, headers=user.headers)
    assert places.status_code == 200 and len(places.json()) == 5  # same count as search
    call = world.ors.calls[-1]
    assert call.url == "https://api.heigit.org/pelias/v1/autocomplete"
    assert call.params == {"text": "Stasiun Band", "boundary.country": "IDN", "focus.point.lat": A[0], "focus.point.lon": A[1]}
    calls = len(world.ors.calls)
    world.client.get("/api/places/autocomplete", params={"q": "Stasiun Band", "lat": A[0], "lon": A[1]}, headers=user.headers)
    assert len(world.ors.calls) == calls  # cached for 5 minutes
    assert world.client.get("/api/places/autocomplete", params={"q": "St"}, headers=user.headers).status_code == 422
    assert world.client.get("/api/places/autocomplete", params={"q": "Stasiun"}).status_code == 401


def test_admin_accounts_cannot_use_personal_route_features(world):
    admin = world.account("mod.admin", Role.ADMIN)
    run = {"latitude": A[0], "longitude": A[1], "start_at": datetime.now(UTC).isoformat(), "average_distance_meters": 5000, "pace_minutes_per_km": 7}
    for method, path, body in [
        ("GET", "/api/saved-routes", None),
        ("POST", "/api/saved-routes", {"name": "Kantor", "origin": {"latitude": A[0], "longitude": A[1]},
                                       "destination": {"latitude": B[0], "longitude": B[1]}, "mode": "driving"}),
        ("DELETE", "/api/saved-routes/3fa85f64-5717-4562-b3fc-2c963f66afa6", None),
        ("GET", "/api/alerts", None),
        ("POST", "/api/running/assess", run),
    ]:
        response = world.client.request(method, path, json=body, headers=admin.headers)
        assert response.status_code == 403, path
        assert "moderation only" in response.json()["error"]["message"]
    # Public route evaluation stays open to them, for moderation context.
    assert world.client.post("/api/routes/evaluate", json={"origin": {"latitude": A[0], "longitude": A[1]},
                             "destination": {"latitude": B[0], "longitude": B[1]}, "mode": "driving"}, headers=admin.headers).status_code == 200


def test_road_risk_accepts_a_token_or_a_risk_api_key(world):
    admin = world.account("risk.admin", Role.ADMIN)
    key = world.client.post("/api/admin/api-keys", json={"name": "Mitra", "kind": "mitra", "reason": "Uji Risk API", "daily_quota": 2}, headers=admin.headers).json()["api_key"]
    world.report(world.account("pelapor"), A[0], A[1], "flood", "medium")
    params = {"lat": A[0], "lon": A[1], "radius": 500}
    assert world.client.get("/api/road-risks", params=params).status_code == 401
    by_token = world.client.get("/api/road-risks", params=params, headers=admin.headers).json()
    assert by_token["incident_risk"] == 0.6 and by_token["risk_level"] == "Rendah"
    assert world.client.get("/api/road-risks", params={"lat": 95, "lon": A[1]}, headers={"X-API-Key": key}).status_code == 422
    for _ in range(2):
        assert world.client.get("/api/road-risks", params=params, headers={"X-API-Key": key}).status_code == 200
    assert world.client.get("/api/road-risks", params=params, headers={"X-API-Key": key}).status_code == 429  # invalid call was not counted


def test_saved_route_limits_follow_the_plan_and_ownership(world):
    gratis, plus, other = world.account("gratis"), world.account("plus", plus=True), world.account("lain")
    body = {"name": "Rumah ke kantor", "origin": {"latitude": A[0], "longitude": A[1]}, "destination": {"latitude": B[0], "longitude": B[1], "label": "Stasiun Bandung"}}
    first = world.client.post("/api/saved-routes", json=body, headers=gratis.headers)
    assert first.status_code == 201
    assert world.client.post("/api/saved-routes", json=body, headers=gratis.headers).status_code == 403
    listing = world.client.get("/api/saved-routes", headers=gratis.headers).json()
    assert listing["limit"] == 1 and [r["destination"]["label"] for r in listing["items"]] == ["Stasiun Bandung"]
    for _ in range(10):
        assert world.client.post("/api/saved-routes", json=body, headers=plus.headers).status_code == 201
    assert world.client.post("/api/saved-routes", json=body, headers=plus.headers).status_code == 403
    route_id = first.json()["id"]
    assert world.client.delete(f"/api/saved-routes/{route_id}", headers=other.headers).status_code == 404
    assert world.client.delete(f"/api/saved-routes/{route_id}", headers=gratis.headers).status_code == 204


def test_alerts_are_plus_only_and_flag_risky_saved_routes(world):
    gratis, plus = world.account("gratis"), world.account("plus", plus=True)
    assert world.client.get("/api/alerts", headers=gratis.headers).status_code == 403
    body = {"name": "Rute harian", "origin": {"latitude": A[0], "longitude": A[1]}, "destination": {"latitude": B[0], "longitude": B[1]}, "preference": "fastest"}
    world.client.post("/api/saved-routes", json=body, headers=plus.headers)
    assert world.client.get("/api/alerts", headers=plus.headers).json()["items"] == []
    world.ors.direction_responses = [{"type": "FeatureCollection", "features": [DIRECT]}]
    with connection_to(world.settings.db_path) as connection:
        connection.execute("DELETE FROM ors_cache")
    for i in range(3):
        world.report(world.account(f"saksi{i}"), A[0], 107.6100 + i * 0.0001, "flood", "high")
    alerts = world.client.get("/api/alerts", headers=plus.headers).json()["items"]
    assert [(a["name"], a["risk_level"]) for a in alerts] == [("Rute harian", "Sedang")]


# --- departure suggestions (Plus) -----------------------------------------------------------


def test_departure_suggestions_are_a_plus_feature(world):
    gratis = world.evaluate(world.account("gratis")).json()
    assert gratis["departure_suggestions"] is None
    assert gratis["departure_note"] == "Saran jam berangkat tersedia di paket Plus."
    anonymous = world.evaluate().json()
    assert anonymous["departure_suggestions"] is None


def test_departure_suggestions_offer_later_hours_with_lower_risk(world):
    plus = world.account("plus", plus=True)
    world.report(world.account("pelapor"), A[0], 107.6150, "traffic", "high")  # active for 2 hours
    body = world.evaluate(plus, preference="fastest").json()
    assert body["routes"][0]["risk_score"] > 0
    depart = datetime.fromisoformat(body["depart_at"])
    suggestions = body["departure_suggestions"]
    assert [datetime.fromisoformat(s["depart_at"]) - depart for s in suggestions] == [
        timedelta(hours=2), timedelta(hours=2, minutes=30), timedelta(hours=3),
    ]
    assert all(s["risk_score"] == 0 and s["risk_level"] == "Rendah" for s in suggestions)
    first = suggestions[0]
    assert datetime.fromisoformat(first["arrival_at"]) - datetime.fromisoformat(first["depart_at"]) == timedelta(seconds=600)
    assert body["departure_note"] is None


def test_departure_suggestions_are_empty_when_no_hour_is_safer(world):
    body = world.evaluate(world.account("plus", plus=True)).json()
    assert body["departure_suggestions"] == []
    assert body["departure_note"] == "Tidak ada jam berangkat dalam 3 jam berikutnya dengan risiko lebih rendah."


def test_single_route_through_an_incident_gets_an_alternative_around_it(world):
    world.ors.direction_responses = [{"type": "FeatureCollection", "features": [DIRECT]},
                                     {"type": "FeatureCollection", "features": [DIRECT, DETOUR]}]
    world.report(world.account("pelapor"), A[0], 107.6150, "flood", "medium")
    body = world.evaluate(preference="safest").json()
    calls = world.ors.directions_calls()
    assert len(calls) == 2 and "alternative_routes" in calls[1].body
    assert len(calls[1].body["options"]["avoid_polygons"]["coordinates"]) == 1
    assert [(r["eta_seconds"], r["avoids_hazards"]) for r in body["routes"]] == [(780.0, True), (600.0, False)]
    assert body["routes"][1]["reasons"][0] == "Melewati banjir sedang (belum terkonfirmasi)."


def test_routes_without_incidents_are_not_asked_again(world):
    world.evaluate()
    assert len(world.ors.directions_calls()) == 1


def test_running_counts_nearby_incidents_more_and_ignores_far_ones(world):
    runner = world.account("pelari.dekat")
    reporter = world.account("pelapor.lari")
    start = (datetime.now(UTC) + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    world.report(reporter, meters_north(A[0], 200), A[1], "flood", "medium")     # 200 m dari titik mulai
    world.report(reporter, meters_north(A[0], 2400), A[1], "traffic", "high")   # 2,4 km, di luar area lari 5 km
    body = world.client.post("/api/running/assess", json={
        "latitude": A[0], "longitude": A[1], "start_at": start.isoformat(),
        "average_distance_meters": 5000, "pace_minutes_per_km": 6,
    }, headers=runner.headers).json()
    hazards = body["area"]["hazards"]
    assert [h["incident_type"] for h in hazards] == ["flood"]
    # medium 2 x unconfirmed 0,3 = 0,6; di 200 m dari radius 1.500 m bobotnya 1 - 0,5 x 0,1333
    assert body["area"]["incident_risk"] == round(0.6 * (1 - 0.5 * 200 / 1500), 4)
    assert body["area"]["reasons"][0] == "Banjir sedang (belum terkonfirmasi), 200 m dari titik."
