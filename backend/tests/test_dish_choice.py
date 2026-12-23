import uuid
from decimal import Decimal
from typing import Any

import pytest

from app.dish_choice import best_combo, dish_role, pick_swap, swap_kinds
from app.enums import DishRole, SwapKind
from app.models import Dish


def make(name: str, price: int = 200, **overrides: Any) -> Dish:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "external_id": name,
        "name": name,
        "price": Decimal(price),
        "diet_type": "veg",
        "spice_level": 2,
        "rating": 4.0,
        "is_jain": False,
        "allergens": [],
    }
    return Dish(**(values | overrides))


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("Masala Dosa (Large)", DishRole.MAIN),
        ("Medu Vada", DishRole.SIDE),
        ("Sweet Lassi", DishRole.DRINK),
        ("Gulab Jamun", DishRole.DESSERT),
    ],
)
def test_roles_come_from_the_dish_name(name: str, role: DishRole) -> None:
    assert dish_role(make(name)) is role


def test_combo_stays_in_budget_and_scales_mains_with_people() -> None:
    dishes = [make("Dosa", 200, rating=4.9), make("Upma", 100), make("Medu Vada", 80)]
    one = best_combo(dishes, Decimal(280), 1)
    two = best_combo(dishes, Decimal(280), 2)
    assert one is not None
    assert two is not None
    assert ([(d.name, q) for d, q in one.picks], one.total) == (
        [("Dosa", 1), ("Medu Vada", 1)],
        Decimal(280),
    )
    assert ([(d.name, q) for d, q in two.picks], two.total) == (
        [("Upma", 2), ("Medu Vada", 1)],
        Decimal(280),
    )
    assert best_combo(dishes, Decimal(179), 1) is None


def test_combo_needs_a_main_and_a_side_or_drink() -> None:
    assert best_combo([make("Dosa"), make("Gulab Jamun")], Decimal(5000), 1) is None
    assert best_combo([make("Medu Vada")], Decimal(5000), 1) is None


def test_swap_chips_only_appear_when_they_make_sense() -> None:
    assert swap_kinds(make("Dosa", spice_level=1)) == [SwapKind.CHEAPER]
    assert swap_kinds(make("Curry", spice_level=4, diet_type="nonveg")) == [
        SwapKind.LESS_SPICY,
        SwapKind.CHEAPER,
        SwapKind.VEG,
    ]


def test_swap_prefers_a_similar_dish_and_ignores_unknown_spice() -> None:
    current = make("Chicken Biryani", 300, spice_level=4, diet_type="nonveg")
    options = [
        make("Rice Bowl", 300, spice_level=1),
        make("Mystery Biryani", 300, spice_level=None),
        make("Veg Biryani", 350, spice_level=2),
        make("Hot Biryani", 200, spice_level=5),
    ]
    mild = pick_swap(SwapKind.LESS_SPICY, current, options)
    cheap = pick_swap(SwapKind.CHEAPER, current, options)
    veg = pick_swap(SwapKind.VEG, current, options)
    assert mild is not None
    assert mild.name == "Veg Biryani"
    assert cheap is not None
    assert cheap.name == "Hot Biryani"
    assert veg is not None
    assert veg.diet_type == "veg"


def test_swap_never_moves_a_veg_dish_to_a_less_strict_diet() -> None:
    cheaper_chicken = make("Chicken Rice", 50, diet_type="nonveg")
    assert pick_swap(SwapKind.CHEAPER, make("Veg Rice"), [cheaper_chicken]) is None
