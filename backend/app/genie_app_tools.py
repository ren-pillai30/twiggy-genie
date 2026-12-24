import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator

from app.commerce import CommerceService
from app.enums import Diet, OrderStatus, ReplyLanguage
from app.errors import NotFound
from app.guardrails import normalize_allergens, sanitize_vendor_label
from app.schemas import (
    Address,
    AllergenList,
    Budget,
    CartView,
    CreateGroupOrderRequest,
    DishRef,
    EmptyInput,
    GroupItemRequest,
    GroupOrderOut,
    Money,
    ProfileUpdateRequest,
    PublicGroupDish,
    PublicGroupOrderOut,
    Quantity,
    RestaurantRef,
    ShortText,
    StrictModel,
    UsualItem,
)
from app.tools import ToolSpec

ORDERS = "list_orders"
PROFILE = "update_profile"
SETTING = "change_app_setting"
DEFAULT_PARTICIPANT = "Host"
MAX_PARTICIPANT_CHARS = 40
DIET_STRICTNESS = (Diet.JAIN, Diet.VEG, Diet.EGGETARIAN, Diet.NONVEG)

ShareCode = Annotated[
    str, StringConstraints(min_length=8, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
]
ParticipantName = Annotated[str, StringConstraints(min_length=1, max_length=MAX_PARTICIPANT_CHARS)]


class ClearableField(StrEnum):
    NAME = "name"
    CITY = "city"
    ADDRESS = "address"
    BUDGET = "budget"


class AppTheme(StrEnum):
    LIGHT = "light"
    DARK = "dark"


class ListOrdersInput(StrictModel):
    limit: Annotated[int, Field(ge=1, le=20)] = 5


class PastOrder(BaseModel):
    order_id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    items: list[UsualItem]
    total_amount: Money
    status: OrderStatus
    placed_at: datetime
    can_cancel: bool


class PastOrderList(BaseModel):
    orders: list[PastOrder]


class SplitInput(StrictModel):
    order_id: uuid.UUID | None = None


class PersonShare(BaseModel):
    name: str
    amount: Money
    items: list[str]


class BillSplit(BaseModel):
    order_id: uuid.UUID
    restaurant_name: str
    people: list[PersonShare]
    unassigned_total: Money


class ProfileInput(StrictModel):
    name: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
    diet: Diet | None = None
    add_allergens: AllergenList = Field(default_factory=list)
    remove_allergens: AllergenList = Field(default_factory=list)
    city: ShortText | None = None
    address: Address | None = None
    budget: Budget | None = None
    clear: Annotated[list[ClearableField], Field(max_length=4)] = Field(default_factory=list)


class ProfileState(BaseModel):
    name: str | None
    diet: Diet
    allergens: list[str]
    city: str | None
    address: str | None
    budget: Money | None


class StartGroupInput(StrictModel):
    restaurant_id: RestaurantRef


class ViewGroupInput(StrictModel):
    share_code: ShareCode | None = None
    include_menu: bool = False


class AddGroupItemInput(StrictModel):
    dish_id: DishRef
    quantity: Quantity = 1
    participant_name: ParticipantName | None = None
    share_code: ShareCode | None = None


class GroupView(PublicGroupOrderOut):
    id: uuid.UUID | None = None
    menu: list[PublicGroupDish] | None = None


class GroupCheckout(BaseModel):
    cart: CartView
    group: GroupView


class AppSettingInput(StrictModel):
    language: ReplyLanguage | None = None
    theme: AppTheme | None = None

    @model_validator(mode="after")
    def _one_setting(self) -> "AppSettingInput":
        if self.language is None and self.theme is None:
            raise ValueError("pass language or theme")
        return self


class AppSetting(BaseModel):
    language: ReplyLanguage | None
    theme: AppTheme | None


def loosened_safety(
    arguments: Mapping[str, Any], diet: Diet, allergens: Sequence[str]
) -> dict[str, Any] | None:
    try:
        wanted = ProfileInput.model_validate(dict(arguments))
    except ValidationError:
        return None
    change: dict[str, Any] = {}
    if wanted.diet and DIET_STRICTNESS.index(wanted.diet) > DIET_STRICTNESS.index(diet):
        change["diet"] = wanted.diet.value
    removed = set(normalize_allergens(wanted.remove_allergens)) & set(
        normalize_allergens(allergens)
    )
    if removed:
        change["remove_allergens"] = sorted(removed)
    return change or None


async def _list_orders(service: CommerceService, params: ListOrdersInput) -> BaseModel:
    zone = service.settings.local_timezone
    found = await service.list_orders(params.limit)
    return PastOrderList(
        orders=[
            PastOrder(
                order_id=order.order_id,
                restaurant_id=order.restaurant_id,
                restaurant_name=order.restaurant_name,
                items=[UsualItem(**line.model_dump()) for line in order.items],
                total_amount=order.total_amount,
                status=order.status,
                placed_at=order.placed_at.astimezone(zone),
                can_cancel=order.can_cancel,
            )
            for order in found.orders
        ]
    )


async def _split(service: CommerceService, params: SplitInput) -> BaseModel:
    if params.order_id is None:
        latest = (await service.list_orders(1)).orders
        if not latest:
            raise NotFound("There are no orders to split yet.")
        order = latest[0]
    else:
        order = await service.track_order(params.order_id)
    split = await service.order_split(order.order_id)
    people: dict[str, PersonShare] = {}
    for line in split.lines:
        name = sanitize_vendor_label(line.participant_name)
        share = people.setdefault(
            name.casefold(), PersonShare(name=name, amount=Decimal(0), items=[])
        )
        share.amount += line.line_total
        share.items.append(f"{line.quantity} x {line.dish_name}")
    return BillSplit(
        order_id=order.order_id,
        restaurant_name=order.restaurant_name,
        people=list(people.values()),
        unassigned_total=split.unassigned_total,
    )


async def _update_profile(service: CommerceService, params: ProfileInput) -> BaseModel:
    saved = await service.me()
    changes = params.model_dump(
        exclude_none=True, exclude={"add_allergens", "remove_allergens", "clear"}
    )
    changes |= {field.value: None for field in params.clear}
    if params.add_allergens or params.remove_allergens:
        removed = set(normalize_allergens(params.remove_allergens))
        kept = [term for term in normalize_allergens(saved.allergens) if term not in removed]
        changes["allergens"] = [*kept, *params.add_allergens]
    if changes:
        saved = await service.update_profile(ProfileUpdateRequest(**changes))
    return ProfileState(**saved.model_dump(exclude={"id", "email", "is_eval"}))


def _group_view(group: PublicGroupOrderOut, menu: list[PublicGroupDish] | None = None) -> GroupView:
    values = group.model_dump(exclude={"items"})
    lines = [
        line.model_copy(update={"participant_name": sanitize_vendor_label(line.participant_name)})
        for line in group.items
    ]
    return GroupView(**values, items=lines, menu=menu)


async def _start_group(service: CommerceService, params: StartGroupInput) -> BaseModel:
    return _group_view(
        await service.create_group_order(
            CreateGroupOrderRequest(restaurant_id=params.restaurant_id)
        )
    )


async def _find_group(
    service: CommerceService, share_code: str | None
) -> PublicGroupOrderOut | GroupOrderOut:
    if share_code:
        return await service.public_group_order(share_code)
    return await service.latest_group_order()


async def _view_group(service: CommerceService, params: ViewGroupInput) -> BaseModel:
    group = await _find_group(service, params.share_code)
    menu = (
        (await service.public_group_menu(group.share_code)).dishes if params.include_menu else None
    )
    return _group_view(group, menu)


async def _add_group_item(service: CommerceService, params: AddGroupItemInput) -> BaseModel:
    group = await _find_group(service, params.share_code)
    name = params.participant_name or (await service.me()).name or DEFAULT_PARTICIPANT
    await service.add_group_item(
        group.share_code,
        GroupItemRequest(
            participant_name=name[:MAX_PARTICIPANT_CHARS],
            dish_id=params.dish_id,
            quantity=params.quantity,
        ),
    )
    return _group_view(await _find_group(service, params.share_code))


async def _checkout_group(service: CommerceService, _: EmptyInput) -> BaseModel:
    group = await service.latest_group_order()
    cart = await service.checkout_group_order(group.id)
    return GroupCheckout(cart=cart, group=_group_view(await service.get_group_order(group.id)))


async def _change_setting(_: CommerceService, params: AppSettingInput) -> BaseModel:
    return AppSetting(language=params.language, theme=params.theme)


APP_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        ORDERS,
        "List the user's orders, newest first, with order_id, items, total, status and "
        "can_cancel. Times are local.",
        ListOrdersInput,
        PastOrderList,
        _list_orders,
    ),
    ToolSpec(
        "split_order_bill",
        "Show what each person owes for a placed group order. Omit order_id for the latest order.",
        SplitInput,
        BillSplit,
        _split,
    ),
    ToolSpec(
        PROFILE,
        "Change the saved profile: name, diet, allergens, city, address or budget. Pass only what "
        "changes; clear empties fields. With no arguments it returns the profile unchanged.",
        ProfileInput,
        ProfileState,
        _update_profile,
        writes=True,
    ),
    ToolSpec(
        "start_group_order",
        "Start a group order at a restaurant and get its share link.",
        StartGroupInput,
        GroupView,
        _start_group,
        writes=True,
    ),
    ToolSpec(
        "view_group_order",
        "Show the user's latest group order, or a friend's when share_code (the last part of "
        "their link) is given. include_menu=true adds the dishes that can be picked.",
        ViewGroupInput,
        GroupView,
        _view_group,
    ),
    ToolSpec(
        "add_to_group_order",
        "Add a dish to the user's latest group order, or to a friend's with share_code. "
        "participant_name says who it is for; omit it for the user.",
        AddGroupItemInput,
        GroupView,
        _add_group_item,
        writes=True,
    ),
    ToolSpec(
        "checkout_group_order",
        "Close the user's group order and move its dishes into the cart, replacing what is there.",
        EmptyInput,
        GroupCheckout,
        _checkout_group,
        mutates_cart=True,
    ),
    ToolSpec(
        SETTING,
        "Switch the app's language (english or hinglish) or theme (light or dark).",
        AppSettingInput,
        AppSetting,
        _change_setting,
    ),
)
