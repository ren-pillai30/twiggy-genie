from decimal import Decimal

from fastapi import FastAPI
from httpx import AsyncClient

from app.llm import LLMMessage
from tests.conftest import Catalog, FrozenClock, TokenFactory
from tests.fakes import FakeLLM, call, last_tool_data, text
from tests.test_agent import Harness, _order_count, _user, named


async def _previewed(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> tuple[Harness, str, str]:
    dish = await catalog.dish(await catalog.restaurant(), price=Decimal("150.00"))
    llm = FakeLLM(
        steps=[
            [call("add_to_cart", dish_id=dish.external_id)],
            [call("preview_order")],
            text("Confirm?"),
        ]
    )
    harness = Harness(app, await _user(eval_user), llm)
    events = await harness.turn("one plain rice")
    preview = named(events, "tool_result")[-1]["data"]
    return harness, preview["confirmation_id"], dish.external_id


async def test_a_confirmed_preview_is_placed_instead_of_previewed_again(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, pending, _ = await _previewed(app, catalog, eval_user)

    def place(messages: list[LLMMessage]) -> list[object]:
        rejection = messages[-1].tool_result
        assert rejection
        assert rejection["code"] == "ALREADY_CONFIRMED"
        assert pending in rejection["message"]
        return [call("place_order", confirmation_id=pending)]

    harness.llm.steps = [[call("preview_order")], place, text("Placed.")]  # type: ignore[list-item]
    events = await harness.turn("yes")
    assert f"{pending} (still valid, and the user's latest message confirms it" in (
        harness.llm.calls[-1].context
    )
    assert named(events, "order_placed")
    assert await _order_count(app) == 1


async def test_a_change_with_the_confirmation_still_needs_a_new_preview(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, pending, dish_id = await _previewed(app, catalog, eval_user)
    harness.llm.steps = [
        [call("add_to_cart", dish_id=dish_id, quantity=2, set_quantity=True)],
        [call("preview_order")],
        lambda messages: [
            call("place_order", confirmation_id=last_tool_data(messages)["confirmation_id"])
        ],
        text("Confirm?"),
    ]
    results = named(await harness.turn("yes"), "tool_result")
    assert results[1]["ok"] is True
    assert results[1]["data"]["confirmation_id"] != pending
    assert results[2]["code"] == "PREVIEW_CONFIRMATION_REQUIRED"
    assert await _order_count(app) == 0


async def test_an_expired_preview_is_not_offered_for_placing(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    harness, pending, _ = await _previewed(app, catalog, eval_user)
    clock.advance(seconds=301)
    harness.llm.steps = [[call("preview_order")], text("Confirm again?")]
    events = await harness.turn("yes")
    assert pending not in harness.llm.calls[-1].context
    assert "preview again" in harness.llm.calls[-1].context
    assert named(events, "tool_result")[0]["ok"] is True
    assert await _order_count(app) == 0


async def test_without_a_yes_the_preview_can_be_shown_again(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, pending, _ = await _previewed(app, catalog, eval_user)
    harness.llm.steps = [[call("preview_order")], text("Here it is.")]
    events = await harness.turn("show me the bill")
    assert f"{pending} (still valid)" in harness.llm.calls[-1].context
    assert named(events, "tool_result")[0]["ok"] is True


async def test_a_slow_dish_does_not_hide_a_fast_one(
    app: FastAPI, client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    kitchen = await catalog.restaurant(avg_prep_time_min=None)
    fast = await catalog.dish(kitchen, prep_time_min=10, spice_level=4)
    await catalog.dish(kitchen, prep_time_min=50, spice_level=4)
    only_slow = await catalog.restaurant(avg_prep_time_min=None)
    await catalog.dish(only_slow, prep_time_min=50)
    headers = await eval_user()
    found = await client.get("/api/restaurants", params={"max_eta_minutes": 30}, headers=headers)
    [row] = found.json()["restaurants"]
    assert row["id"] == kitchen.external_id
    llm = FakeLLM(
        steps=[
            [call("get_menu", restaurant_id=kitchen.external_id, max_eta_minutes=30)],
            [call("add_to_cart", dish_id=fast.external_id)],
            [call("preview_order")],
            text("Confirm?"),
        ]
    )
    results = named(
        await Harness(app, await _user(eval_user), llm).turn("something quick"), "tool_result"
    )
    [dish] = results[0]["data"]["dishes"]
    assert dish["id"] == fast.external_id
    assert dish["eta_minutes"] == results[2]["data"]["eta_minutes"] == row["eta_minutes"]


async def test_menu_filters_narrow_the_dishes_for_the_model(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    kitchen = await catalog.restaurant()
    wanted = await catalog.dish(kitchen, name="Lemon Rice", price=Decimal("90.00"), spice_level=3)
    await catalog.dish(kitchen, name="Lemon Rice Large", price=Decimal("190.00"), spice_level=3)
    await catalog.dish(kitchen, name="Lemon Rice Mild", price=Decimal("90.00"), spice_level=None)
    await catalog.dish(kitchen, name="Curd Rice", price=Decimal("90.00"), spice_level=3)
    filters = {"query": "lemon", "max_price": 100, "min_spice_level": 2}
    llm = FakeLLM([[call("get_menu", restaurant_id=kitchen.external_id, **filters)], text("ok")])
    [result] = named(
        await Harness(app, await _user(eval_user), llm).turn("spicy lemon rice"), "tool_result"
    )
    assert [dish["id"] for dish in result["data"]["dishes"]] == [wanted.external_id]
    assert result["data"]["total"] == 1


async def test_new_delivery_instructions_allow_a_new_preview(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, pending, _ = await _previewed(app, catalog, eval_user)
    harness.llm.steps = [
        [call("set_delivery_instructions", note="Ring the bell")],
        [call("preview_order")],
        text("Confirm?"),
    ]
    results = named(await harness.turn("yes"), "tool_result")
    assert results[1]["ok"] is True
    assert results[1]["data"]["confirmation_id"] != pending
    assert await _order_count(app) == 0
