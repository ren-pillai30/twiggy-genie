from decimal import Decimal

from httpx import AsyncClient

from tests.conftest import Catalog, TokenFactory


async def test_group_order_flow_enforces_host_guardrails(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant(name="Party Place")
    dal = await catalog.dish(restaurant, name="Dal Makhani", price=Decimal("200.00"))
    rice = await catalog.dish(restaurant, name="Jeera Rice", price=Decimal("100.00"))
    chicken = await catalog.dish(restaurant, name="Chicken 65", diet_type="nonveg")
    other_restaurant = await catalog.restaurant()
    foreign = await catalog.dish(other_restaurant)
    host = await eval_user(diet="veg")

    created = await client.post(
        "/api/group-orders", json={"restaurant_id": restaurant.external_id}, headers=host
    )
    assert created.status_code == 201
    group = created.json()
    code = group["share_code"]
    assert len(code) >= 16

    public = await client.get(f"/api/public/group-orders/{code}")
    assert public.status_code == 200
    assert set(public.json()) == {
        "share_code",
        "restaurant_id",
        "restaurant_name",
        "status",
        "items",
        "subtotal",
    }

    for name, dish, quantity in (("Ravi", dal, 1), ("Meera", rice, 2), ("Ravi", rice, 1)):
        joined = await client.post(
            f"/api/public/group-orders/{code}/items",
            json={"participant_name": name, "dish_id": dish.external_id, "quantity": quantity},
        )
        assert joined.status_code == 200, joined.text
    blocked = await client.post(
        f"/api/public/group-orders/{code}/items",
        json={"participant_name": "Sam", "dish_id": chicken.external_id},
    )
    assert blocked.json()["code"] == "DIET_VIOLATION"
    assert "details" not in blocked.json()
    wrong_place = await client.post(
        f"/api/public/group-orders/{code}/items",
        json={"participant_name": "Sam", "dish_id": foreign.external_id},
    )
    assert wrong_place.status_code == 404

    cart = await client.post(f"/api/group-orders/{group['id']}/checkout", headers=host)
    assert cart.status_code == 200
    quantities = {item["name"]: item["quantity"] for item in cart.json()["items"]}
    assert quantities == {"Dal Makhani": 1, "Jeera Rice": 3}
    assert cart.json()["subtotal"] == 500.0

    closed = await client.post(
        f"/api/public/group-orders/{code}/items",
        json={"participant_name": "Late", "dish_id": dal.external_id},
    )
    assert closed.json()["code"] == "GROUP_ORDER_CLOSED"


async def test_group_order_is_host_only(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    host = await eval_user()
    stranger = await eval_user()
    group = (
        await client.post(
            "/api/group-orders", json={"restaurant_id": restaurant.external_id}, headers=host
        )
    ).json()
    assert (
        await client.get(f"/api/group-orders/{group['id']}", headers=stranger)
    ).status_code == 404
    checkout = await client.post(f"/api/group-orders/{group['id']}/checkout", headers=stranger)
    assert checkout.status_code == 404
    assert (await client.get("/api/public/group-orders/unknown-code-xyz")).status_code == 404


async def test_public_group_menu_lists_only_host_safe_dishes(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant(name="Thali Hub")
    await catalog.dish(restaurant, name="Veg Pulao", price=Decimal("150.00"))
    await catalog.dish(restaurant, name="Paneer Butter Masala")
    await catalog.dish(restaurant, name="Egg Curry", diet_type="eggetarian")
    await catalog.dish(restaurant, name="Sold Out Dal", is_available=False)
    host = await eval_user(diet="veg", allergens=["dairy"])
    group = (
        await client.post(
            "/api/group-orders", json={"restaurant_id": restaurant.external_id}, headers=host
        )
    ).json()
    menu = await client.get(f"/api/public/group-orders/{group['share_code']}/menu")
    assert menu.status_code == 200
    body = menu.json()
    assert set(body) == {"share_code", "restaurant_name", "status", "dishes"}
    assert [dish["name"] for dish in body["dishes"]] == ["Veg Pulao"]
    assert body["dishes"][0]["price"] == 150.0
