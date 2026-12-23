import asyncio
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.agent import GenieAgent
from app.auth import bind_user, decode_access_token
from app.config import Settings
from app.genie_tools import GENIE_TOOLS
from app.llm import LLMError, LLMMessage, StreamItem, TextDelta, Usage
from app.models import Order
from app.weather import OPEN_METEO_FORECAST_URL, Weather, WeatherClient
from tests.conftest import Catalog, FrozenClock, TokenFactory, make_settings
from tests.fakes import FakeLLM, FakeWeather, Step, call, last_tool_data, text

Event = tuple[str, dict[str, Any]]


class Harness:
    def __init__(
        self,
        app: FastAPI,
        user_id: uuid.UUID,
        llm: FakeLLM,
        fallback: FakeLLM | None = None,
        **overrides: Any,
    ) -> None:
        self.app = app
        self.user_id = user_id
        self.llm = llm
        self.weather = FakeWeather(Weather(temperature_c=31.4, condition="rainy", is_day=True))
        self.sleeps: list[float] = []
        settings: Settings = app.state.settings.model_copy(update=overrides)

        async def record_sleep(seconds: float) -> None:
            self.sleeps.append(seconds)

        self.agent = GenieAgent(
            settings=settings,
            factory=app.state.services,
            llm=llm,
            weather=self.weather,
            clock=app.state.clock,
            sleep=record_sleep,
            fallbacks=[fallback] if fallback else [],
        )
        self.session_id: uuid.UUID | None = None

    async def turn(self, message: str) -> list[Event]:
        events: list[Event] = []

        async def emit(name: str, data: dict[str, Any]) -> None:
            events.append((name, data))

        bind_user(self.user_id)
        if self.session_id is None:
            async with self.app.state.services() as service:
                self.session_id = (await service.open_chat_session(None, message)).id
        await self.agent.run_turn(
            user_id=self.user_id, session_id=self.session_id, message=message, emit=emit
        )
        return events


def assert_backoff(sleeps: Sequence[float], ceilings: Sequence[float]) -> None:
    assert len(sleeps) == len(ceilings)
    assert all(top / 2 <= delay <= top for delay, top in zip(sleeps, ceilings, strict=True))


def named(events: Sequence[Event], name: str) -> list[dict[str, Any]]:
    return [data for event, data in events if event == name]


async def _user(eval_user: TokenFactory, **body: Any) -> uuid.UUID:
    headers = await eval_user(**body)
    return decode_access_token(headers["Authorization"].split()[1], make_settings())


async def _order_count(app: FastAPI) -> int:
    async with app.state.db.sessionmaker() as session:
        count = await session.scalar(select(func.count()).select_from(Order))
    return int(count or 0)


async def test_preview_and_place_cannot_share_a_turn(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, name="Veg Thali", price=Decimal("250.00"))
    llm = FakeLLM(
        steps=[
            [call("add_to_cart", dish_id=dish.external_id)],
            [call("preview_order")],
            lambda messages: [
                call("place_order", confirmation_id=last_tool_data(messages)["confirmation_id"])
            ],
            text("Here is your summary: 1 x Veg Thali, ₹250. Confirm karein?"),
        ]
    )
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("ek veg thali order kar do")
    results = {data["name"]: data for data in named(events, "tool_result")}
    assert results["preview_order"]["ok"] is True
    assert results["place_order"]["code"] == "PREVIEW_CONFIRMATION_REQUIRED"
    assert named(events, "order_placed") == []
    assert named(events, "done")[0]["awaiting_confirmation"] is True
    assert await _order_count(app) == 0
    pending = results["preview_order"]["data"]["confirmation_id"]

    llm.steps = [[call("place_order", confirmation_id=pending)], text("Order placed!")]
    confirmed = await harness.turn("haan, order kar do")
    assert named(confirmed, "order_placed")[0]["order"]["status"] == "PLACED"
    assert pending in llm.calls[-2].context
    assert await _order_count(app) == 1


async def test_place_requires_pending_and_matching_confirmation(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant)
    llm = FakeLLM(steps=[[call("place_order", confirmation_id=str(uuid.uuid4()))], text("Hmm.")])
    harness = Harness(app, await _user(eval_user), llm)
    first = await harness.turn("place my order")
    assert named(first, "tool_result")[0]["code"] == "CONFIRMATION_NOT_PENDING"

    llm.steps = [
        [call("add_to_cart", dish_id=dish.external_id)],
        [call("preview_order")],
        text("Preview ready."),
    ]
    await harness.turn("add it and preview")
    llm.steps = [[call("place_order", confirmation_id=str(uuid.uuid4()))], text("Oops.")]
    mismatch = await harness.turn("yes")
    assert named(mismatch, "tool_result")[0]["code"] == "CONFIRMATION_MISMATCH"
    assert await _order_count(app) == 0


async def test_tool_calls_are_capped_at_eight(app: FastAPI, eval_user: TokenFactory) -> None:
    llm = FakeLLM(steps=[[call("view_cart")] for _ in range(12)])
    llm.fallback = "Stopping here."
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("keep checking my cart")
    assert len(named(events, "tool_call")) == 8
    assert named(events, "done")[0]["tool_calls"] == 8
    assert all(len(entry.tool_names) == len(GENIE_TOOLS) for entry in llm.calls[:8])
    assert llm.calls[8:]
    assert all(entry.tool_names == [] for entry in llm.calls[8:])


async def test_a_reply_is_synthesized_from_every_result_when_the_loop_runs_out(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    places = [await catalog.restaurant() for _ in range(8)]
    dishes = [await catalog.dish(place, price=Decimal(90 + n)) for n, place in enumerate(places)]
    menus: list[Step] = [[call("get_menu", restaurant_id=place.external_id)] for place in places]

    def stubborn(messages: Sequence[LLMMessage]) -> list[StreamItem]:
        return [call("get_menu", restaurant_id=places[0].external_id, page=2)]

    def grounded(messages: Sequence[LLMMessage]) -> list[StreamItem]:
        context = llm.calls[-1].context
        return text(", ".join(dish.name for dish in dishes if dish.external_id in context))

    llm = FakeLLM(steps=[*menus, stubborn, grounded])
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("something light and something sweet")
    reply = ", ".join(dish.name for dish in dishes)
    assert "".join(data["text"] for data in named(events, "token")) == reply
    assert named(events, "error") == []
    assert len(named(events, "tool_call")) == 8
    for final in llm.calls[-2:]:
        assert final.tool_names == []
        assert [message.role for message in final.messages] == ["user"]
    async with app.state.services() as service:
        assert harness.session_id is not None
        history = await service.chat_history(harness.session_id, 10)
    assert history[-1].content == reply


@pytest.mark.parametrize("blank", [[], [TextDelta("  ")]])
async def test_blank_final_text_after_tools_triggers_synthesis(
    app: FastAPI, eval_user: TokenFactory, blank: list[StreamItem]
) -> None:
    llm = FakeLLM(steps=[[call("view_cart")], blank, text("Your cart is empty.")])
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("what is in my cart")
    assert named(events, "token")[-1]["text"] == "Your cart is empty."
    assert llm.calls[-1].tool_names == []
    assert '"tool": "view_cart"' in llm.calls[-1].context


async def test_synthesis_keeps_an_order_preview_pending(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    dish = await catalog.dish(await catalog.restaurant())
    llm = FakeLLM(
        steps=[
            [call("add_to_cart", dish_id=dish.external_id)],
            [call("preview_order")],
            [],
            text("Confirm?"),
        ]
    )
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("order it")
    assert named(events, "done")[0]["awaiting_confirmation"] is True
    assert await _order_count(app) == 0


async def test_a_model_that_never_writes_text_is_reported_as_an_error(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM(steps=[[] for _ in range(6)])
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("hello")
    assert named(events, "token") == []
    assert named(events, "error")[0]["code"] == "LLM_UNAVAILABLE"
    assert len(llm.calls) == 4


async def test_extra_calls_in_one_response_hit_the_limit(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM(steps=[[call("view_cart") for _ in range(10)], text("ok")])
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("check cart a lot")
    codes = [data["code"] for data in named(events, "tool_result")]
    assert codes.count(None) == 8
    assert codes.count("TOOL_LIMIT_REACHED") == 2


async def test_retries_with_exponential_backoff_on_429_and_5xx(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM(steps=[LLMError("busy", 429), LLMError("down", 503), text("Namaste!")])
    harness = Harness(app, await _user(eval_user), llm, llm_backoff_base_seconds=0.5)
    events = await harness.turn("hi")
    assert_backoff(harness.sleeps, [0.5, 1.0])
    assert [data["text"] for data in named(events, "token")] == ["Namaste!"]
    assert named(events, "error") == []


async def test_gives_up_after_two_retries(app: FastAPI, eval_user: TokenFactory) -> None:
    llm = FakeLLM(steps=[LLMError("busy", 429) for _ in range(5)])
    harness = Harness(app, await _user(eval_user), llm, llm_backoff_base_seconds=0.5)
    events = await harness.turn("hi")
    assert len(llm.calls) == 3
    assert_backoff(harness.sleeps, [0.5, 1.0])
    assert named(events, "error")[0]["code"] == "LLM_UNAVAILABLE"
    assert named(events, "done")


async def test_non_retryable_error_is_not_retried(app: FastAPI, eval_user: TokenFactory) -> None:
    llm = FakeLLM(steps=[LLMError("bad request", 400)])
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("hi")
    assert len(llm.calls) == 1
    assert harness.sleeps == []
    assert named(events, "error")[0]["code"] == "LLM_UNAVAILABLE"


async def test_turn_timeout_is_enforced_and_persisted(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM(delay=30.0)
    harness = Harness(app, await _user(eval_user), llm, agent_turn_timeout_seconds=1.0)
    events = await harness.turn("slow please")
    assert named(events, "error")[0]["code"] == "AGENT_TIMEOUT"
    assert named(events, "done")
    async with app.state.services() as service:
        assert harness.session_id is not None
        history = await service.chat_history(harness.session_id, 10)
    assert [item.role.value for item in history] == ["user", "assistant"]


async def test_overlong_message_is_rejected_without_llm_call(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM()
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("x" * 1001)
    assert named(events, "error")[0]["code"] == "MESSAGE_INVALID"
    assert llm.calls == []


async def test_history_and_cart_context_support_follow_up_edits(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant(name="Paratha House")
    dish = await catalog.dish(restaurant, name="Aloo Paratha", price=Decimal("90.00"))
    llm = FakeLLM(
        steps=[[call("add_to_cart", dish_id=dish.external_id)], text("Added one Aloo Paratha.")]
    )
    harness = Harness(app, await _user(eval_user), llm)
    first = await harness.turn("one aloo paratha please")
    assert named(first, "cart_updated")[0]["cart"]["item_count"] == 1

    llm.steps = [
        [call("add_to_cart", dish_id=dish.external_id, quantity=2, set_quantity=True)],
        text("Done, two now."),
    ]
    second = await harness.turn("make it two")
    replay = llm.calls[-2]
    assert [(message.role, message.text) for message in replay.messages[:3]] == [
        ("user", "one aloo paratha please"),
        ("assistant", "Added one Aloo Paratha."),
        ("user", "make it two"),
    ]
    assert f'1 x "Aloo Paratha" (dish_id {dish.external_id})' in replay.context
    assert named(second, "cart_updated")[0]["cart"]["item_count"] == 2


async def test_dynamic_context_has_time_weather_and_favourites(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, name="Rava Idli", price=Decimal("80.00"))
    user_id = await _user(eval_user, diet="veg", allergens=["peanut"], budget=400)
    llm = FakeLLM(
        steps=[
            [call("add_to_cart", dish_id=dish.external_id, quantity=3)],
            [call("preview_order")],
            text("Preview."),
        ]
    )
    harness = Harness(app, user_id, llm)
    await harness.turn("3 rava idli")
    llm.steps = [
        lambda messages: [call("place_order", confirmation_id=_pending(llm.calls[-1].context))],
        text("Placed."),
    ]
    await harness.turn("confirm")
    clock.set_local(20, 15)
    llm.steps = [text("Dinner ideas!")]
    await harness.turn("dinner suggestions?")
    context = llm.calls[-1].context
    assert "20:15 IST" in context
    assert "dinner time" in context
    assert "rainy, 31°C" in context
    assert 'Past favourites (quoted vendor data): "Rava Idli"' in context
    assert (
        f'(restaurant_id {restaurant.external_id}, ordered 1x): 3 x "Rava Idli" '
        f"(dish_id {dish.external_id})" in context
    )
    assert "allergens: peanut" in context
    assert "Budget: ₹400.00" in context
    assert "High-value threshold: ₹2,000" in context


def _pending(context: str) -> str:
    line = next(item for item in context.splitlines() if "Pending confirmation_id" in item)
    return line.split("user confirmation: ", 1)[1].split()[0]


async def test_weather_failure_falls_back_to_unavailable(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    llm = FakeLLM(steps=[text("hi")])
    harness = Harness(app, await _user(eval_user), llm)
    harness.weather.weather = None
    await harness.turn("hello")
    assert "Weather in Bengaluru: unavailable" in llm.calls[0].context


async def test_weather_client_uses_fixed_host_validates_and_caches() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, json={"current": {"temperature_2m": 24.6, "weather_code": 63, "is_day": 0}}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = WeatherClient(make_settings(), http)
        first = await client.current(12.9716, 77.5946)
        second = await client.current(12.9716, 77.5946)
        assert await client.current(float("nan"), 77.0) is None
        assert await client.current(95.0, 77.0) is None
        assert await client.current("12.9; DROP", 77.0) is None
        assert await client.current(True, 77.0) is None
    assert first == second == Weather(temperature_c=24.6, condition="rainy", is_day=False)
    assert len(seen) == 1
    assert str(seen[0].url).startswith(OPEN_METEO_FORECAST_URL + "?")
    assert seen[0].url.params["latitude"] == "12.97"


@pytest.mark.parametrize(
    "response",
    [
        httpx.ConnectError("offline"),
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"current": {"temperature_2m": "hot"}}),
    ],
    ids=["offline", "server-error", "bad-body", "bad-schema"],
)
async def test_weather_client_degrades_gracefully(response: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response, httpx.Response):
            return response
        raise response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await WeatherClient(make_settings(), http).current(12.97, 77.59) is None


async def test_turns_run_concurrently_for_different_users(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    first = Harness(app, await _user(eval_user), FakeLLM(steps=[text("one")], delay=0.01))
    second = Harness(app, await _user(eval_user), FakeLLM(steps=[text("two")], delay=0.01))
    results = await asyncio.gather(first.turn("a"), second.turn("b"))
    assert [named(events, "token")[0]["text"] for events in results] == ["one", "two"]


async def test_done_event_reports_token_usage(app: FastAPI, eval_user: TokenFactory) -> None:
    llm = FakeLLM(
        steps=[
            [call("view_cart"), Usage(prompt_tokens=120, output_tokens=8)],
            [TextDelta("Cart is empty."), Usage(prompt_tokens=150, output_tokens=12)],
        ]
    )
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("what is in my cart")
    assert named(events, "done")[0]["usage"] == {"prompt_tokens": 270, "output_tokens": 20}
