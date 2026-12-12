import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from src.config.database import connection_to
from src.middleware.errors import ContractUnavailable
from src.modules.environment.http import SourceError
from src.modules.environment.open_meteo import SourceUnavailable, grid_point
from src.modules.billing.constants import PLAN_PLUS
from src.modules.road_conditions.constants import (
    FLOOD_CORROBORATION_RADIUS_METERS,
    FLOOD_CORROBORATION_WINDOW,
    INCIDENT_TTL,
)
from src.modules.road_conditions.geo import bounding_box, distance_meters

from .constants import (
    CLOSURE_AVOID_RADIUS_METERS,
    CLOSURE_SEVERITY,
    CLOSURE_TYPE,
    CONFIDENCE_FACTORS,
    CORRIDOR_MARGIN_METERS,
    DEPARTURE_SUGGESTION_HORIZON,
    DEPARTURE_SUGGESTION_LIMIT,
    DEPARTURE_SUGGESTION_STEP,
    HAZARD_AVOID_RADIUS_METERS,
    ORS_PROFILES,
    RUNNING_EDGE_FACTOR,
    RUNNING_RADIUS_MAX_METERS,
    RUNNING_RADIUS_MIN_METERS,
    SAME_ROUTE_TOLERANCE,
    SAVED_ROUTE_LIMITS,
    SEVERITY_POINTS,
    UNMATCHED_FLOOD_FACTOR,
    UNMATCHED_FLOOD_SEVERITY,
)
from .models import (
    Alert,
    DataFreshness,
    DepartureSuggestion,
    HazardSummary,
    HourSuggestion,
    RoadRisk,
    RouteEvaluation,
    RouteOption,
    RouteRequest,
    RunningAssessment,
    RunningRequest,
    SavedRoute,
    SavedRouteCreate,
)
from .ors import OrsAdapter, RouteGeometry, RouteNotFound
from .risk import (
    SEVERITY_LABELS,
    STATUS_LABELS,
    TYPE_LABELS,
    Hazard,
    HazardOnRoute,
    RouteRisk,
    hazards_on_route,
    level_for,
    passage_times,
    precipitation_label,
    rank,
    route_box,
    weather_points,
)

WIB = timedelta(hours=7)


class PlanRequired(Exception):
    """The feature needs the Plus plan."""


class SavedRouteLimit(Exception):
    pass


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def circle_polygon(latitude: float, longitude: float, radius: float, sides: int = 8) -> list[list[float]]:
    south, north, west, east = bounding_box(latitude, longitude, radius)
    dlat, dlon = (north - south) / 2, (east - west) / 2
    ring = [[longitude + dlon * math.cos(2 * math.pi * k / sides), latitude + dlat * math.sin(2 * math.pi * k / sides)]
            for k in range(sides)]
    return ring + [ring[0]]


class RouteService:
    def __init__(self, db_path: Path, ors: OrsAdapter, road_conditions, open_meteo, flood_evidence, plan_provider) -> None:
        self.db_path = db_path
        self.ors = ors
        self.roads = road_conditions
        self.weather = open_meteo
        self.floods = flood_evidence
        self.plans = plan_provider

    # --- hazards --------------------------------------------------------------------------

    def hazards_in_box(self, box: tuple[float, float, float, float], now: datetime) -> list[Hazard]:
        """Active RUAS incidents plus PetaBencana floods that match no flood incident."""
        incidents = self.roads.active_incidents_in_box(*box)
        hazards = [
            Hazard("incident", str(i.id), i.incident_type, i.severity, i.status, SEVERITY_POINTS[i.severity],
                   CONFIDENCE_FACTORS[i.status], i.latitude, i.longitude, i.expires_at)
            for i in incidents
        ]
        floods = [i for i in incidents if i.incident_type == "flood"]
        for report in self.floods.reports_in_box(*box, now - INCIDENT_TTL["flood"], now):
            created = datetime.fromisoformat(report["created_at"])
            matched = any(
                distance_meters(report["latitude"], report["longitude"], f.latitude, f.longitude) <= FLOOD_CORROBORATION_RADIUS_METERS
                and f.last_activity_at is not None
                and abs(created - f.last_activity_at) <= FLOOD_CORROBORATION_WINDOW
                for f in floods
            )
            if not matched:
                hazards.append(Hazard(
                    "petabencana", str(report["pkey"]), "flood", UNMATCHED_FLOOD_SEVERITY, "petabencana",
                    SEVERITY_POINTS[UNMATCHED_FLOOD_SEVERITY], UNMATCHED_FLOOD_FACTOR,
                    report["latitude"], report["longitude"], created + INCIDENT_TTL["flood"],
                ))
        return hazards

    def _weather_risk(self, points: list[tuple[float, float, datetime]], fetched: list[datetime]) -> tuple[int, str | None]:
        """Highest weather points along the way, at the hour each point is passed."""
        worst, note, seen = 0, None, set()
        for latitude, longitude, moment in points:
            key = (grid_point(latitude, longitude), moment.replace(minute=0, second=0, microsecond=0))
            if key in seen:
                continue
            seen.add(key)
            try:
                hour, forecast = self.weather.at(latitude, longitude, moment)
            except SourceUnavailable:
                return worst, "Data cuaca tidak tersedia saat ini; risiko cuaca belum dihitung."
            fetched.append(forecast.fetched_at)
            if hour is None:
                note = "Sebagian perjalanan di luar rentang prakiraan cuaca."
                continue
            points_here = weather_points(hour.precipitation_mm, hour.weather_code)
            if points_here > worst:
                worst = points_here
                local = (hour.at + WIB).strftime("%H.%M")
                note = f"Diperkirakan {precipitation_label(points_here)} sekitar pukul {local} WIB."
        return worst, note

    def _freshness(self, now: datetime, fetched: list[datetime]) -> DataFreshness:
        _, floods_success = self.floods.last_fetch()
        return DataFreshness(incidents_evaluated_at=now, weather_fetched_at=min(fetched) if fetched else None,
                             floods_fetched_at=floods_success)

    @staticmethod
    def _summaries(found: list[HazardOnRoute]) -> list[HazardSummary]:
        return [HazardSummary(
            source=item.hazard.source, id=item.hazard.id, incident_type=item.hazard.incident_type,
            severity=item.hazard.severity, status=item.hazard.status, points=item.hazard.points,
            factor=item.hazard.factor, risk=item.hazard.risk, distance_meters=item.distance_meters,
            arrival_at=item.arrival_at,
        ) for item in found]

    @staticmethod
    def _hazard_reasons(found: list[HazardOnRoute]) -> list[str]:
        if not found:
            return ["Tidak ada kejadian aktif di sepanjang jalur."]
        reasons = []
        for item in sorted(found, key=lambda h: -h.hazard.risk):
            h = item.hazard
            label = TYPE_LABELS.get(h.incident_type, h.incident_type)
            if h.source == "petabencana":
                reasons.append(f"Melewati {label} yang dilaporkan di PetaBencana.")
            else:
                severity = SEVERITY_LABELS.get(h.severity, h.severity)
                reasons.append(f"Melewati {label} {severity} ({STATUS_LABELS[h.status]}).")
        return reasons

    # --- routes ---------------------------------------------------------------------------

    def _assess_route(self, route: RouteGeometry, hazards: list[Hazard], depart_at: datetime,
                      fetched: list[datetime]) -> tuple[RouteRisk, bool]:
        risk = RouteRisk()
        risk.hazards = hazards_on_route(route, hazards, depart_at)
        risk.incident_risk = round(sum(item.hazard.risk for item in risk.hazards), 4)
        risk.weather_risk, risk.weather_note = self._weather_risk(passage_times(route, depart_at), fetched)
        closed = any(
            item.hazard.source == "incident" and item.hazard.incident_type == CLOSURE_TYPE
            and item.hazard.severity == CLOSURE_SEVERITY for item in risk.hazards
        )
        return risk, closed

    @staticmethod
    def _avoid(points: list[Hazard], radius: float) -> dict:
        return {"type": "MultiPolygon", "coordinates": [[circle_polygon(p.latitude, p.longitude, radius)] for p in points]}

    @staticmethod
    def _same_route(a: RouteGeometry, b: RouteGeometry) -> bool:
        def close(x: float, y: float) -> bool:
            return abs(x - y) <= SAME_ROUTE_TOLERANCE * max(x, y, 1.0)
        return close(a.distance_meters, b.distance_meters) and close(a.duration_seconds, b.duration_seconds)

    def _option(self, route: RouteGeometry, risk: RouteRisk, closed: bool, depart_at: datetime, detour: bool = False) -> dict:
        reasons = self._hazard_reasons(risk.hazards)
        if risk.weather_note:
            reasons.append(risk.weather_note)
        if closed:
            reasons.append("Melewati jalan yang tertutup hambatan berat; belum ada rute yang menghindarinya.")
        return {
            "eta_seconds": round(route.duration_seconds, 1), "distance_meters": round(route.distance_meters, 1),
            "arrival_at": depart_at + timedelta(seconds=route.duration_seconds),
            "risk_score": risk.score, "risk_level": level_for(risk.score), "incident_risk": risk.incident_risk,
            "weather_risk": risk.weather_risk, "hazards": self._summaries(risk.hazards), "reasons": reasons,
            "passes_closure": closed, "avoids_hazards": detour, "geometry": route.coordinates, "_route": route,
        }

    def _departure_suggestions(self, best: dict, hazards: list[Hazard], depart_at: datetime) -> list[DepartureSuggestion]:
        """Later departures on the same route with a lower risk. ORS travel time does not depend
        on the hour, so only the incidents still active on arrival and the weather change."""
        route, found, offset = best["_route"], [], DEPARTURE_SUGGESTION_STEP
        while offset <= DEPARTURE_SUGGESTION_HORIZON:
            moment = depart_at + offset
            risk, _ = self._assess_route(route, hazards, moment, [])
            if risk.score < best["risk_score"]:
                found.append(DepartureSuggestion(
                    depart_at=moment, arrival_at=moment + timedelta(seconds=route.duration_seconds),
                    risk_score=risk.score, risk_level=level_for(risk.score),
                ))
            offset += DEPARTURE_SUGGESTION_STEP
        found.sort(key=lambda s: (s.risk_score, s.depart_at))
        return found[:DEPARTURE_SUGGESTION_LIMIT]

    def evaluate(self, request: RouteRequest, user_id: UUID | None) -> RouteEvaluation:
        now = datetime.now(UTC)
        depart_at = request.depart_at or now
        if depart_at.tzinfo is None:
            depart_at = depart_at.replace(tzinfo=UTC)
        profile = ORS_PROFILES[request.mode]
        origin = (request.origin.longitude, request.origin.latitude)
        if request.round_trip is not None:
            if user_id is None or self.plans.plan_for(user_id).code != PLAN_PLUS:
                raise PlanRequired("Rute lari melingkar adalah fitur paket Plus.")
            coordinates = [origin]
            round_trip = {"length": request.round_trip.length_meters, "points": 3, "seed": request.round_trip.seed}
            corridor_points = [(request.origin.latitude, request.origin.longitude)]
            corridor_margin = request.round_trip.length_meters / 2 + CORRIDOR_MARGIN_METERS
        else:
            destination = (request.destination.longitude, request.destination.latitude)
            coordinates, round_trip = [origin, destination], None
            corridor_points = [(request.origin.latitude, request.origin.longitude),
                               (request.destination.latitude, request.destination.longitude)]
            corridor_margin = CORRIDOR_MARGIN_METERS

        lats, lons = [p[0] for p in corridor_points], [p[1] for p in corridor_points]
        south, _, west, _ = bounding_box(min(lats), min(lons), corridor_margin)
        _, north, _, east = bounding_box(max(lats), max(lons), corridor_margin)
        hazards = self.hazards_in_box((south, north, west, east), now)

        fetched: list[datetime] = []
        routes = self.ors.directions(profile, coordinates, round_trip=round_trip)
        assessed = [(route, *self._assess_route(route, hazards, depart_at, fetched)) for route in routes]

        avoided = 0
        closures = [h for h in hazards if h.source == "incident" and h.incident_type == CLOSURE_TYPE and h.severity == CLOSURE_SEVERITY]
        if closures and any(closed for _, _, closed in assessed):
            # A high-severity obstacle is a closed road: avoid its area and ask ORS again.
            try:
                rerouted = self.ors.directions(profile, coordinates, avoid_polygons=self._avoid(closures, CLOSURE_AVOID_RADIUS_METERS),
                                               round_trip=round_trip)
                assessed = [(route, *self._assess_route(route, hazards, depart_at, fetched)) for route in rerouted]
                avoided = len(closures)
            except (RouteNotFound, SourceError):
                pass  # keep the original routes; they are flagged as passing a closure

        detours: set[int] = set()
        on_route = {item.hazard.id: item.hazard for _, risk, _ in assessed for item in risk.hazards}
        if round_trip is None and on_route:
            # ORS often returns a single route for short city trips. When the routes pass incidents,
            # ask once more for routes around them, so there is a real alternative to compare.
            try:
                avoid = self._avoid(list(on_route.values()), HAZARD_AVOID_RADIUS_METERS)
                if avoided:  # keep avoiding the closed roads too
                    avoid["coordinates"] += self._avoid(closures, CLOSURE_AVOID_RADIUS_METERS)["coordinates"]
                around = self.ors.directions(profile, coordinates, round_trip=None, avoid_polygons=avoid)
            except (RouteNotFound, SourceError):
                around = []
            for route in around:
                if not any(self._same_route(route, known) for known, _, _ in assessed):
                    detours.add(id(route))
                    assessed.append((route, *self._assess_route(route, hazards, depart_at, fetched)))

        options = rank([self._option(route, risk, closed, depart_at, id(route) in detours) for route, risk, closed in assessed],
                       request.preference)
        if avoided:
            for option in options:
                option["reasons"].append(f"Menghindari {avoided} titik jalan tertutup.")

        suggestions, departure_note = None, None
        if request.round_trip is None:
            if user_id is not None and self.plans.plan_for(user_id).code == PLAN_PLUS:
                suggestions = self._departure_suggestions(options[0], hazards, depart_at)
                if not suggestions:
                    departure_note = "Tidak ada jam berangkat dalam 3 jam berikutnya dengan risiko lebih rendah."
            else:
                departure_note = "Saran jam berangkat tersedia di paket Plus."
        return RouteEvaluation(
            mode=request.mode, preference=request.preference, depart_at=depart_at, avoided_closures=avoided,
            routes=[RouteOption(**{k: v for k, v in option.items() if k not in ("balanced_score", "_route")})
                    for option in options],
            departure_suggestions=suggestions, departure_note=departure_note,
            data_updated_at=self._freshness(now, fetched),
        )

    # --- area risk ------------------------------------------------------------------------

    @staticmethod
    def _area_reasons(found: list[HazardOnRoute]) -> list[str]:
        if not found:
            return ["Tidak ada kejadian aktif di sekitar titik ini."]
        reasons = []
        for item in sorted(found, key=lambda h: h.distance_meters):
            h = item.hazard
            label = TYPE_LABELS.get(h.incident_type, h.incident_type).capitalize()
            distance = f"{round(item.distance_meters / 10) * 10:g} m" if item.distance_meters < 1000 else f"{item.distance_meters / 1000:.1f} km".replace(".", ",")
            if h.source == "petabencana":
                reasons.append(f"{label} dari laporan PetaBencana, {distance} dari titik.")
            else:
                reasons.append(f"{label} {SEVERITY_LABELS.get(h.severity, h.severity)} ({STATUS_LABELS[h.status]}), {distance} dari titik.")
        return reasons

    def road_risk(self, latitude: float, longitude: float, radius: float, at: datetime,
                  until: datetime | None = None, edge_factor: float = 1.0) -> RoadRisk:
        """Risk around a point at a moment: active hazards within the radius that are still
        active then, plus the worst weather between `at` and `until`. With `edge_factor` below 1,
        a hazard counts less the farther it is: fully at the point, `edge_factor` at the edge."""
        now = datetime.now(UTC)
        hazards = self.hazards_in_box(bounding_box(latitude, longitude, radius), now)
        found = []
        for hazard in hazards:
            distance = distance_meters(latitude, longitude, hazard.latitude, hazard.longitude)
            if distance <= radius and (hazard.expires_at is None or hazard.expires_at > at):
                found.append(HazardOnRoute(hazard, round(distance, 1), at))
        fetched: list[datetime] = []
        moments, moment = [at], at
        while until is not None and moment + timedelta(hours=1) <= until:
            moment += timedelta(hours=1)
            moments.append(moment)
        if until is not None and until not in moments:
            moments.append(until)
        weather, note = self._weather_risk([(latitude, longitude, m) for m in moments], fetched)
        def weight(item: HazardOnRoute) -> float:
            share = min(1.0, item.distance_meters / radius) if radius > 0 else 0.0
            return 1.0 - (1.0 - edge_factor) * share

        incident_risk = round(sum(item.hazard.risk * weight(item) for item in found), 4)
        score = round(incident_risk + weather, 4)
        reasons = self._area_reasons(found)
        if note:
            reasons.append(note)
        return RoadRisk(
            latitude=latitude, longitude=longitude, radius_meters=radius, at=at, risk_score=score,
            risk_level=level_for(score), incident_risk=incident_risk, weather_risk=weather,
            hazards=self._summaries(found), reasons=reasons, data_updated_at=self._freshness(now, fetched),
        )

    # --- saved routes and alerts ----------------------------------------------------------

    def saved_route_limit(self, user_id: UUID) -> int:
        return SAVED_ROUTE_LIMITS[self.plans.plan_for(user_id).code]

    def list_saved(self, user_id: UUID) -> list[SavedRoute]:
        with connection_to(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM saved_routes WHERE user_id = ? ORDER BY created_at, id", (str(user_id),)
            ).fetchall()
        return [self._saved(row) for row in rows]

    @staticmethod
    def _saved(row) -> SavedRoute:
        return SavedRoute(
            id=row["id"], name=row["name"], mode=row["mode"], preference=row["preference"], created_at=row["created_at"],
            origin={"latitude": row["origin_latitude"], "longitude": row["origin_longitude"], "label": row["origin_label"]},
            destination={"latitude": row["destination_latitude"], "longitude": row["destination_longitude"],
                         "label": row["destination_label"]},
        )

    def save(self, user_id: UUID, payload: SavedRouteCreate) -> SavedRoute:
        limit = self.saved_route_limit(user_id)
        now = datetime.now(UTC)
        with connection_to(self.db_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            count = connection.execute("SELECT COUNT(*) FROM saved_routes WHERE user_id = ?", (str(user_id),)).fetchone()[0]
            if count >= limit:
                raise SavedRouteLimit(limit)
            route_id = str(uuid4())
            connection.execute(
                "INSERT INTO saved_routes (id, user_id, name, origin_latitude, origin_longitude, origin_label, "
                "destination_latitude, destination_longitude, destination_label, mode, preference, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (route_id, str(user_id), payload.name, payload.origin.latitude, payload.origin.longitude, payload.origin.label,
                 payload.destination.latitude, payload.destination.longitude, payload.destination.label,
                 payload.mode, payload.preference, _stamp(now)),
            )
            row = connection.execute("SELECT * FROM saved_routes WHERE id = ?", (route_id,)).fetchone()
        return self._saved(row)

    def delete_saved(self, user_id: UUID, route_id: UUID) -> bool:
        with connection_to(self.db_path) as connection:
            return connection.execute(
                "DELETE FROM saved_routes WHERE id = ? AND user_id = ?", (str(route_id), str(user_id))
            ).rowcount > 0

    def alerts(self, user_id: UUID) -> list[Alert]:
        """Plus only: saved routes whose best route is currently at Sedang or Tinggi risk."""
        if self.plans.plan_for(user_id).code != PLAN_PLUS:
            raise PlanRequired("Peringatan rute adalah fitur paket Plus.")
        alerts = []
        for saved in self.list_saved(user_id):
            evaluation = self.evaluate(RouteRequest(
                origin=saved.origin, destination=saved.destination, mode=saved.mode, preference=saved.preference,
            ), user_id)
            best = evaluation.routes[0]
            if best.risk_level != "Rendah":
                alerts.append(Alert(saved_route_id=saved.id, name=saved.name, risk_level=best.risk_level,
                                    risk_score=best.risk_score, reasons=best.reasons,
                                    evaluated_at=evaluation.data_updated_at.incidents_evaluated_at))
        return alerts

    # --- running --------------------------------------------------------------------------

    def running(self, payload: RunningRequest, user_id: UUID) -> RunningAssessment:
        start = payload.start_at if payload.start_at.tzinfo else payload.start_at.replace(tzinfo=UTC)
        duration = payload.average_distance_meters / 1000 * payload.pace_minutes_per_km
        radius = round(min(max(payload.average_distance_meters / math.pi, RUNNING_RADIUS_MIN_METERS), RUNNING_RADIUS_MAX_METERS))
        span = timedelta(minutes=duration)
        area = self.road_risk(payload.latitude, payload.longitude, radius, start, start + span, RUNNING_EDGE_FACTOR)

        now = datetime.now(UTC)
        local_day = (start + WIB).date()
        candidates = []
        for hour in range(24):
            moment = datetime(local_day.year, local_day.month, local_day.day, hour, tzinfo=UTC) - WIB
            moment = moment.replace(minute=start.minute)
            if moment == start or moment < now:
                continue
            risk = self.road_risk(payload.latitude, payload.longitude, radius, moment, moment + span, RUNNING_EDGE_FACTOR)
            if risk.risk_score < area.risk_score:
                candidates.append(HourSuggestion(start_at=moment, risk_score=risk.risk_score, risk_level=risk.risk_level))
        candidates.sort(key=lambda s: (s.risk_score, abs((s.start_at - start).total_seconds())))

        loop, note = None, None
        if self.plans.plan_for(user_id).code == PLAN_PLUS:
            try:
                evaluation = self.evaluate(RouteRequest(
                    origin={"latitude": payload.latitude, "longitude": payload.longitude}, mode="foot",
                    preference="safest", depart_at=start, round_trip={"length_meters": payload.average_distance_meters},
                ), user_id)
                loop = evaluation.routes[0]
            except ContractUnavailable:
                note = "Rute lari melingkar belum tersedia karena layanan routing belum dikonfigurasi."
            except (RouteNotFound, SourceError):
                note = "Layanan routing belum dapat membuat rute melingkar saat ini."
        else:
            note = "Rute lari melingkar tersedia di paket Plus."
        return RunningAssessment(start_at=start, duration_minutes=round(duration, 1), radius_meters=radius, area=area,
                                 better_hours=candidates[:3], loop_route=loop, loop_route_note=note)
