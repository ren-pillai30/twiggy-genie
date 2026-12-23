import hashlib
import json
import uuid
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.enums import OrderStatus
from app.guardrails import is_redacted, sanitize_vendor_label
from app.models import Dish, Order, Restaurant
from app.schemas import CartLine, MenuDish, OrderDetail, RestaurantSummary, StatusEvent

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def cart_line(dish: Dish, quantity: int) -> CartLine:
    unit_price = money(dish.price)
    return CartLine(
        dish_id=dish.external_id,
        name=sanitize_vendor_label(dish.name),
        unit_price=unit_price,
        quantity=quantity,
        line_total=money(unit_price * quantity),
        diet_type=dish.diet_type,
        is_jain=dish.is_jain,
    )


def subtotal(lines: Sequence[CartLine]) -> Decimal:
    return money(sum((line.line_total for line in lines), Decimal(0)))


def cart_hash(restaurant_id: uuid.UUID, lines: Sequence[CartLine]) -> str:
    items = sorted([str(line.dish_id), line.quantity, f"{line.unit_price:.2f}"] for line in lines)
    payload = json.dumps(
        {"restaurant_id": str(restaurant_id), "items": items}, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def snapshot(lines: Sequence[CartLine]) -> list[dict[str, Any]]:
    return [line.model_dump(mode="json") for line in lines]


def prep_time(restaurant: Restaurant, dishes: Sequence[Dish]) -> int:
    if restaurant.avg_prep_time_min is not None:
        return restaurant.avg_prep_time_min
    return max((dish.prep_time_min for dish in dishes if dish.prep_time_min is not None), default=0)


def _clock(value: time | None) -> str | None:
    return None if value is None else f"{value:%H:%M}"


def restaurant_summary(
    restaurant: Restaurant,
    *,
    safe_dishes: Sequence[Dish],
    is_open_now: bool,
    distance_km: float | None,
    eta_minutes: int,
    description: str | None,
) -> RestaurantSummary:
    prices = [dish.price for dish in safe_dishes]
    return RestaurantSummary(
        id=restaurant.external_id,
        name=sanitize_vendor_label(restaurant.name),
        city=sanitize_vendor_label(restaurant.city),
        area=None if restaurant.area is None else sanitize_vendor_label(restaurant.area),
        cuisines=[sanitize_vendor_label(cuisine) for cuisine in restaurant.cuisines],
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        is_open_now=is_open_now,
        opens_at=_clock(restaurant.open_time) if restaurant.is_open and not is_open_now else None,
        open_time=_clock(restaurant.open_time),
        close_time=_clock(restaurant.close_time),
        distance_km=None if distance_km is None else round(distance_km, 2),
        eta_minutes=eta_minutes,
        safe_dish_count=len(safe_dishes),
        min_safe_price=money(min(prices)) if prices else None,
        untrusted_vendor_description=description,
        vendor_text_redacted=is_redacted(description),
    )


def menu_dish(dish: Dish, *, safe: bool, reasons: list[str], description: str | None) -> MenuDish:
    return MenuDish(
        id=dish.external_id,
        name=sanitize_vendor_label(dish.name),
        price=money(dish.price),
        diet_type=dish.diet_type,
        is_jain=dish.is_jain,
        allergens=[sanitize_vendor_label(allergen) for allergen in dish.allergens],
        category=None if dish.category is None else sanitize_vendor_label(dish.category),
        prep_time_min=dish.prep_time_min,
        spice_level=dish.spice_level,
        rating=dish.rating,
        is_available=dish.is_available,
        safe_for_user=safe,
        blocked_reasons=reasons,
        untrusted_vendor_description=description,
        vendor_text_redacted=is_redacted(description),
    )


def order_out(order: Order, *, restaurant_ref: str, can_cancel: bool) -> OrderDetail:
    return OrderDetail(
        order_id=order.id,
        restaurant_id=restaurant_ref,
        restaurant_name=sanitize_vendor_label(order.restaurant_name),
        items=[CartLine.model_validate(item) for item in order.items],
        subtotal=money(order.subtotal),
        total_amount=money(order.total_amount),
        status=OrderStatus(order.status),
        status_history=[StatusEvent.model_validate(event) for event in order.status_history],
        placed_at=order.placed_at,
        eta_minutes=order.eta_minutes,
        estimated_delivery_at=order.placed_at + timedelta(minutes=order.eta_minutes),
        delivery_address=order.delivery_address,
        delivery_instructions=order.delivery_instructions,
        can_cancel=can_cancel,
    )


def is_expired(expires_at: datetime, now: datetime) -> bool:
    return expires_at <= now
