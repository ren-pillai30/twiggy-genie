from fastapi import FastAPI

from app.auth import bind_user
from app.genie_tools import GENIE_TOOLS, MENU, GenieMenuInput
from app.prompts import system_prompt
from tests.conftest import Catalog, TokenFactory
from tests.fakes import FakeLLM, call, last_tool_data, text
from tests.test_agent import Harness, _user, named

CART_TOOLS = {spec.name for spec in GENIE_TOOLS if spec.mutates_cart}


async def _cart_ids(app: FastAPI, harness: Harness) -> list[str]:
    bind_user(harness.user_id)
    async with app.state.services() as service:
        return [line.dish_id for line in (await service.view_cart()).items]


async def test_a_missing_jain_dish_leaves_the_cart_alone_until_the_user_accepts(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    current = await catalog.dish(await catalog.restaurant(), name="Curd Rice")
    kitchen = await catalog.restaurant()
    regular = await catalog.dish(kitchen, name="Veg Biryani", is_jain=False)
    llm = FakeLLM([[call("add_to_cart", dish_id=current.external_id)], text("Added.")])
    harness = Harness(app, await _user(eval_user, diet="veg"), llm)
    await harness.turn("add curd rice")

    def report(messages: object) -> list[object]:
        assert last_tool_data(messages)["restaurants"] == []  # type: ignore[arg-type]
        return text("No Jain biryani found. Veg Biryani is veg, but not Jain. Want it?")  # type: ignore[return-value]

    llm.steps = [
        [call("search_restaurants", query="biryani", diet="jain", open_now=True)],
        report,  # type: ignore[list-item]
    ]
    events = await harness.turn("replace my cart with a jain biryani")
    assert "never put a substitute in the cart" in llm.calls[-1].system
    assert {"add_to_cart", "clear_cart"} <= CART_TOOLS
    assert not CART_TOOLS & {event["name"] for event in named(events, "tool_call")}
    assert not named(events, "cart_updated")
    assert await _cart_ids(app, harness) == [current.external_id]

    llm.steps = [
        [call("add_to_cart", dish_id=regular.external_id, replace_cart=True)],
        text("Replaced."),
    ]
    events = await harness.turn("yes, that one is fine")
    assert [event["name"] for event in named(events, "tool_call")] == ["add_to_cart"]
    assert await _cart_ids(app, harness) == [regular.external_id]


async def test_the_menu_rejects_diet_and_the_prompt_lists_what_it_accepts(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    kitchen = await catalog.restaurant()
    llm = FakeLLM(
        [[call(MENU, restaurant_id=kitchen.external_id, diet="jain")], text("Checking again.")]
    )
    [result] = named(
        await Harness(app, await _user(eval_user), llm).turn("jain menu"), "tool_result"
    )
    assert result["code"] == "VALIDATION_ERROR"
    [rule] = [
        line
        for line in system_prompt().splitlines()
        if "get_menu has no open_now or diet argument" in line
    ]
    assert all(name in rule for name in GenieMenuInput.model_fields)
    assert "diet" not in GenieMenuInput.model_fields
