from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.config.database import connection_to
from src.modules.environment.http import SourceError
from src.modules.environment.open_meteo import grid_point, parse_forecast
from src.modules.environment.petabencana import parse_reports

WEATHER = "/api/environment/weather"
LAT, LON = -6.9147, 107.6098


def hour(offset=0):
    return (datetime.now(UTC) + timedelta(hours=offset)).replace(minute=0, second=0, microsecond=0)


def open_meteo_payload(hours=48, start=None):
    """Same shape as a real Open-Meteo response requested with timezone=UTC."""
    first = start or hour(-2)
    times = [(first + timedelta(hours=index)).strftime("%Y-%m-%dT%H:%M") for index in range(hours)]
    return {
        "latitude": -6.9244285, "longitude": 107.60539, "timezone": "GMT", "utc_offset_seconds": 0,
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C"},
        "hourly": {
            "time": times,
            "temperature_2m": [24.0 + index % 5 for index in range(hours)],
            "precipitation": [0.5 * (index % 3) for index in range(hours)],
            "precipitation_probability": [10 * (index % 10) for index in range(hours)],
            "weather_code": [61 if index % 3 else 2 for index in range(hours)],
            "wind_speed_10m": [3.0 for _ in range(hours)],
        },
    }


def flood_feature(pkey, lat, lon, created_at, depth=40):
    """Same shape as a real PetaBencana GeoJSON feature."""
    return {
        "type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {
            "pkey": pkey, "created_at": created_at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "source": "grasp",
            "status": "confirmed", "disaster_type": "flood", "report_data": {"report_type": "flood", "flood_depth": depth},
            "tags": {"instance_region_code": "ID-JB"}, "title": None, "text": "Banjir",
        },
    }


class FakeSource:
    def __init__(self, payload=None):
        self.payload = payload
        self.calls = []
        self.fail = False

    def __call__(self, url, params):
        self.calls.append((url, params))
        if self.fail:
            raise SourceError("down")
        return self.payload


@pytest.fixture
def env(anonymous):
    weather, floods = FakeSource(open_meteo_payload()), FakeSource({"statusCode": 200, "result": {"type": "FeatureCollection", "features": []}})
    anonymous.app.state.open_meteo.fetch = weather
    anonymous.app.state.flood_evidence.fetch = floods
    return SimpleNamespace(client=anonymous, weather=weather, floods=floods)


# --- parsing --------------------------------------------------------------------------------


def test_open_meteo_hourly_arrays_are_parsed_as_utc():
    hours = parse_forecast(open_meteo_payload(hours=3, start=datetime(2026, 12, 2, 0, tzinfo=UTC)))
    first = hours[datetime(2026, 12, 2, 0, tzinfo=UTC)]
    assert (first.temperature_c, first.precipitation_mm, first.precipitation_probability, first.weather_code) == (24.0, 0.0, 0, 2)
    assert len(hours) == 3


@pytest.mark.parametrize("payload", [{}, {"hourly": {"time": ["2026-12-02T00:00"], "temperature_2m": []}}, {"hourly": {"time": ["bukan-waktu"]}}])
def test_unexpected_open_meteo_payload_is_a_source_error(payload):
    with pytest.raises(SourceError):
        parse_forecast(payload)


def test_petabencana_features_are_parsed_and_malformed_ones_skipped():
    at = datetime(2026, 12, 2, 5, 44, 4, 539000, tzinfo=UTC)
    payload = {"statusCode": 200, "result": {"type": "FeatureCollection", "features": [
        flood_feature("400130", 3.69, 98.66, at),
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}, "properties": {"pkey": "x"}},
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": ["a", "b"]}, "properties": {"pkey": "y", "created_at": "2026"}},
    ]}}
    assert parse_reports(payload) == [("400130", 3.69, 98.66, "2026-12-02T05:44:04.539000+00:00", 40.0)]
    with pytest.raises(SourceError):
        parse_reports({"statusCode": 500})


# --- weather --------------------------------------------------------------------------------


def test_weather_for_the_requested_hour_with_source_and_fetch_time(env):
    response = env.client.get(WEATHER, params={"lat": LAT, "lon": LON, "at": (hour(3) + timedelta(minutes=40)).isoformat()})
    assert response.status_code == 200
    body = response.json()
    assert datetime.fromisoformat(body["at"]) == hour(3)
    assert (body["latitude"], body["longitude"]) == grid_point(LAT, LON)
    assert body["source"] == "Open-Meteo" and body["stale"] is False
    assert set(body) >= {"temperature_c", "precipitation_mm", "precipitation_probability", "weather_code", "wind_speed_kmh", "fetched_at"}
    url, params = env.weather.calls[0]
    assert url == "https://api.open-meteo.com/v1/forecast"
    assert params["timezone"] == "UTC" and "precipitation" in params["hourly"]


def test_forecast_is_cached_per_grid_cell_and_refreshed_after_an_hour(env, settings):
    env.client.get(WEATHER, params={"lat": LAT, "lon": LON})
    env.client.get(WEATHER, params={"lat": LAT + 0.001, "lon": LON - 0.001})  # same ~5.5 km cell
    assert len(env.weather.calls) == 1
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE weather_cache SET fetched_at = ?", ((datetime.now(UTC) - timedelta(minutes=61)).isoformat(timespec="microseconds"),))
    env.client.get(WEATHER, params={"lat": LAT, "lon": LON})
    assert len(env.weather.calls) == 2


def test_failed_refresh_serves_the_last_cache_with_its_time(env, settings):
    env.client.get(WEATHER, params={"lat": LAT, "lon": LON})
    old = datetime.now(UTC) - timedelta(hours=3)
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE weather_cache SET fetched_at = ?", (old.isoformat(timespec="microseconds"),))
    env.weather.fail = True
    body = env.client.get(WEATHER, params={"lat": LAT, "lon": LON}).json()
    assert body["stale"] is True
    assert datetime.fromisoformat(body["fetched_at"]) == old


def test_no_cache_and_source_down_is_503(env):
    env.weather.fail = True
    response = env.client.get(WEATHER, params={"lat": LAT, "lon": LON})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_time_outside_the_forecast_is_404_and_naive_time_is_utc(env):
    assert env.client.get(WEATHER, params={"lat": LAT, "lon": LON, "at": (hour(100)).isoformat()}).status_code == 404
    naive = hour(1).replace(tzinfo=None).isoformat()
    assert datetime.fromisoformat(env.client.get(WEATHER, params={"lat": LAT, "lon": LON, "at": naive}).json()["at"]) == hour(1)


@pytest.mark.parametrize("params", [{"lat": LAT}, {"lon": LON}, {"lat": 95, "lon": LON}, {"lat": LAT, "lon": LON, "at": "kemarin"}])
def test_invalid_weather_parameters(env, params):
    response = env.client.get(WEATHER, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- PetaBencana ----------------------------------------------------------------------------


def test_flood_reports_are_refreshed_at_most_every_ten_minutes_and_kept_on_failure(env, settings):
    adapter = env.client.app.state.flood_evidence
    env.floods.payload["result"]["features"] = [flood_feature("1", LAT, LON, datetime.now(UTC))]
    adapter.prepare()
    adapter.prepare()
    assert len(env.floods.calls) == 1
    url, params = env.floods.calls[0]
    assert url == "https://data.petabencana.id/reports"
    assert params == {"disaster": "flood", "timeperiod": 86400, "geoformat": "geojson"}

    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE source_fetches SET last_attempt_at = ?", ((datetime.now(UTC) - timedelta(minutes=11)).isoformat(timespec="microseconds"),))
    env.floods.fail = True
    adapter.prepare()
    assert len(env.floods.calls) == 2
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM petabencana_reports").fetchone()[0] == 1
        fetch = connection.execute("SELECT last_success_at, last_error FROM source_fetches").fetchone()
    assert fetch["last_success_at"] is not None and fetch["last_error"] == "down"


def test_corroboration_needs_300_m_and_one_hour(env):
    adapter = env.client.app.state.flood_evidence
    now = datetime.now(UTC)
    env.floods.payload["result"]["features"] = [flood_feature("near", LAT + 0.002, LON, now - timedelta(minutes=50))]  # ~220 m
    adapter.prepare()
    assert adapter.corroborates(LAT, LON, now) is True
    assert adapter.corroborates(LAT + 0.006, LON, now) is False          # ~440 m away
    assert adapter.corroborates(LAT, LON, now + timedelta(hours=1)) is False  # 1 h 50 min apart


def test_flood_incident_is_verified_by_a_nearby_petabencana_report(env, make_user):
    env.floods.payload["result"]["features"] = [flood_feature("dekat", LAT + 0.001, LON, datetime.now(UTC) - timedelta(minutes=10))]
    user = make_user()
    headers = {"Authorization": f"Bearer {env.client.app.state.identity_security.issue_access(user.id)}"}
    body = {"latitude": LAT, "longitude": LON, "description": "Banjir setinggi lutut", "severity": "medium",
            "position": {"latitude": LAT, "longitude": LON, "accuracy_meters": 10}}
    flood = env.client.post("/api/road-reports", json={**body, "incident_type": "flood"}, headers=headers).json()
    traffic = env.client.post("/api/road-reports", json={**body, "incident_type": "traffic"}, headers=headers).json()
    assert flood["incident_status"] == "verified"
    assert traffic["incident_status"] == "unconfirmed"  # PetaBencana only corroborates floods


def test_without_petabencana_data_floods_are_not_verified(env, make_user):
    env.floods.fail = True
    user = make_user()
    headers = {"Authorization": f"Bearer {env.client.app.state.identity_security.issue_access(user.id)}"}
    created = env.client.post("/api/road-reports", json={"latitude": LAT, "longitude": LON, "description": "Banjir", "incident_type": "flood", "severity": "low",
                                                              "position": {"latitude": LAT, "longitude": LON, "accuracy_meters": 10}}, headers=headers)
    assert created.status_code == 201 and created.json()["incident_status"] == "unconfirmed"


# --- GET /environment/floods (P2) -------------------------------------------------------------

FLOODS = "/api/environment/floods"


def flood_payload(*features):
    return {"statusCode": 200, "result": {"type": "FeatureCollection", "features": list(features)}}


def test_floods_lists_recent_reports_nearest_first(env):
    now = datetime.now(UTC)
    env.floods.payload = flood_payload(
        flood_feature("jauh", LAT + 0.009, LON, now - timedelta(hours=1)),        # ~1 km
        flood_feature("dekat", LAT + 0.001, LON, now - timedelta(minutes=30), depth=25),  # ~110 m
        flood_feature("lama", LAT, LON, now - timedelta(hours=7)),                # older than 6 hours
        flood_feature("luar", LAT + 0.05, LON, now - timedelta(minutes=5)),       # ~5.5 km
    )
    response = env.client.get(FLOODS, params={"lat": LAT, "lon": LON})
    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == ["dekat", "jauh"]
    assert body["items"][0]["flood_depth_cm"] == 25
    assert 100 < body["items"][0]["distance_meters"] < 120
    assert body["radius_meters"] == 2000 and body["source"] == "PetaBencana" and body["stale"] is False


def test_floods_radius_is_respected_and_validated(env):
    now = datetime.now(UTC)
    env.floods.payload = flood_payload(flood_feature("jauh", LAT + 0.009, LON, now - timedelta(hours=1)))
    assert env.client.get(FLOODS, params={"lat": LAT, "lon": LON, "radius": 500}).json()["items"] == []
    for params in ({"lat": LAT, "lon": LON, "radius": 0}, {"lat": LAT, "lon": LON, "radius": 20001}, {"lat": 91, "lon": LON}, {"lon": LON}):
        assert env.client.get(FLOODS, params=params).status_code == 422


def test_floods_serve_cache_when_source_fails_and_503_without_cache(env, settings):
    env.floods.fail = True
    assert env.client.get(FLOODS, params={"lat": LAT, "lon": LON}).status_code == 503
    env.floods.fail = False
    env.floods.payload = flood_payload(flood_feature("a", LAT, LON, datetime.now(UTC) - timedelta(minutes=10)))
    with connection_to(settings.db_path) as connection:
        connection.execute("DELETE FROM source_fetches")
    assert env.client.get(FLOODS, params={"lat": LAT, "lon": LON}).json()["stale"] is False
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE source_fetches SET last_attempt_at = ?", ((datetime.now(UTC) - timedelta(minutes=20)).isoformat(),))
    env.floods.fail = True
    body = env.client.get(FLOODS, params={"lat": LAT, "lon": LON}).json()
    assert body["stale"] is True and [item["id"] for item in body["items"]] == ["a"]
