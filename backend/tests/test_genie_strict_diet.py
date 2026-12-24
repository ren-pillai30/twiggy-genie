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


async def test_a_jain_dish_is_found_before_the_cart_is_replaced(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    current = await catalog.dish(await catalog.restaurant(), name="Curd Rice")
    kitchen = await catalog.restaurant()
    await catalog.dish(kitchen, name="Veg Thali", is_jain=False)
    jain = await catalog.dish(kitchen, name="Idli Sambar", is_jain=True)
    llm = FakeLLM([[call("add_to_cart", dish_id=current.external_id)], text("Added.")])
    harness = Harness(app, await _user(eval_user, diet="veg"), llm)
    await harness.turn("add curd rice")

    def pick(messages: object) -> list[object]:
        dishes = last_tool_data(messages)["dishes"]  # type: ignore[arg-type]
        [match] = [dish["id"] for dish in dishes if dish["jain"]]
        return [call("add_to_cart", dish_id=match, replace_cart=True)]

    llm.steps = [
        [call("search_restaurants", query="jain", open_now=True)],
        [call("search_restaurants", diet="jain", open_now=True)],
        [call(MENU, restaurant_id=kitchen.external_id)],
        pick,  # type: ignore[list-item]
        text("Replaced with Idli Sambar, which is Jain."),
    ]
    events = await harness.turn("jain food please, clear out whatever is in my cart")
    results = named(events, "tool_result")
    assert results[0]["data"]["restaurants"] == []
    assert [row["id"] for row in results[1]["data"]["restaurants"]] == [kitchen.external_id]
    assert "clear_cart" not in {event["name"] for event in named(events, "tool_call")}
    assert await _cart_ids(app, harness) == [jain.external_id]


async def test_replacing_within_one_restaurant_removes_the_old_dish_in_one_call(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    kitchen = await catalog.restaurant()
    old = await catalog.dish(kitchen, name="Curd Rice")
    new = await catalog.dish(kitchen, name="Lemon Rice", is_jain=True)
    side = await catalog.dish(kitchen, name="Papad")
    llm = FakeLLM([[call("add_to_cart", dish_id=old.external_id)], text("Added.")])
    harness = Harness(app, await _user(eval_user, diet="veg"), llm)
    await harness.turn("add curd rice")
    replacing = {"replace_cart": True, "set_quantity": True}
    llm.steps = [
        [call("add_to_cart", dish_id=new.external_id, **replacing)],
        [call("add_to_cart", dish_id=side.external_id, **replacing)],
        text("Replaced."),
    ]
    events = await harness.turn("clear out my cart and get me a jain lemon rice and papad")
    assert await _cart_ids(app, harness) == [new.external_id, side.external_id]
    first = named(events, "tool_result")[0]["data"]
    assert [item["dish_id"] for item in first["items"]] == [new.external_id]


async def test_changing_a_quantity_or_adding_never_removes_other_dishes(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    kitchen = await catalog.restaurant()
    dishes = [await catalog.dish(kitchen, name=name) for name in ("Curd Rice", "Lemon Rice")]
    first, second = (dish.external_id for dish in dishes)
    llm = FakeLLM([[call("add_to_cart", dish_id=first)], text("Added.")])
    harness = Harness(app, await _user(eval_user, diet="veg"), llm)
    await harness.turn("add curd rice")
    for flags in ({"replace_cart": True}, {"set_quantity": True}):
        llm.steps = [[call("add_to_cart", dish_id=second, quantity=2, **flags)], text("Done.")]
        await harness.turn("two lemon rice as well")
        assert await _cart_ids(app, harness) == [first, second]


def test_the_prompt_checks_menus_and_searches_before_clearing() -> None:
    prompt = system_prompt()
    assert 'search with diet="jain"' in prompt
    assert "Before saying that no dish or restaurant matches a diet" in prompt
    assert "open the menu of at least one likely result" in prompt
    assert "your first call is a search, never clear_cart" in prompt
    assert "If nothing matches, keep the cart" in prompt
    [clear] = [spec for spec in GENIE_TOOLS if spec.name == "clear_cart"]
    assert "If it also asks for food, search first" in clear.description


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
