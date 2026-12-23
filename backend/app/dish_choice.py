import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import product

from app.enums import DishDiet, DishRole, SwapKind
from app.models import Dish

SPICY_FROM = 2

ROLE_WORDS: tuple[tuple[DishRole, frozenset[str]], ...] = (
    (
        DishRole.DRINK,
        frozenset(
            {
                "lassi",
                "chai",
                "tea",
                "coffee",
                "juice",
                "shake",
                "soda",
                "buttermilk",
                "chaas",
                "sharbat",
            }
        ),
    ),
    (
        DishRole.DESSERT,
        frozenset(
            {
                "jamun",
                "rasmalai",
                "custard",
                "brownie",
                "chikki",
                "kheer",
                "halwa",
                "kulfi",
                "cake",
                "sundae",
                "jalebi",
            }
        ),
    ),
    (
        DishRole.SIDE,
        frozenset(
            {
                "vada",
                "chaat",
                "puri",
                "salad",
                "manchurian",
                "fry",
                "fries",
                "jeera",
                "paratha",
                "naan",
                "roti",
                "raita",
                "soup",
                "papad",
                "samosa",
                "pakora",
                "dabeli",
                "chilli",
            }
        ),
    ),
)
COMBO_SIDES = frozenset({DishRole.SIDE, DishRole.DRINK})
DIET_STRICTNESS = {DishDiet.VEG: 0, DishDiet.EGGETARIAN: 1, DishDiet.NONVEG: 2}

_VARIANT = re.compile(r"\([^()]*\)")
_WORD = re.compile(r"[a-z]+")


def _name_words(dish: Dish) -> frozenset[str]:
    return frozenset(_WORD.findall(_VARIANT.sub(" ", dish.name.lower())))


def dish_role(dish: Dish) -> DishRole:
    words = _name_words(dish)
    return next((role for role, terms in ROLE_WORDS if words & terms), DishRole.MAIN)


@dataclass(frozen=True)
class Combo:
    main: Dish
    side: Dish
    people: int

    @property
    def picks(self) -> list[tuple[Dish, int]]:
        return [(self.main, self.people), (self.side, 1)]

    @property
    def total(self) -> Decimal:
        return self.main.price * self.people + self.side.price

    @property
    def rank(self) -> tuple[float, Decimal, str, str]:
        score = (self.main.rating or 0) + (self.side.rating or 0)
        return (-score, -self.total, self.main.external_id, self.side.external_id)


def best_combo(dishes: Iterable[Dish], budget: Decimal, people: int) -> Combo | None:
    roles = [(dish, dish_role(dish)) for dish in dishes]
    mains = [dish for dish, role in roles if role is DishRole.MAIN]
    sides = [dish for dish, role in roles if role in COMBO_SIDES]
    combos = (Combo(main, side, people) for main, side in product(mains, sides))
    return min(
        (combo for combo in combos if combo.total <= budget),
        key=lambda combo: combo.rank,
        default=None,
    )


def swap_kinds(dish: Dish) -> list[SwapKind]:
    kinds = [SwapKind.CHEAPER]
    if dish.spice_level is not None and dish.spice_level >= SPICY_FROM:
        kinds.insert(0, SwapKind.LESS_SPICY)
    if dish.diet_type != DishDiet.VEG.value:
        kinds.append(SwapKind.VEG)
    return kinds


def _qualifies(kind: SwapKind, current: Dish, option: Dish) -> bool:
    if kind is SwapKind.CHEAPER:
        return option.price < current.price
    if kind is SwapKind.VEG:
        return option.diet_type == DishDiet.VEG.value != current.diet_type
    return (
        current.spice_level is not None
        and option.spice_level is not None
        and option.spice_level < current.spice_level
    )


def pick_swap(kind: SwapKind, current: Dish, safe_options: Sequence[Dish]) -> Dish | None:
    words = _name_words(current)
    role = dish_role(current)
    strictness = DIET_STRICTNESS[DishDiet(current.diet_type)]

    def rank(option: Dish) -> tuple[bool, int, Decimal, float, str]:
        price = option.price if kind is SwapKind.CHEAPER else abs(option.price - current.price)
        return (
            dish_role(option) is not role,
            -len(words & _name_words(option)),
            price,
            -(option.rating or 0),
            option.external_id,
        )

    return min(
        (
            option
            for option in safe_options
            if option.id != current.id
            and DIET_STRICTNESS[DishDiet(option.diet_type)] <= strictness
            and (dish_role(option) is DishRole.DESSERT) == (role is DishRole.DESSERT)
            and _qualifies(kind, current, option)
        ),
        key=rank,
        default=None,
    )
