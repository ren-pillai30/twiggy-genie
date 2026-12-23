import math
import time
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.enums import WeatherMood

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CURRENT_FIELDS = "temperature_2m,weather_code,is_day"

WEATHER_CODES: tuple[tuple[range, str], ...] = (
    (range(0, 1), "clear"),
    (range(1, 4), "partly cloudy"),
    (range(45, 49), "foggy"),
    (range(51, 58), "drizzle"),
    (range(61, 68), "rainy"),
    (range(71, 78), "snowy"),
    (range(80, 83), "rain showers"),
    (range(95, 100), "thunderstorm"),
)

WET_CONDITIONS = frozenset({"drizzle", "rainy", "rain showers", "thunderstorm"})
HOT_FROM_C = 32.0
COLD_UP_TO_C = 18.0


class _Current(BaseModel):
    temperature_2m: float
    weather_code: int
    is_day: int


class _Forecast(BaseModel):
    current: _Current


@dataclass(frozen=True)
class Weather:
    temperature_c: float
    condition: str
    is_day: bool

    def describe(self) -> str:
        return f"{self.condition}, {self.temperature_c:.0f}°C"

    @property
    def mood(self) -> WeatherMood:
        if self.condition in WET_CONDITIONS:
            return WeatherMood.RAINY
        if self.temperature_c >= HOT_FROM_C:
            return WeatherMood.HOT
        if self.temperature_c <= COLD_UP_TO_C:
            return WeatherMood.COLD
        return WeatherMood.PLEASANT


def describe_code(code: int) -> str:
    return next((label for codes, label in WEATHER_CODES if code in codes), "mixed")


def valid_coordinates(lat: object, lng: object) -> tuple[float, float] | None:
    if isinstance(lat, bool) or isinstance(lng, bool):
        return None
    if not isinstance(lat, int | float) or not isinstance(lng, int | float):
        return None
    lat_f, lng_f = float(lat), float(lng)
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        return None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0):
        return None
    return round(lat_f, 2), round(lng_f, 2)


class WeatherClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self.http = http or httpx.AsyncClient(
            timeout=settings.weather_timeout_seconds, follow_redirects=False
        )
        self._cache: dict[tuple[float, float], tuple[float, Weather]] = {}

    async def current(self, lat: object, lng: object) -> Weather | None:
        coordinates = valid_coordinates(lat, lng)
        if coordinates is None:
            return None
        cached = self._cache.get(coordinates)
        if cached and time.monotonic() - cached[0] < self.settings.weather_cache_seconds:
            return cached[1]
        try:
            response = await self.http.get(
                OPEN_METEO_FORECAST_URL,
                params={
                    "latitude": f"{coordinates[0]:.2f}",
                    "longitude": f"{coordinates[1]:.2f}",
                    "current": CURRENT_FIELDS,
                },
                timeout=self.settings.weather_timeout_seconds,
            )
            response.raise_for_status()
            current = _Forecast.model_validate_json(response.content).current
        except (httpx.HTTPError, ValidationError, ValueError):
            return None
        weather = Weather(
            temperature_c=current.temperature_2m,
            condition=describe_code(current.weather_code),
            is_day=bool(current.is_day),
        )
        self._cache[coordinates] = (time.monotonic(), weather)
        return weather

    async def close(self) -> None:
        await self.http.aclose()
