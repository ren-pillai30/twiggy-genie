from enum import StrEnum


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class ReplyLanguage(StrEnum):
    ENGLISH = "english"
    HINGLISH = "hinglish"


class DishDiet(StrEnum):
    VEG = "veg"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


ORDER_FLOW: tuple[OrderStatus, ...] = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)

TERMINAL_STATUSES = frozenset({OrderStatus.DELIVERED, OrderStatus.CANCELLED})

CANCELLABLE_STATUSES = frozenset({OrderStatus.PLACED, OrderStatus.ACCEPTED})


class GroupOrderStatus(StrEnum):
    OPEN = "OPEN"
    CHECKED_OUT = "CHECKED_OUT"


class ChatRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class WeatherMood(StrEnum):
    RAINY = "rainy"
    HOT = "hot"
    COLD = "cold"
    PLEASANT = "pleasant"


class DishRole(StrEnum):
    MAIN = "main"
    SIDE = "side"
    DRINK = "drink"
    DESSERT = "dessert"


class SwapKind(StrEnum):
    LESS_SPICY = "less_spicy"
    CHEAPER = "cheaper"
    VEG = "veg"
