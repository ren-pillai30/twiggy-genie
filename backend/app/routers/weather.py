from fastapi import APIRouter, Request

from app.deps import AUTHENTICATED
from app.schemas import CurrentWeather, WeatherResponse

router = APIRouter(prefix="/api/weather", tags=["weather"], dependencies=AUTHENTICATED)


@router.get("", response_model=WeatherResponse)
async def current_weather(request: Request) -> WeatherResponse:
    state = request.app.state
    async with state.services() as service:
        profile = await service.agent_profile()
    weather = await state.weather.current(profile.lat, profile.lng)
    return WeatherResponse(
        city=profile.city,
        weather=None
        if weather is None
        else CurrentWeather(
            temperature_c=weather.temperature_c,
            condition=weather.condition,
            mood=weather.mood,
        ),
    )
