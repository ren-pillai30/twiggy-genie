from typing import Any

import pytest
from fastapi import FastAPI

from app.genie_tools import is_different_dish, named_ids
from app.prompts import system_prompt
from tests.conftest import Catalog, FrozenClock, TokenFactory
from tests.fakes import FakeLLM, call, text
from tests.test_agent import Harness, _user, named
from tests.test_genie_strict_diet import _cart_ids

MENU = "get_menu"


class Biryanis:
    def __init__(self, harness: Harness, llm: FakeLLM, kitchen: Any, dishes: dict[str, Any]):
        self.harness = harness
        self.llm = llm
        self.kitchen = kitchen.external_id
        self.ids = {name: dish.external_id for name, dish in dishes.items()}

    async def cart(self) -> dict[str, int]:
        self.llm.steps = [[call("view_cart")], text("Here it is.")]
        events = await self.harness.turn("show my cart")
        items = named(events, "tool_result")[0]["data"]["items"]
        return {item["name"]: item["quantity"] for item in items}


@pytest.fixture
async def biryanis(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> Biryanis:
    kitchen = await catalog.restaurant()
    dishes = {
        name: await catalog.dish(kitchen, name=name, diet_type=diet)
        for name, diet in (
            ("Egg Biryani (Regular)", "eggetarian"),
            ("Egg Biryani", "eggetarian"),
            ("Paneer Biryani", "veg"),
        )
    }
    llm = FakeLLM()
    shop = Biryanis(Harness(app, await _user(eval_user), llm), llm, kitchen, dishes)
    regular = shop.ids["Egg Biryani (Regular)"]
    llm.steps = [
        [call(MENU, restaurant_id=shop.kitchen, query="egg biryani")],
        [call("add_to_cart", dish_id=regular)],
        text("Added Egg Biryani (Regular)."),
    ]
    await shop.harness.turn("add an egg biryani")
    clock.advance(seconds=5)
    llm.steps = [[call("update_cart_item", dish_id=regular, quantity=3)], text("Now 3.")]
    await shop.harness.turn("make it three")
    clock.advance(seconds=5)
    return shop


async def test_a_remembered_id_for_another_dish_is_refused_until_the_menu_is_read(
    biryanis: Biryanis,
) -> None:
    shop, llm = biryanis, biryanis.llm
    llm.steps = [
        [call("add_to_cart", dish_id=shop.ids["Egg Biryani"]), call("preview_order")],
        [call(MENU, restaurant_id=shop.kitchen, query="paneer biryani")],
        [call("add_to_cart", dish_id=shop.ids["Paneer Biryani"])],
        [call("preview_order")],
        text("Order it?"),
    ]
    events = await shop.harness.turn("Ill take a paneer biryani as well")
    assert shop.ids["Paneer Biryani"] not in llm.calls[-5].context
    assert [item["code"] for item in named(events, "tool_result")] == [
        "DISH_NOT_CONFIRMED",
        "PREVIEW_SKIPPED",
        None,
        None,
        None,
    ]
    assert await shop.cart() == {"Egg Biryani (Regular)": 3, "Paneer Biryani": 1}


async def test_a_wrong_add_is_swapped_and_wanted_dishes_stay(biryanis: Biryanis) -> None:
    shop, llm = biryanis, biryanis.llm
    llm.steps = [
        [call(MENU, restaurant_id=shop.kitchen, query="biryani")],
        [call("add_to_cart", dish_id=shop.ids["Egg Biryani"])],
        text("Added Egg Biryani."),
    ]
    await shop.harness.turn("Ill take a paneer biryani as well")
    assert await shop.cart() == {"Egg Biryani (Regular)": 3, "Egg Biryani": 1}
    llm.steps = [
        [call(MENU, restaurant_id=shop.kitchen, query="paneer biryani")],
        [
            call("add_to_cart", dish_id=shop.ids["Paneer Biryani"]),
            call("update_cart_item", dish_id=shop.ids["Egg Biryani"], quantity=0),
            call("preview_order"),
        ],
        text("Swapped. Order it?"),
    ]
    events = await shop.harness.turn("I said paneer biryani tho")
    assert [item["code"] for item in named(events, "tool_result")] == [None] * 4
    preview = named(events, "tool_result")[-1]["data"]
    assert {item["name"] for item in preview["items"]} == {
        "Egg Biryani (Regular)",
        "Paneer Biryani",
    }
    assert await shop.cart() == {"Egg Biryani (Regular)": 3, "Paneer Biryani": 1}


@pytest.mark.parametrize("message", ["one more egg biryani", "the first one please", "haan"])
async def test_a_remembered_dish_the_user_means_is_added_without_a_lookup(
    app: FastAPI, biryanis: Biryanis, message: str
) -> None:
    wanted = biryanis.ids["Egg Biryani"]
    biryanis.llm.steps = [
        [call(MENU, restaurant_id=biryanis.kitchen, query="egg")],
        text("Two egg biryanis here."),
    ]
    await biryanis.harness.turn("what egg dishes are there")
    biryanis.llm.steps = [[call("add_to_cart", dish_id=wanted)], text("Added.")]
    events = await biryanis.harness.turn(message)
    assert named(events, "tool_result")[0]["code"] is None
    assert wanted in await _cart_ids(app, biryanis.harness)


@pytest.mark.parametrize(
    ("message", "dish", "different"),
    [
        ("Ill take a paneer biryani as well", "Egg Biryani", True),
        ("ek paneer biryani dena", "Egg Biryani (Regular)", True),
        ("two egg biryanis", "Egg Biryani (Large)", False),
        ("EGG BIRYANI", "Egg Biryani", False),
        ("add the second one", "Egg Biryani", False),
    ],
)
def test_dish_names_are_compared_word_by_word(message: str, dish: str, different: bool) -> None:
    assert is_different_dish(message, dish) is different


def test_ids_and_names_are_read_from_the_context() -> None:
    context = '"R \\"1\\"" (R1): "Dal (Large)" (D1) ₹90; cart 2 x "Roti" (dish_id D2)'
    assert named_ids(context) == {"R1": 'R "1"', "D1": "Dal (Large)", "D2": "Roti"}


def test_the_prompt_covers_similar_names_and_corrections() -> None:
    prompt = system_prompt()
    assert "A similar name is a different dish" in prompt
    assert "call get_menu with query before add_to_cart" in prompt
    assert "When the user corrects a dish you added" in prompt
    assert "take back only what you added by mistake" in prompt
