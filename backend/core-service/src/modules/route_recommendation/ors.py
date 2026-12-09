import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from src.config.database import connection_to
from src.middleware.errors import ContractUnavailable
from src.modules.environment.http import Send, SourceError
from src.modules.road_conditions.geo import distance_meters

from .constants import ORS_ALTERNATIVES, PLACE_SEARCH_COUNTRY, PLACE_SEARCH_SIZE, ROUTE_CACHE_TTL

ORS_ROUTE_NOT_FOUND = {2009, 2010, 2004}  # route not found / point not found / limit exceeded


@dataclass(frozen=True)
class RouteGeometry:
    """One ORS route: [lon, lat] points with the cumulative travel time (s) at each point."""

    coordinates: list[tuple[float, float]]
    seconds_at: list[float]
    distance_meters: float
    duration_seconds: float


@dataclass(frozen=True)
class Place:
    label: str
    latitude: float
    longitude: float


class RouteNotFound(Exception):
    pass


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def parse_routes(payload: dict) -> list[RouteGeometry]:
    """ORS directions GeoJSON -> routes. Time at each point is spread over each step's
    duration in proportion to distance between the step's way points."""
    try:
        routes = []
        for feature in payload["features"]:
            coordinates = [(float(point[0]), float(point[1])) for point in feature["geometry"]["coordinates"]]
            properties = feature["properties"]
            summary = properties.get("summary", {})
            seconds = [0.0] * len(coordinates)
            for segment in properties.get("segments", []):
                for step in segment.get("steps", []):
                    start, end = step["way_points"]
                    base, duration = seconds[start], float(step.get("duration", 0))
                    lengths = [
                        distance_meters(coordinates[i][1], coordinates[i][0], coordinates[i + 1][1], coordinates[i + 1][0])
                        for i in range(start, end)
                    ]
                    total = sum(lengths) or 1.0
                    running = 0.0
                    for offset, length in enumerate(lengths, start=1):
                        running += length
                        seconds[start + offset] = base + duration * running / total
            # Keep times monotonic even if a step list is incomplete.
            for index in range(1, len(seconds)):
                seconds[index] = max(seconds[index], seconds[index - 1])
            routes.append(RouteGeometry(
                coordinates, seconds, float(summary.get("distance", 0.0)), float(summary.get("duration", seconds[-1]))
            ))
        return routes
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise SourceError("unexpected ORS directions response") from exc


def parse_places(payload: dict) -> list[Place]:
    try:
        places = []
        for feature in payload["features"]:
            longitude, latitude = feature["geometry"]["coordinates"][:2]
            properties = feature.get("properties", {})
            places.append(Place(properties.get("label") or properties.get("name") or "", float(latitude), float(longitude)))
        return places
    except (KeyError, TypeError, ValueError) as exc:
        raise SourceError("unexpected ORS geocoding response") from exc


class OrsAdapter:
    """openrouteservice directions and geocoding (api.heigit.org). The key is sent in the
    Authorization header without a Bearer prefix. Responses are cached in SQLite."""

    def __init__(self, db_path: Path, base_url: str, geocode_url: str, api_key: str | None, send: Send) -> None:
        self.db_path = db_path
        self.base_url = base_url.rstrip("/")
        self.geocode_url = geocode_url.rstrip("/")
        self.api_key = api_key
        self.send = send

    def _require_key(self) -> None:
        if not self.api_key:
            raise ContractUnavailable("Routing is not configured yet (ORS_API_KEY is empty).")

    def _cached(self, key: str, request) -> dict:
        now = datetime.now(UTC)
        digest = hashlib.sha256(key.encode()).hexdigest()
        with connection_to(self.db_path) as connection:
            row = connection.execute("SELECT payload, fetched_at FROM ors_cache WHERE key = ?", (digest,)).fetchone()
        if row is not None and now - datetime.fromisoformat(row["fetched_at"]) < ROUTE_CACHE_TTL:
            return json.loads(row["payload"])
        payload = request()
        with connection_to(self.db_path) as connection:
            connection.execute(
                "INSERT INTO ors_cache (key, payload, fetched_at) VALUES (?, ?, ?) ON CONFLICT (key) DO UPDATE SET "
                "payload = excluded.payload, fetched_at = excluded.fetched_at",
                (digest, json.dumps(payload), _stamp(now)),
            )
            connection.execute("DELETE FROM ors_cache WHERE fetched_at < ?", (_stamp(now - ROUTE_CACHE_TTL),))
        return payload

    def directions(self, profile: str, coordinates: list[tuple[float, float]], *, alternatives: bool = True,
                   avoid_polygons: dict | None = None, round_trip: dict | None = None) -> list[RouteGeometry]:
        """Routes for [lon, lat] coordinates. Raises RouteNotFound when ORS finds none."""
        self._require_key()
        body: dict = {"coordinates": [list(point) for point in coordinates], "instructions": True}
        options: dict = {}
        if avoid_polygons:
            options["avoid_polygons"] = avoid_polygons
        if round_trip:
            options["round_trip"] = round_trip
        if options:
            body["options"] = options
        if alternatives and not round_trip:
            body["alternative_routes"] = dict(ORS_ALTERNATIVES)
        url = f"{self.base_url}/v2/directions/{profile}/geojson"

        def request():
            try:
                return self.send("POST", url, body=body, headers={"Authorization": self.api_key})
            except SourceError as exc:
                code = (exc.body or {}).get("error", {}).get("code") if isinstance(exc.body, dict) else None
                if exc.status in (400, 404) and code in ORS_ROUTE_NOT_FOUND:
                    raise RouteNotFound() from exc
                raise

        routes = parse_routes(self._cached(f"{url}|{json.dumps(body, sort_keys=True)}", request))
        if not routes:
            raise RouteNotFound()
        return routes

    def search(self, text: str, focus: tuple[float, float] | None = None) -> list[Place]:
        self._require_key()
        params: dict = {"text": text, "boundary.country": PLACE_SEARCH_COUNTRY, "size": PLACE_SEARCH_SIZE}
        if focus is not None:
            params["focus.point.lat"], params["focus.point.lon"] = focus
        url = f"{self.geocode_url}/search"
        payload = self._cached(f"{url}|{json.dumps(params, sort_keys=True)}",
                               lambda: self.send("GET", url, params=params, headers={"Authorization": self.api_key}))
        return parse_places(payload)

    def autocomplete(self, text: str, focus: tuple[float, float] | None = None) -> list[Place]:
        """Pelias autocomplete: built for partial text typed so far. It takes no size parameter,
        so the result is cut to the same count as search."""
        self._require_key()
        params: dict = {"text": text, "boundary.country": PLACE_SEARCH_COUNTRY}
        if focus is not None:
            params["focus.point.lat"], params["focus.point.lon"] = focus
        url = f"{self.geocode_url}/autocomplete"
        payload = self._cached(f"{url}|{json.dumps(params, sort_keys=True)}",
                               lambda: self.send("GET", url, params=params, headers={"Authorization": self.api_key}))
        return parse_places(payload)[:PLACE_SEARCH_SIZE]
