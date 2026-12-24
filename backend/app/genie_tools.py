import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Annotated, Any, TypeVar

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from app.commerce import CommerceService
from app.enums import DishDiet, SwapKind
from app.genie_app_tools import APP_TOOLS, ORDERS
from app.guardrails import clean_note, sanitize_vendor_label
from app.schemas import (
    MAX_DELIVERY_INSTRUCTIONS,
    ComboList,
    ComboQuery,
    DishRef,
    EmptyInput,
    FavoriteList,
    FavoriteState,
    GetMenuInput,
    MenuDish,
    MenuResponse,
    OrderDetail,
    PlaceOrderRequest,
    PreviewOrderResponse,
    ReorderResponse,
    RestaurantRef,
    SafeSwap,
    SafetyShield,
    SearchRestaurantsRequest,
    StrictModel,
    ToolResult,
)
from app.schemas import SearchRestaurantsResponse as SearchResponse
from app.tools import AGENT_TOOLS, ToolSpec

SEARCH = "search_restaurants"
MENU = "get_menu"
PREVIEW = "preview_order"
PLACE = "place_order"
TRACK = "track_order"
CANCEL = "cancel_order"
DELIVERY_NOTE = "set_delivery_instructions"
FAVORITES = "list_favorites"
COMBOS = "build_budget_combo"
SWAP = "find_safe_swap"
CATALOG_TOOLS = frozenset({SEARCH, MENU})
LOOKUP_TOOLS = CATALOG_TOOLS | {COMBOS, SWAP}
BRIEF_ITEMS = 5
MAX_PAGE = 50
LABEL = re.compile(r'(?P<name>"(?:[^"\\]|\\.)*") \((?:dish_id )?(?P<id>[^\s()]+)\)')
WORD = re.compile(r"\w+")
SIZE = re.compile(r"\([^)]*\)")

Payload = dict[str, Any]
T = TypeVar("T")
PageNumber = Annotated[int, Field(ge=1, le=MAX_PAGE)]


class GenieSearchInput(SearchRestaurantsRequest):
    favorites_only: bool = False
    page: PageNumber = 1


class GenieMenuInput(GetMenuInput):
    page: PageNumber = 1
    query: Annotated[str, Field(max_length=100)] | None = None
    max_price: Annotated[Decimal, Field(ge=0, le=100_000)] | None = None
    min_spice_level: Annotated[int, Field(ge=0, le=5)] | None = None
    max_eta_minutes: Annotated[int, Field(ge=1, le=240)] | None = None

    def matches(self, dish: MenuDish, eta: int) -> bool:
        return (
            (self.query is None or self.query.strip().lower() in dish.name.lower())
            and (self.max_price is None or dish.price <= self.max_price)
            and (self.min_spice_level is None or (dish.spice_level or 0) >= self.min_spice_level)
            and (self.max_eta_minutes is None or eta <= self.max_eta_minutes)
        )


class GenieMenuDish(MenuDish):
    eta_minutes: int


class GenieSearchPage(SearchResponse):
    page: int
    total: int
    more: bool


class GenieMenuPage(MenuResponse):
    dishes: list[GenieMenuDish]  # type: ignore[assignment]
    page: int
    total: int
    more: bool


class FavoriteInput(StrictModel):
    restaurant_id: RestaurantRef


class DeliveryNoteInput(StrictModel):
    note: Annotated[
        str,
        BeforeValidator(lambda value: clean_note(value) if isinstance(value, str) else value),
        Field(max_length=MAX_DELIVERY_INSTRUCTIONS),
    ]


class DeliveryNoteState(BaseModel):
    delivery_instructions: str | None


class ReorderInput(StrictModel):
    order_id_or_restaurant: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None
    ) = None
    replace_cart: bool = False


class SafeSwapInput(StrictModel):
    dish_id: DishRef
    preference: SwapKind


class GeniePreview(PreviewOrderResponse):
    delivery_instructions: str | None


def _page(items: Sequence[T], page: int, size: int) -> tuple[list[T], bool]:
    end = page * size
    return list(items[end - size : end]), len(items) > end


async def _search(service: CommerceService, params: GenieSearchInput) -> BaseModel:
    size = min(params.limit or MAX_PAGE, service.settings.agent_search_page_size)
    request = SearchRestaurantsRequest(
        **params.model_dump(exclude={"page", "limit", "favorites_only"}), limit=MAX_PAGE
    )
    found = await service.search_restaurants(request, favorites_only=params.favorites_only)
    shown, more = _page(found.restaurants, params.page, size)
    values = found.model_dump(exclude={"restaurants", "count"})
    return GenieSearchPage(
        **values,
        restaurants=shown,
        count=len(shown),
        page=params.page,
        total=len(found.restaurants),
        more=more,
    )


async def _menu(service: CommerceService, params: GenieMenuInput) -> BaseModel:
    menu = await service.get_menu(params.restaurant_id, params.include_unsafe)
    etas = await service.dish_etas(params.restaurant_id)
    matching = [
        GenieMenuDish(**dish.model_dump(), eta_minutes=etas[dish.id])
        for dish in menu.dishes
        if params.matches(dish, etas[dish.id])
    ]
    shown, more = _page(matching, params.page, service.settings.agent_menu_page_size)
    return GenieMenuPage(
        restaurant=menu.restaurant,
        hidden_unsafe_count=menu.hidden_unsafe_count,
        dishes=shown,
        page=params.page,
        total=len(matching),
        more=more,
    )


async def _list_favorites(service: CommerceService, _: EmptyInput) -> BaseModel:
    return await service.list_favorites()


async def _add_favorite(service: CommerceService, params: FavoriteInput) -> BaseModel:
    return await service.add_favorite(params.restaurant_id)


async def _remove_favorite(service: CommerceService, params: FavoriteInput) -> BaseModel:
    return await service.remove_favorite(params.restaurant_id)


async def _set_note(_: CommerceService, params: DeliveryNoteInput) -> BaseModel:
    return DeliveryNoteState(delivery_instructions=params.note or None)


async def _reorder(service: CommerceService, params: ReorderInput) -> BaseModel:
    return await service.reorder_past(params.order_id_or_restaurant, params.replace_cart)


async def _combos(service: CommerceService, params: ComboQuery) -> BaseModel:
    return await service.find_combos(params.budget, params.people)


async def _find_swap(service: CommerceService, params: SafeSwapInput) -> BaseModel:
    return await service.find_safe_swap(params.dish_id, params.preference)


async def _shield(service: CommerceService, _: EmptyInput) -> BaseModel:
    return await service.safety_shield()


def with_delivery_note(spec: ToolSpec, note: str | None) -> ToolSpec:
    async def preview(service: CommerceService, _: EmptyInput) -> BaseModel:
        shown = await service.preview_order()
        return GeniePreview(**shown.model_dump(), delivery_instructions=note)

    async def place(service: CommerceService, params: PlaceOrderRequest) -> BaseModel:
        return await service.place_order(params, delivery_instructions=note)

    if spec.name == PREVIEW:
        return replace(spec, handler=preview, output_model=GeniePreview)
    if spec.name == PLACE:
        return replace(spec, handler=place, output_model=OrderDetail)
    return spec


FEATURE_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        FAVORITES,
        "List the user's favorite restaurants.",
        EmptyInput,
        FavoriteList,
        _list_favorites,
    ),
    ToolSpec(
        "add_favorite",
        "Save a favorite restaurant.",
        FavoriteInput,
        FavoriteState,
        _add_favorite,
        writes=True,
    ),
    ToolSpec(
        "remove_favorite",
        "Remove a favorite restaurant.",
        FavoriteInput,
        FavoriteState,
        _remove_favorite,
        writes=True,
    ),
    ToolSpec(
        DELIVERY_NOTE,
        f"Set the rider's note for the next order, up to {MAX_DELIVERY_INSTRUCTIONS} characters. "
        "It replaces the earlier note; empty clears it.",
        DeliveryNoteInput,
        DeliveryNoteState,
        _set_note,
        writes=True,
    ),
    ToolSpec(
        "reorder_past_order",
        "Put a past order back in the cart by order id, restaurant id or name; omit it for the "
        "usual order. skipped lists blocked items and why. Set replace_cart=true only after the "
        "user agrees.",
        ReorderInput,
        ReorderResponse,
        _reorder,
        mutates_cart=True,
    ),
    ToolSpec(
        COMBOS,
        "Find safe main and side combos at open restaurants in the user's city. budget is the "
        "total in rupees; people is 1 or 2.",
        ComboQuery,
        ComboList,
        _combos,
    ),
    ToolSpec(
        SWAP,
        "Find a safe alternative to a dish at the same restaurant. It does not change the cart.",
        SafeSwapInput,
        SafeSwap,
        _find_swap,
    ),
    ToolSpec(
        "get_safety_shield_stats",
        "Count the dishes in the user's city that their diet and allergens block.",
        EmptyInput,
        SafetyShield,
        _shield,
    ),
)

_OVERRIDES: dict[str, dict[str, Any]] = {
    SEARCH: {
        "description": "Find restaurants with dishes that are safe for the user's diet and "
        "allergens. open_now=true keeps only restaurants open right now. favorites_only=true keeps "
        "only the user's favorites. diet can only tighten. Results are paged: when more is true, "
        "page=2 returns the next ones.",
        "input_model": GenieSearchInput,
        "output_model": GenieSearchPage,
        "handler": _search,
    },
    MENU: {
        "description": "Get a restaurant's menu. Unsafe dishes are hidden unless include_unsafe "
        "is true. Optional filters: query (words in the dish name), max_price, min_spice_level, "
        "max_eta_minutes. Each dish has its own eta_min; the restaurant's eta_min is for its "
        "slowest dish. Results are paged: when more is true, page=2 returns the next dishes.",
        "input_model": GenieMenuInput,
        "output_model": GenieMenuPage,
        "handler": _menu,
    },
}

GENIE_TOOLS: tuple[ToolSpec, ...] = (
    tuple(replace(spec, **_OVERRIDES.get(spec.name, {})) for spec in AGENT_TOOLS)
    + FEATURE_TOOLS
    + APP_TOOLS
)


def _number(value: float | None) -> float | int | None:
    return int(value) if value is not None and float(value).is_integer() else value


def _slim_restaurant(row: Payload) -> Payload:
    return {
        "id": row["id"],
        "name": row["name"],
        "cuisine": row["cuisines"],
        "rating": row["rating"],
        "price_from": _number(row["min_safe_price"]),
        "eta_min": row["eta_minutes"],
        "open_now": row["is_open_now"],
        "open_time": row["open_time"],
        "close_time": row["close_time"],
    }


def _slim_dish(row: Payload) -> Payload:
    slim = {
        "id": row["id"],
        "name": row["name"],
        "price": _number(row["price"]),
        "veg": row["diet_type"] == DishDiet.VEG.value,
        "jain": row["is_jain"],
        "spice_level": row["spice_level"],
        "allergens": row["allergens"],
        "rating": row["rating"],
        "eta_min": row["eta_minutes"],
    }
    if row["diet_type"] == DishDiet.EGGETARIAN.value:
        slim["egg"] = True
    if not row["safe_for_user"]:
        slim["blocked_reasons"] = row["blocked_reasons"]
    return slim


def _slim_search(data: Payload) -> Payload:
    return {
        "city": data["applied_city"],
        "restaurants": [
            _slim_restaurant(row) | ({} if data["applied_city"] else {"city": row["city"]})
            for row in data["restaurants"]
        ],
        "page": data["page"],
        "total": data["total"],
        "more": data["more"],
    }


def _slim_menu(data: Payload) -> Payload:
    return {
        "restaurant": _slim_restaurant(data["restaurant"]),
        "dishes": [_slim_dish(row) for row in data["dishes"]],
        "hidden_unsafe_count": data["hidden_unsafe_count"],
        "page": data["page"],
        "total": data["total"],
        "more": data["more"],
    }


_SLIMMERS: dict[str, Callable[[Payload], Payload]] = {SEARCH: _slim_search, MENU: _slim_menu}


def llm_payload(name: str, result: ToolResult[Any]) -> Payload:
    payload = result.model_dump(mode="json", exclude_none=not result.ok)
    if not result.ok:
        return payload
    slim = _SLIMMERS.get(name)
    data = payload["data"]
    return {"ok": True, "data": slim(data) if slim else data}


def _label(row: Payload) -> str:
    return f"{json.dumps(sanitize_vendor_label(row['name']), ensure_ascii=False)} ({row['id']})"


def named_ids(context: str) -> dict[str, str]:
    return {match["id"]: json.loads(match["name"]) for match in LABEL.finditer(context)}


def _words(name: str) -> set[str]:
    return {word.removesuffix("s") for word in WORD.findall(SIZE.sub(" ", name.lower()))}


def is_different_dish(message: str, dish_name: str) -> bool:
    asked, dish = _words(message), _words(dish_name)
    return bool(asked & dish) and not dish <= asked


def found_dish_ids(data: Payload) -> set[str]:
    lines = [line for combo in data.get("combos", []) for line in combo["items"]]
    if data.get("alternative"):
        lines.append(data["alternative"])
    return {row["id"] for row in data.get("dishes", [])} | {line["dish_id"] for line in lines}


def _place_label(row: Payload) -> str:
    return _label({"name": row["restaurant_name"], "id": row["restaurant_id"]})


def _line_label(row: Payload) -> str:
    dish = _label({"name": row["name"], "id": row["dish_id"]})
    return f"{row['quantity']} x {dish} ₹{_number(row['unit_price'])}"


def _brief_favorites(data: Payload) -> str:
    names = ", ".join(_place_label(row) for row in data["favorites"][:BRIEF_ITEMS])
    return f"favorite restaurants: {names or 'none'}"


def _brief_combos(data: Payload) -> str:
    combos = "; ".join(
        f"{_place_label(row)}: {', '.join(_line_label(line) for line in row['items'])}"
        for row in data["combos"]
    )
    return f"combos found: {combos or 'none'}"


def _brief_swap(data: Payload) -> str:
    option = data["alternative"]
    found = _line_label(option) if option else "none"
    return f"{data['preference']} swap for {_line_label(data['current'])}: {found}"


def _order_label(row: Payload) -> str:
    return f"{_place_label(row)} order_id {row['order_id']}, {row['status']}"


def _brief_order(data: Payload) -> str:
    return f"order: {_order_label(data)}"


def _brief_orders(data: Payload) -> str:
    rows = "; ".join(_order_label(row) for row in data["orders"][:BRIEF_ITEMS])
    return f"orders, newest first: {rows or 'none'}"


_BRIEFS: dict[str, Callable[[Payload], str]] = {
    PLACE: _brief_order,
    TRACK: _brief_order,
    CANCEL: _brief_order,
    ORDERS: _brief_orders,
    FAVORITES: _brief_favorites,
    COMBOS: _brief_combos,
    SWAP: _brief_swap,
}


def focus_restaurant(payload: Payload) -> str | None:
    data = payload.get("data") if payload.get("ok") else None
    if not isinstance(data, dict):
        return None
    data = data.get("cart", data)
    if data.get("restaurant_id") and data.get("restaurant_name"):
        return _place_label(data)
    rows = [data["restaurant"]] if "restaurant" in data else data.get("restaurants", [])
    return _label(rows[0]) if len(rows) == 1 else None


def brief(name: str, payload: Payload) -> str | None:
    if not payload.get("ok"):
        return None
    data = payload["data"]
    if name in _BRIEFS:
        return _BRIEFS[name](data)
    if name not in CATALOG_TOOLS:
        return None
    if name == SEARCH:
        rows, heading = data["restaurants"], "restaurants found"
    else:
        rows = sorted(data["dishes"], key=lambda row: -(row["rating"] or 0))
        heading = f"dishes at {_label(data['restaurant'])}"
    names = ", ".join(
        _label(row) + (f" ₹{row['price']}" if name == MENU else "") for row in rows[:BRIEF_ITEMS]
    )
    hidden = data["total"] - min(len(rows), BRIEF_ITEMS)
    return f"{heading}: {names or 'none'}" + (f" and {hidden} more" if names and hidden else "")
