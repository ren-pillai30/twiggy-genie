import json
import uuid
from typing import Any

import pytest
from fastapi import FastAPI

from app.llm import LLMError
from app.logging_config import JsonFormatter
from tests.conftest import Catalog, TokenFactory
from tests.fakes import FakeLLM, call, text
from tests.test_agent import Harness, _order_count, _user, named
from tests.test_genie_strict_diet import _cart_ids


async def _with_cart(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> tuple[Harness, FakeLLM, Any, Any]:
    kitchen = await catalog.restaurant()
    old = await catalog.dish(kitchen, name="Curd Rice")
    llm = FakeLLM([[call("add_to_cart", dish_id=old.external_id, quantity=2)], text("Added.")])
    harness = Harness(app, await _user(eval_user, diet="veg"), llm)
    await harness.turn("two curd rice")
    return harness, llm, kitchen, old


SEARCH = call("search_restaurants", query="nothing like this")


@pytest.mark.parametrize(
    "steps",
    [
        [[call("clear_cart")], [SEARCH], text("No match.")],
        [[SEARCH], [call("clear_cart")], text("No match.")],
        [[call("clear_cart"), SEARCH], [call("preview_order")], text("No match.")],
        [[call("clear_cart")], *(LLMError("busy", 429) for _ in range(3))],
    ],
)
async def test_a_replacement_that_is_not_found_never_empties_the_cart(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory, steps: list[Any]
) -> None:
    harness, llm, _, old = await _with_cart(app, catalog, eval_user)
    llm.steps = steps
    events = await harness.turn("clear my cart and get me a thali")
    assert await _cart_ids(app, harness) == [old.external_id]
    assert named(events, "cart_updated") == []
    if not named(events, "error"):
        assert "The cart has NOT been emptied" in llm.calls[-1].context


async def test_a_blocked_replacement_keeps_the_cart(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, llm, kitchen, old = await _with_cart(app, catalog, eval_user)
    meat = await catalog.dish(kitchen, name="Chicken Roll", diet_type="nonveg")
    llm.steps = [
        [call("clear_cart")],
        [call("add_to_cart", dish_id=meat.external_id)],
        text("That is not veg."),
    ]
    events = await harness.turn("clear my cart and add a chicken roll")
    assert named(events, "tool_result")[-1]["code"] == "DIET_VIOLATION"
    assert await _cart_ids(app, harness) == [old.external_id]


@pytest.mark.parametrize("same_restaurant", [True, False])
async def test_a_found_replacement_removes_every_old_dish(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory, same_restaurant: bool
) -> None:
    harness, llm, kitchen, _ = await _with_cart(app, catalog, eval_user)
    target = kitchen if same_restaurant else await catalog.restaurant()
    new = await catalog.dish(target, name="Lemon Rice")
    llm.steps = [
        [call("clear_cart")],
        [call("search_restaurants", query="lemon rice")],
        [call("add_to_cart", dish_id=new.external_id)],
        [call("preview_order")],
        text("Order it?"),
    ]
    events = await harness.turn("clear my cart and get me lemon rice")
    assert [item["code"] for item in named(events, "tool_result")] == [None] * 4
    [cart] = [event["cart"] for event in named(events, "cart_updated")]
    assert [(line["dish_id"], line["quantity"]) for line in cart["items"]] == [(new.external_id, 1)]
    assert await _cart_ids(app, harness) == [new.external_id]


async def test_asking_only_to_empty_the_cart_still_empties_it(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, llm, _, _ = await _with_cart(app, catalog, eval_user)
    llm.steps = [[call("clear_cart")], text("Your cart is empty.")]
    events = await harness.turn("empty my cart")
    assert named(events, "cart_updated")[0]["cart"]["items"] == []
    assert await _cart_ids(app, harness) == []


async def test_each_turn_logs_its_model_time_and_tokens_only(
    app: FastAPI, eval_user: TokenFactory, caplog: pytest.LogCaptureFixture
) -> None:
    llm = FakeLLM([text("Namaste!")], label="groq/vendor/some-model")
    caplog.set_level("INFO", logger="twiggy.agent")
    await Harness(app, await _user(eval_user), llm).turn("private words asha@example.com")
    [record] = [row for row in caplog.records if row.getMessage() == "genie_turn"]
    entry = json.loads(JsonFormatter().format(record))
    assert (entry["provider"], entry["model"], entry["ok"]) == ("groq", "vendor/some-model", True)
    assert entry["latency_ms"] >= 0
    assert {"prompt_tokens", "output_tokens", "tool_calls"} <= entry.keys()
    assert "private words" not in json.dumps(entry)


async def test_a_failed_add_never_previews_the_old_cart_in_the_same_step(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, llm, _, old = await _with_cart(app, catalog, eval_user)
    new = await catalog.dish(await catalog.restaurant(), name="Lemon Rice")
    llm.steps = [
        [call("add_to_cart", dish_id=new.external_id), call("preview_order")],
        text("Your cart has another restaurant's food. Replace it?"),
    ]
    events = await harness.turn("get me lemon rice")
    assert [item["code"] for item in named(events, "tool_result")] == [
        "RESTAURANT_CONFLICT",
        "PREVIEW_SKIPPED",
    ]
    assert named(events, "done")[0]["awaiting_confirmation"] is False
    llm.steps = [[call("place_order", confirmation_id=str(uuid.uuid4()))], text("Not yet.")]
    events = await harness.turn("yes")
    assert named(events, "tool_result")[0]["code"] == "CONFIRMATION_NOT_PENDING"
    assert await _order_count(app) == 0
    assert await _cart_ids(app, harness) == [old.external_id]


async def test_a_preview_works_in_the_step_after_a_failed_one(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    harness, llm, _, _ = await _with_cart(app, catalog, eval_user)
    llm.steps = [
        [call("add_to_cart", dish_id="missing"), call("preview_order")],
        [call("preview_order")],
        text("Order it?"),
    ]
    events = await harness.turn("add a missing dish and preview")
    codes = [item["code"] for item in named(events, "tool_result")]
    assert codes == ["NOT_FOUND", "PREVIEW_SKIPPED", None]
