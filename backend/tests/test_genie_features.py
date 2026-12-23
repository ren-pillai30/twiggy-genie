import re
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.genie_tools import FEATURE_TOOLS, GENIE_TOOLS
from app.llm import LLMMessage, StreamItem
from app.schemas import ToolResult
from app.tools import CORE_TOOLS, ToolRunner
from tests.conftest import Catalog, FrozenClock, TokenFactory
from tests.fakes import FakeLLM, call, last_tool_data, text
from tests.test_agent import Harness, _user, named
from tests.test_mcp_flow import CORE_TOOL_NAMES, rpc

SPECS = {spec.name: spec for spec in GENIE_TOOLS}


async def _run(app: FastAPI, user_id: uuid.UUID, tool: str, **args: Any) -> ToolResult[Any]:
    return await ToolRunner(app.state.services).run(SPECS[tool], args, user_id=user_id)


async def _data(app: FastAPI, user_id: uuid.UUID, tool: str, **args: Any) -> dict[str, Any]:
    result = await _run(app, user_id, tool, **args)
    assert result.ok, result.message
    data: dict[str, Any] = result.model_dump(mode="json")["data"]
    return data


async def _order(app: FastAPI, clock: FrozenClock, user_id: uuid.UUID, *dish_ids: str) -> str:
    for dish_id in dish_ids:
        await _data(app, user_id, "add_to_cart", dish_id=dish_id)
    preview = await _data(app, user_id, "preview_order")
    placed = await _data(app, user_id, "place_order", confirmation_id=preview["confirmation_id"])
    clock.advance(seconds=1)
    return str(placed["order_id"])


async def test_mcp_exposes_only_the_original_tools(
    client: AsyncClient, eval_user: TokenFactory
) -> None:
    listed = await rpc(client, await eval_user(), "tools/list")
    assert {tool["name"] for tool in listed["tools"]} == CORE_TOOL_NAMES
    assert {spec.name for spec in CORE_TOOLS} == CORE_TOOL_NAMES
    assert not CORE_TOOL_NAMES & {spec.name for spec in FEATURE_TOOLS}
    refused = await rpc(
        client,
        await eval_user(),
        "tools/call",
        {"name": "add_favorite", "arguments": {"restaurant_id": "R001"}},
    )
    assert refused["isError"] is True


async def test_marking_this_restaurant_uses_the_one_in_focus(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    await catalog.dish(place)
    other = await catalog.restaurant()
    await catalog.dish(other)

    def mark(_: Sequence[LLMMessage]) -> list[StreamItem]:
        focus = re.search(r"Restaurant in focus.*\((\S+)\)$", llm.calls[-1].context, re.M)
        assert focus is not None
        return [call("add_favorite", restaurant_id=focus.group(1))]

    llm = FakeLLM(steps=[[call("get_menu", restaurant_id=place.external_id)], text("Menu.")])
    user_id = await _user(eval_user)
    harness = Harness(app, user_id, llm)
    await harness.turn("show me the menu")
    clock.advance(seconds=1)
    llm.steps = [mark, text("Saved.")]
    events = await harness.turn("can you mark this restaurant as my favourite?")
    assert [data["name"] for data in named(events, "tool_call")] == ["add_favorite"]
    assert named(events, "tool_result")[0]["data"] == {
        "restaurant_id": place.external_id,
        "is_favorite": True,
    }
    saved = await _data(app, user_id, "list_favorites")
    assert [row["restaurant_id"] for row in saved["favorites"]] == [place.external_id]


async def test_the_context_names_the_cart_restaurant(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    user_id = await _user(eval_user)
    await _data(app, user_id, "add_to_cart", dish_id=(await catalog.dish(place)).external_id)
    llm = FakeLLM()
    await Harness(app, user_id, llm).turn("save this place")
    assert f"(restaurant_id {place.external_id})" in llm.calls[0].context
    assert "Restaurant in focus in this chat (quoted vendor data): none" in llm.calls[0].context


async def test_favorites_are_per_user_and_reject_unknown_ids(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    owner, stranger = await _user(eval_user), await _user(eval_user)
    await _data(app, owner, "add_favorite", restaurant_id=place.external_id)
    assert (await _data(app, stranger, "list_favorites"))["favorites"] == []
    await _data(app, stranger, "remove_favorite", restaurant_id=place.external_id)
    assert len((await _data(app, owner, "list_favorites"))["favorites"]) == 1
    for tool in ("add_favorite", "remove_favorite"):
        assert (await _run(app, owner, tool, restaurant_id="R999999")).code == "NOT_FOUND"
        assert (await _run(app, owner, tool, restaurant_id="../x")).code == "VALIDATION_ERROR"


async def test_favorites_are_read_again_after_a_change_in_the_same_turn(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    llm = FakeLLM(
        steps=[
            [call("list_favorites")],
            [call("add_favorite", restaurant_id=place.external_id)],
            [call("list_favorites")],
        ]
    )
    events = await Harness(app, await _user(eval_user), llm).turn("save it and list them")
    lists = [r["data"] for r in named(events, "tool_result") if r["name"] == "list_favorites"]
    assert [len(data["favorites"]) for data in lists] == [0, 1]


async def test_delivery_note_reaches_the_preview_and_the_order_once(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    dish = await catalog.dish(await catalog.restaurant())
    user_id = await _user(eval_user)
    llm = FakeLLM(
        steps=[[call("set_delivery_instructions", note="  Leave it   at the gate ")], text("Ok.")]
    )
    harness = Harness(app, user_id, llm)
    await harness.turn("ask them to leave it at the gate")
    clock.advance(seconds=1)

    llm.steps = [
        [call("add_to_cart", dish_id=dish.external_id)],
        [call("preview_order")],
        text("Confirm?"),
    ]
    shown = await harness.turn("order that dish")
    assert '"Leave it at the gate"' in llm.calls[-1].context
    preview = named(shown, "tool_result")[-1]["data"]
    assert preview["delivery_instructions"] == "Leave it at the gate"
    clock.advance(seconds=1)

    llm.steps = [[call("place_order", confirmation_id=preview["confirmation_id"])], text("Done.")]
    placed = await harness.turn("yes")
    order = named(placed, "order_placed")[0]["order"]
    assert order["delivery_instructions"] == "Leave it at the gate"
    clock.advance(seconds=1)

    llm.steps = [text("Hi.")]
    await harness.turn("hello")
    assert "Delivery instructions for the next order: none" in llm.calls[-1].context


async def test_delivery_note_is_dropped_after_checkout_outside_the_chat(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    dish = await catalog.dish(await catalog.restaurant())
    user_id = await _user(eval_user)
    llm = FakeLLM(steps=[[call("set_delivery_instructions", note="Ring twice")], text("Ok.")])
    harness = Harness(app, user_id, llm)
    await harness.turn("tell them to ring twice")
    clock.advance(seconds=1)
    await _order(app, clock, await _user(eval_user), dish.external_id)
    await harness.turn("hello")
    assert '"Ring twice"' in llm.calls[-1].context
    clock.advance(seconds=1)
    await _order(app, clock, user_id, dish.external_id)
    await harness.turn("hello")
    assert "Ring twice" not in llm.calls[-1].context


async def test_delivery_note_length_is_bounded_and_can_be_cleared(
    app: FastAPI, eval_user: TokenFactory
) -> None:
    user_id = await _user(eval_user)
    tool = "set_delivery_instructions"
    assert (await _run(app, user_id, tool, note="x" * 201)).code == "VALIDATION_ERROR"
    kept = await _data(app, user_id, tool, note=f"  {'x' * 200}  ")
    assert kept["delivery_instructions"] == "x" * 200
    assert (await _data(app, user_id, tool, note="  "))["delivery_instructions"] is None


async def test_reorder_accepts_ids_and_names_but_never_another_users_order(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant(name="Corner House")
    dish = await catalog.dish(place)
    owner, stranger = await _user(eval_user), await _user(eval_user)
    order_id = await _order(app, clock, owner, dish.external_id)
    for reference in (order_id, place.external_id, "corner house", "corner", None):
        await _data(app, owner, "clear_cart")
        again = await _data(app, owner, "reorder_past_order", order_id_or_restaurant=reference)
        assert [line["dish_id"] for line in again["cart"]["items"]] == [dish.external_id]
        refused = await _run(app, stranger, "reorder_past_order", order_id_or_restaurant=reference)
        assert refused.code == "NOT_FOUND"


async def test_reorder_asks_when_a_name_matches_several_restaurants(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    user_id = await _user(eval_user)
    for name in ("Corner House", "Corner Plate"):
        dish = await catalog.dish(await catalog.restaurant(name=name))
        await _order(app, clock, user_id, dish.external_id)
    result = await _run(app, user_id, "reorder_past_order", order_id_or_restaurant="corner")
    assert result.code == "VALIDATION_ERROR"
    assert result.details is not None
    assert len(result.details["matches"]) == 2


async def test_reorder_reports_skips_conflicts_and_closed_restaurants(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    kept, gone = await catalog.dish(place), await catalog.dish(place)
    other = await catalog.dish(await catalog.restaurant())
    user_id = await _user(eval_user)
    order_id = await _order(app, clock, user_id, kept.external_id, gone.external_id)
    async with app.state.db.sessionmaker() as session:
        row = await session.get(type(gone), gone.id)
        row.is_available = False
        await session.commit()
    await _data(app, user_id, "add_to_cart", dish_id=other.external_id)

    reorder = {"order_id_or_restaurant": order_id}
    conflict = await _run(app, user_id, "reorder_past_order", **reorder)
    assert conflict.code == "RESTAURANT_CONFLICT"
    llm = FakeLLM(steps=[[call("reorder_past_order", **reorder, replace_cart=True)]])
    events = await Harness(app, user_id, llm).turn("yes, replace my cart")
    cart = named(events, "cart_updated")[0]["cart"]
    assert [line["dish_id"] for line in cart["items"]] == [kept.external_id]
    skipped = named(events, "tool_result")[0]["data"]["skipped"]
    assert [(row["dish_id"], row["code"]) for row in skipped] == [
        (gone.external_id, "DISH_UNAVAILABLE")
    ]
    clock.set_local(3)
    closed = await _run(app, user_id, "reorder_past_order", **reorder)
    assert closed.code == "RESTAURANT_CLOSED"


async def test_combos_respect_diet_allergens_and_budget(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    await catalog.dish(place, name="Veg Thali", price=Decimal("180"))
    await catalog.dish(place, name="Butter Naan", price=Decimal("40"))
    await catalog.dish(place, name="Chicken Curry", price=Decimal("150"), diet_type="nonveg")
    await catalog.dish(place, name="Peanut Rice", price=Decimal("90"), allergens=["peanut"])
    user_id = await _user(eval_user, diet="veg", allergens=["peanut"], city=place.city)
    found = await _data(app, user_id, "build_budget_combo", budget=300, people=1)
    names = {line["name"] for combo in found["combos"] for line in combo["items"]}
    assert names == {"Veg Thali", "Butter Naan"}
    assert all(Decimal(str(combo["total_amount"])) <= 300 for combo in found["combos"])
    assert (await _data(app, user_id, "build_budget_combo", budget=50, people=1))["combos"] == []
    assert (await _run(app, user_id, "build_budget_combo", budget=0)).code == "VALIDATION_ERROR"
    clock.set_local(3)
    assert (await _data(app, user_id, "build_budget_combo", budget=300))["combos"] == []


@pytest.mark.parametrize("allergens", [[], ["peanut"]])
async def test_safe_swap_filters_for_the_user_and_leaves_the_cart_alone(
    app: FastAPI,
    catalog: Catalog,
    clock: FrozenClock,
    eval_user: TokenFactory,
    allergens: list[str],
) -> None:
    place = await catalog.restaurant()
    current = await catalog.dish(place, name="Paneer Curry", price=Decimal("300"))
    nutty = await catalog.dish(
        place, name="Paneer Peanut Curry", price=Decimal("100"), allergens=["peanut"]
    )
    plain = await catalog.dish(place, name="Paneer Bhurji", price=Decimal("200"))
    await catalog.dish(place, name="Paneer Chicken Curry", price=Decimal("90"), diet_type="nonveg")
    user_id = await _user(eval_user, diet="veg", allergens=allergens)
    await _data(app, user_id, "add_to_cart", dish_id=current.external_id)
    ask = {"dish_id": current.external_id, "preference": "cheaper"}
    found = await _data(app, user_id, "find_safe_swap", **ask)
    assert found["alternative"]["dish_id"] == (plain if allergens else nutty).external_id
    cart = await _data(app, user_id, "view_cart")
    assert [line["dish_id"] for line in cart["items"]] == [current.external_id]
    missing = await _run(app, user_id, "find_safe_swap", dish_id="D999999", preference="veg")
    assert missing.code == "NOT_FOUND"
    clock.set_local(3)
    assert (await _run(app, user_id, "find_safe_swap", **ask)).code == "RESTAURANT_CLOSED"


async def test_safety_shield_counts_follow_each_users_own_profile(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    await catalog.dish(place, name="Veg Thali")
    await catalog.dish(place, name="Peanut Rice", allergens=["peanut"])
    careful = await _user(eval_user, diet="veg", allergens=["peanut"], city=place.city)
    relaxed = await _user(eval_user, diet="nonveg", allergens=[], city=place.city)
    assert (await _data(app, careful, "get_safety_shield_stats"))["blocked_count"] == 1
    assert (await _data(app, relaxed, "get_safety_shield_stats"))["blocked_count"] == 0


async def test_combo_ids_stay_available_for_the_next_message(
    app: FastAPI, catalog: Catalog, clock: FrozenClock, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    main = await catalog.dish(place, name="Veg Thali", price=Decimal("180"))
    await catalog.dish(place, name="Butter Naan", price=Decimal("40"))
    llm = FakeLLM(steps=[[call("build_budget_combo", budget=300, people=1)]])
    harness = Harness(app, await _user(eval_user, city=place.city), llm)
    await harness.turn("dinner under 300")
    assert last_tool_data(llm.calls[-1].messages)["combos"]
    clock.advance(seconds=1)
    await harness.turn("add that one")
    assert f"({main.external_id})" in llm.calls[-1].context
