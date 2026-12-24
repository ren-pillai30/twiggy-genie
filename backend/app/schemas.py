import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, TypeVar

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    PlainSerializer,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.enums import (
    ChatRole,
    Diet,
    GroupOrderStatus,
    OrderStatus,
    ReplyLanguage,
    SwapKind,
    WeatherMood,
)
from app.guardrails import clean_note

MAX_QUANTITY = 20
MAX_MONEY = 1_000_000
BCRYPT_MAX_BYTES = 72
MAX_CHAT_MESSAGE_CHARS = 1000
MAX_DELIVERY_INSTRUCTIONS = 200
CATALOG_REF_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:\-]*$"
MAX_RESTAURANT_REF = 160
MAX_DISH_REF = 200

T = TypeVar("T")

Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
AllergenTerm = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40)
]
AllergenList = Annotated[list[AllergenTerm], Field(max_length=20)]
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]
Budget = Annotated[Decimal, Field(ge=0, le=MAX_MONEY, max_digits=9, decimal_places=2)]
Password = Annotated[str, Field(min_length=8, max_length=BCRYPT_MAX_BYTES)]
RestaurantRef = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=MAX_RESTAURANT_REF,
        pattern=CATALOG_REF_PATTERN,
    ),
]
DishRef = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_DISH_REF, pattern=CATALOG_REF_PATTERN
    ),
]
DeliveryInstructions = Annotated[
    Annotated[str, Field(max_length=MAX_DELIVERY_INSTRUCTIONS)] | None,
    BeforeValidator(lambda value: (clean_note(value) or None) if isinstance(value, str) else value),
]
SpiceLevel = Annotated[int, Field(ge=0, le=5)]


def _contains_nul(value: Any) -> bool:
    if isinstance(value, str):
        return "\x00" in value
    if isinstance(value, dict):
        return any(_contains_nul(item) for item in value.values())
    return isinstance(value, list | tuple) and any(_contains_nul(item) for item in value)


class InputModel(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _reject_nul(cls, value: Any) -> Any:
        if _contains_nul(value):
            raise ValueError("null characters are not allowed")
        return value


class StrictModel(InputModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignupRequest(StrictModel):
    email: EmailStr = Field(max_length=254)
    password: Password
    name: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
    diet: Diet = Diet.NONVEG
    allergens: AllergenList = Field(default_factory=list)
    city: ShortText | None = None
    address: Address | None = None
    budget: Budget | None = None

    @field_validator("password")
    @classmethod
    def _password_bytes(cls, value: str) -> str:
        if len(value.encode()) > BCRYPT_MAX_BYTES:
            raise ValueError(f"password must be at most {BCRYPT_MAX_BYTES} bytes")
        return value


class LoginRequest(StrictModel):
    email: EmailStr = Field(max_length=254)
    password: Annotated[str, Field(min_length=1, max_length=BCRYPT_MAX_BYTES * 4)]


class EvalTokenRequest(InputModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    diet: Diet
    allergens: AllergenList = Field(default_factory=list)
    city: ShortText | None = None
    address: Address | None = None
    budget: Budget | None = None


class ProfileUpdateRequest(StrictModel):
    name: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None
    diet: Diet | None = None
    allergens: AllergenList | None = None
    city: ShortText | None = None
    address: Address | None = None
    budget: Budget | None = None


class EvalTokenResponse(BaseModel):
    token: str


class TokenResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str | None
    diet: Diet
    allergens: list[str]
    city: str | None
    address: str | None
    budget: Money | None
    is_eval: bool


class SearchRestaurantsRequest(StrictModel):
    query: Annotated[str, StringConstraints(max_length=100)] | None = None
    city: ShortText | None = None
    cuisine: Annotated[str, StringConstraints(max_length=40)] | None = None
    diet: Diet | None = None
    exclude_allergens: AllergenList = Field(default_factory=list)
    max_price: Budget | None = None
    min_rating: Annotated[float, Field(ge=0, le=5)] | None = None
    min_spice_level: SpiceLevel | None = None
    max_eta_minutes: Annotated[int, Field(ge=1, le=240)] | None = None
    open_now: bool = False
    limit: Annotated[int, Field(ge=1, le=50)] | None = None


class RestaurantSearchQuery(SearchRestaurantsRequest):
    favorites_only: bool = False


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    area: str | None
    cuisines: list[str]
    rating: float
    price_band: int | None
    is_open_now: bool
    opens_at: str | None
    open_time: str | None
    close_time: str | None
    distance_km: float | None
    eta_minutes: int
    safe_dish_count: int
    min_safe_price: Money | None
    untrusted_vendor_description: str | None
    vendor_text_redacted: bool


class SearchRestaurantsResponse(BaseModel):
    restaurants: list[RestaurantSummary]
    count: int
    applied_city: str | None
    applied_diet: list[Diet]
    applied_allergen_exclusions: list[str]


class MenuDish(BaseModel):
    id: str
    name: str
    price: Money
    diet_type: str
    is_jain: bool
    allergens: list[str]
    category: str | None
    prep_time_min: int | None
    spice_level: int | None
    rating: float | None
    is_available: bool
    safe_for_user: bool
    blocked_reasons: list[str]
    untrusted_vendor_description: str | None
    vendor_text_redacted: bool


class MenuResponse(BaseModel):
    restaurant: RestaurantSummary
    dishes: list[MenuDish]
    hidden_unsafe_count: int


class AddToCartRequest(StrictModel):
    dish_id: DishRef
    quantity: Quantity = 1
    replace_cart: bool = False
    set_quantity: bool = False


class UpdateCartItemRequest(StrictModel):
    quantity: Annotated[int, Field(ge=0, le=MAX_QUANTITY)]


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: Money
    quantity: int
    line_total: Money
    diet_type: str
    is_jain: bool


class CartView(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartLine]
    item_count: int
    subtotal: Money
    total_amount: Money
    requires_high_value_ack: bool


class PreviewOrderResponse(BaseModel):
    confirmation_id: uuid.UUID
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    subtotal: Money
    total_amount: Money
    eta_minutes: int
    delivery_address: str | None
    requires_high_value_ack: bool
    warning: str | None


class PlaceOrderRequest(StrictModel):
    confirmation_id: uuid.UUID
    confirm_high_value: bool = False


class PlaceOrderBody(PlaceOrderRequest):
    delivery_instructions: DeliveryInstructions = None


class StatusEvent(BaseModel):
    status: OrderStatus
    at: datetime


class OrderOut(BaseModel):
    order_id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    items: list[CartLine]
    subtotal: Money
    total_amount: Money
    status: OrderStatus
    status_history: list[StatusEvent]
    placed_at: datetime
    eta_minutes: int
    estimated_delivery_at: datetime
    delivery_address: str | None
    can_cancel: bool


class OrderDetail(OrderOut):
    delivery_instructions: str | None


class OrderList(BaseModel):
    orders: list[OrderDetail]


class FavoriteOut(BaseModel):
    restaurant_id: str
    restaurant_name: str
    city: str
    created_at: datetime


class FavoriteList(BaseModel):
    favorites: list[FavoriteOut]


class FavoriteState(BaseModel):
    restaurant_id: str
    is_favorite: bool


class UsualItem(BaseModel):
    dish_id: str
    name: str
    quantity: int


class UsualOrder(BaseModel):
    order_id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    order_count: int
    items: list[UsualItem]


class UsualOrderList(BaseModel):
    usuals: list[UsualOrder]


class ReorderRequest(StrictModel):
    replace_cart: bool = False


class SkippedItem(BaseModel):
    dish_id: str
    name: str
    code: str
    message: str


class ReorderResponse(BaseModel):
    cart: CartView
    added_count: int
    skipped: list[SkippedItem]


class SwapRequest(StrictModel):
    kind: SwapKind


class SwapOptions(BaseModel):
    dish_id: str
    kinds: list[SwapKind]


class SwapOptionList(BaseModel):
    options: list[SwapOptions]


class SwapResponse(BaseModel):
    cart: CartView
    replacement: CartLine | None


class SafeSwap(BaseModel):
    restaurant_id: str
    restaurant_name: str
    current: CartLine
    preference: SwapKind
    alternative: CartLine | None


class ComboQuery(StrictModel):
    budget: Annotated[Decimal, Field(ge=1, le=100_000, decimal_places=2)]
    people: Annotated[int, Field(ge=1, le=2)] = 1


class ComboOut(BaseModel):
    restaurant_id: str
    restaurant_name: str
    eta_minutes: int
    items: list[CartLine]
    total_amount: Money


class ComboList(BaseModel):
    city: str | None
    open_restaurants: int
    combos: list[ComboOut]


class ComboItem(StrictModel):
    dish_id: DishRef
    quantity: Quantity = 1


class AddComboRequest(StrictModel):
    items: Annotated[list[ComboItem], Field(min_length=1, max_length=4)]
    replace_cart: bool = False


class SafetyShield(BaseModel):
    city: str | None
    checked_count: int
    blocked_count: int
    diet_count: int
    allergen_count: int


class CurrentWeather(BaseModel):
    temperature_c: float
    condition: str
    mood: WeatherMood


class WeatherResponse(BaseModel):
    city: str | None
    weather: CurrentWeather | None


class CreateGroupOrderRequest(StrictModel):
    restaurant_id: RestaurantRef


class GroupItemRequest(StrictModel):
    participant_name: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    dish_id: DishRef
    quantity: Quantity = 1


class GroupLine(BaseModel):
    participant_name: str
    dish_id: str
    dish_name: str
    quantity: int
    line_total: Money


class OrderSplit(BaseModel):
    lines: list[GroupLine]
    unassigned_total: Money


class PublicGroupOrderOut(BaseModel):
    share_code: str
    restaurant_id: str
    restaurant_name: str
    status: GroupOrderStatus
    items: list[GroupLine]
    subtotal: Money


class PublicGroupDish(BaseModel):
    id: str
    name: str
    price: Money
    diet_type: str
    is_jain: bool
    category: str | None
    untrusted_vendor_description: str | None


class PublicGroupMenu(BaseModel):
    share_code: str
    restaurant_name: str
    status: GroupOrderStatus
    dishes: list[PublicGroupDish]


class GroupOrderOut(PublicGroupOrderOut):
    id: uuid.UUID


class HealthOut(BaseModel):
    status: str


class ReadyOut(HealthOut):
    database: str


class EmptyInput(StrictModel):
    pass


class GetMenuInput(StrictModel):
    restaurant_id: RestaurantRef
    include_unsafe: bool = False


class TrackOrderInput(StrictModel):
    order_id: uuid.UUID


class CancelOrderInput(StrictModel):
    order_id: uuid.UUID


class UpdateCartItemInput(StrictModel):
    dish_id: DishRef
    quantity: Annotated[int, Field(ge=0, le=MAX_QUANTITY)]


class ToolResult(BaseModel, Generic[T]):
    ok: bool
    data: T | None = None
    code: str | None = None
    message: str | None = None
    details: dict[str, Any] | None = None


class AgentProfile(BaseModel):
    name: str | None = None
    diet: Diet
    allergens: list[str]
    city: str | None
    address: str | None
    budget: Money | None
    lat: float | None
    lng: float | None


class ChatRequest(StrictModel):
    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CHAT_MESSAGE_CHARS),
    ]
    session_id: uuid.UUID | None = None
    language: ReplyLanguage | None = None


class ChatHistoryItem(BaseModel):
    role: ChatRole
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    meta: dict[str, Any] | None = None


class ChatSessionOut(BaseModel):
    id: uuid.UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class ChatSessionList(BaseModel):
    sessions: list[ChatSessionOut]


class ChatMessageOut(BaseModel):
    id: uuid.UUID
    role: ChatRole
    content: str
    created_at: datetime


class ChatMessageList(BaseModel):
    session_id: uuid.UUID
    messages: list[ChatMessageOut]
