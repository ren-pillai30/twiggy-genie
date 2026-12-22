import math
from collections.abc import Mapping

EARTH_RADIUS_KM = 6371.0088


def normalize_city(city: str, aliases: Mapping[str, str] | None = None) -> str:
    cleaned = " ".join(city.split()).title()
    if aliases:
        return aliases.get(cleaned.lower(), cleaned)
    return cleaned


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def distance_between(
    origin: tuple[float | None, float | None], target: tuple[float | None, float | None]
) -> float | None:
    lat1, lng1 = origin
    lat2, lng2 = target
    if lat1 is None or lng1 is None or lat2 is None or lng2 is None:
        return None
    return haversine_km(lat1, lng1, lat2, lng2)


def eta_minutes(
    prep_time_min: int, distance_km: float | None, per_km: float, base_minutes: int
) -> int:
    travel = round((distance_km or 0.0) * per_km + base_minutes)
    return prep_time_min + travel
