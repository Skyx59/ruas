from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_METERS = 6_371_008.8
METERS_PER_DEGREE_LATITUDE = 111_320.0


def distance_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (haversine) distance."""
    phi1, phi2 = radians(lat1), radians(lat2)
    dphi, dlambda = phi2 - phi1, radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_METERS * asin(min(1.0, sqrt(a)))


def bounding_box(latitude: float, longitude: float, radius_meters: float) -> tuple[float, float, float, float]:
    """A lat/lon box that contains the circle, used as an indexed pre-filter before the exact
    distance check. Slightly generous so rounding never drops a point inside the circle."""
    margin = radius_meters * 1.01
    dlat = margin / METERS_PER_DEGREE_LATITUDE
    cos_lat = max(cos(radians(latitude)), 1e-6)
    dlon = min(180.0, margin / (METERS_PER_DEGREE_LATITUDE * cos_lat))
    return latitude - dlat, latitude + dlat, longitude - dlon, longitude + dlon
