import uuid
from decimal import Decimal

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.guardrails import is_explicit_confirmation
from tests.conftest import TEST_CITY, Catalog, TokenFactory
from tests.fakes import FakeLLM, call, text
from tests.test_agent import Harness, _user, named


async def test_signup_profile_includes_address_and_can_be_updated(
    client: AsyncClient, catalog: Catalog
) -> None:
    signup = await client.post(
        "/api/auth/signup",
        json={
            "email": "asha@example.com",
            "password": "correct-horse-1",
            "diet": "nonveg",
            "address": "  4 Brigade Road, Bengaluru ",
            "city": "Bangalore",
            "budget": 400,
        },
    )
    assert signup.status_code == 201, signup.text
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}
    me = (await client.get("/api/auth/me", headers=headers)).json()
    assert (me["address"], me["city"], me["budget"]) == (
        "4 Brigade Road, Bengaluru",
        TEST_CITY,
        400.0,
    )

    updated = await client.patch(
        "/api/auth/me",
        json={"diet": "veg", "allergens": ["Groundnut"], "address": "9 Church Street"},
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert (body["diet"], body["allergens"], body["address"]) == (
        "veg",
        ["peanut"],
        "9 Church Street",
    )
    assert body["budget"] == 400.0

    restaurant = await catalog.restaurant()
    chicken = await catalog.dish(restaurant, diet_type="nonveg", name="Chicken Roll")
    blocked = await client.post(
        "/api/cart/items", json={"dish_id": chicken.external_id}, headers=headers
    )
    assert blocked.json()["code"] == "DIET_VIOLATION"


async def test_profile_update_rejects_unknown_fields_and_needs_auth(
    client: AsyncClient, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    sneaky = await client.patch("/api/auth/me", json={"is_eval": False}, headers=headers)
    assert sneaky.status_code == 422
    anonymous = await client.patch("/api/auth/me", json={"address": "x"})
    assert anonymous.status_code == 401


async def test_search_filters_by_delivery_eta(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    quick = await catalog.restaurant(name="Quick", avg_prep_time_min=10)
    slow = await catalog.restaurant(name="Slow", avg_prep_time_min=40)
    for restaurant in (quick, slow):
        await catalog.dish(restaurant)
    headers = await eval_user()
    body = (
        await client.get("/api/restaurants", params={"max_eta_minutes": 30}, headers=headers)
    ).json()
    assert [item["name"] for item in body["restaurants"]] == ["Quick"]
    assert all(item["eta_minutes"] <= 30 for item in body["restaurants"])


@pytest.mark.parametrize(
    "message",
    [
        "yes",
        "Yes, I confirm. Please place the order, including any high-value total.",
        "haan, order kar do",
        "ok go ahead",
        "confirm",
        "theek hai, place it",
    ],
)
def test_explicit_confirmations(message: str) -> None:
    assert is_explicit_confirmation(message) is True


@pytest.mark.parametrize(
    "message",
    [
        "no",
        "wait, remove the naan",
        "yes but make it two",
        "nahi, abhi nahi",
        "swap the paneer for something less spicy",
        "what is the total?",
        "don't place it yet",
    ],
)
def test_non_confirmations(message: str) -> None:
    assert is_explicit_confirmation(message) is False


async def test_agent_cannot_place_unless_user_says_yes(
    app: FastAPI, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal("150.00"))
    llm = FakeLLM(
        steps=[
            [call("add_to_cart", dish_id=dish.external_id)],
            [call("preview_order")],
            text("1 x item, ₹150. Shall I place it?"),
        ]
    )
    harness = Harness(app, await _user(eval_user), llm)
    preview_events = await harness.turn("order one")
    pending = next(
        data["data"]["confirmation_id"]
        for data in named(preview_events, "tool_result")
        if data["name"] == "preview_order"
    )

    llm.steps = [[call("place_order", confirmation_id=pending)], text("Placed!")]
    hesitant = await harness.turn("wait, actually remove it")
    assert named(hesitant, "tool_result")[0]["code"] == "CONFIRMATION_NOT_EXPLICIT"
    assert named(hesitant, "order_placed") == []

    llm.steps = [[call("place_order", confirmation_id=pending)], text("Placed!")]
    confirmed = await harness.turn("yes, place it")
    assert named(confirmed, "order_placed")[0]["order"]["status"] == "PLACED"
    assert uuid.UUID(pending)
