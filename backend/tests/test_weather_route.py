import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.enums import WeatherMood
from app.weather import Weather
from tests.conftest import TEST_CITY, Catalog, TokenFactory
from tests.fakes import FakeWeather


@pytest.mark.parametrize(
    ("condition", "temperature", "mood"),
    [
        ("thunderstorm", 35.0, WeatherMood.RAINY),
        ("clear", 32.0, WeatherMood.HOT),
        ("foggy", 18.0, WeatherMood.COLD),
        ("clear", 25.0, WeatherMood.PLEASANT),
    ],
)
def test_weather_mood(condition: str, temperature: float, mood: WeatherMood) -> None:
    assert Weather(temperature, condition, True).mood is mood


async def test_weather_uses_only_the_profile_city(
    app: FastAPI, client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    await catalog.restaurant()
    fake = FakeWeather(Weather(24.4, "rainy", True))
    app.state.weather = fake
    response = await client.get(
        "/api/weather", params={"lat": 1, "lng": 2}, headers=await eval_user()
    )
    assert response.json() == {
        "city": TEST_CITY,
        "weather": {"temperature_c": 24.4, "condition": "rainy", "mood": "rainy"},
    }
    assert fake.requests == [(12.9716, 77.5946)]


async def test_weather_degrades_to_null(
    app: FastAPI, client: AsyncClient, eval_user: TokenFactory
) -> None:
    app.state.weather = FakeWeather(None)
    response = await client.get("/api/weather", headers=await eval_user())
    assert response.status_code == 200
    assert response.json() == {"city": TEST_CITY, "weather": None}


async def test_weather_requires_a_token(client: AsyncClient) -> None:
    assert (await client.get("/api/weather")).status_code == 401
