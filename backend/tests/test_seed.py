import json
from datetime import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.config import PROJECT_DIR
from app.models import Dish, Restaurant
from app.seed import load, run, to_hours
from tests.conftest import make_settings


async def test_seed_exits_cleanly_when_data_dir_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = await run(make_settings(data_dir=tmp_path))
    assert exit_code == 0
    assert "No seed files found" in capsys.readouterr().out


async def test_seed_maps_fields_and_upserts(tmp_path: Path, app: FastAPI) -> None:
    restaurants = [
        {
            "Restaurant_ID": "R1",
            "Name": "Spice Route",
            "City": "  new delhi ",
            "Latitude": "28.61",
            "Longitude": "77.20",
            "Cuisine": "North Indian, Mughlai",
            "Rating": "4.4",
            "Is_Open": "yes",
            "Open_Time": "10:00 AM",
            "Close_Time": "23:30",
            "menu": [
                {"id": "D1", "name": "Jain Paneer", "price": "₹249", "diet": "Jain"},
                {"id": "D2", "name": "Egg Curry", "price": 180, "diet_type": "egg"},
                {"name": "Bad Row", "price": 10, "diet": "mystery"},
            ],
        }
    ]
    (tmp_path / "restaurants.json").write_text(json.dumps(restaurants), encoding="utf-8")
    (tmp_path / "dishes.csv").write_text(
        "dish_id,restaurant_id,dish_name,price,is_veg,allergens\n"
        "D3,R1,Masala Peanuts,99,true,peanut|salt\n"
        "D4,UNKNOWN,Orphan,50,true,\n",
        encoding="utf-8",
    )
    async with app.state.db.sessionmaker() as session:
        report = await load(session, tmp_path)
        assert report.inserted == {"restaurants": 1, "dishes": 3}
        assert report.skipped == {"dishes": 2}
        again = await load(session, tmp_path)
        assert again.updated == {"restaurants": 1, "dishes": 3}
        restaurant = (await session.scalars(select(Restaurant))).one()
        dishes = {dish.external_id: dish for dish in (await session.scalars(select(Dish))).all()}
    assert restaurant.city == "New Delhi"
    assert restaurant.cuisines == ["north indian", "mughlai"]
    assert restaurant.open_time is not None
    assert restaurant.open_time.hour == 10
    assert dishes["D1"].diet_type == "veg"
    assert dishes["D1"].is_jain is True
    assert str(dishes["D1"].price) == "249.00"
    assert dishes["D2"].diet_type == "eggetarian"
    assert dishes["D3"].allergens == ["peanut", "salt"]


async def test_seed_prefers_json_and_maps_dataset_fields(tmp_path: Path, app: FastAPI) -> None:
    restaurant = {
        "id": "R900",
        "name": "Night Owl",
        "city": "Pune",
        "cuisine": "Biryani",
        "description": "Late biryani.",
        "lat": 18.52,
        "lng": 73.85,
        "rating": 4.1,
        "open_hours": "18:00-02:00",
        "is_open": True,
        "price_band": 3,
    }
    dish = {
        "id": "D9000",
        "restaurant_id": "R900",
        "name": "Egg Biryani",
        "veg_type": "egg",
        "jain_friendly": False,
        "spice_level": 0,
        "allergens": ["egg", "dairy"],
        "price": 260,
        "prep_minutes": 22,
        "rating": 4.4,
    }
    (tmp_path / "restaurants.json").write_text(json.dumps([restaurant]), encoding="utf-8")
    (tmp_path / "restaurants.csv").write_text("id,name,city\nR901,Ghost,Pune\n", encoding="utf-8")
    (tmp_path / "dishes.json").write_text(json.dumps([dish]), encoding="utf-8")
    (tmp_path / "dishes.csv").write_text("id,restaurant_id,name,price\n", encoding="utf-8")
    async with app.state.db.sessionmaker() as session:
        report = await load(session, tmp_path)
        assert report.files == ["restaurants.json", "dishes.json"]
        assert report.inserted == {"restaurants": 1, "dishes": 1}
        assert report.skipped == {}
        saved = (await session.scalars(select(Restaurant))).one()
        saved_dish = (await session.scalars(select(Dish))).one()
    assert (saved.open_time, saved.close_time) == (time(18, 0), time(2, 0))
    assert saved.price_band == 3
    assert saved.cuisines == ["biryani"]
    assert saved_dish.diet_type == "eggetarian"
    assert saved_dish.prep_time_min == 22
    assert saved_dish.spice_level == 0
    assert saved_dish.rating == 4.4
    assert saved_dish.allergens == ["egg", "dairy"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10:00-23:00", (time(10, 0), time(23, 0))),
        ("9 AM to 11:30 PM", (time(9, 0), time(23, 30))),
    ],
)
def test_to_hours_parses_ranges(raw: str, expected: tuple[time, time]) -> None:
    assert to_hours(raw) == expected


def test_to_hours_rejects_malformed() -> None:
    with pytest.raises(ValueError, match="invalid hours"):
        to_hours("always")


@pytest.mark.skipif(not (PROJECT_DIR / "data" / "restaurants.json").is_file(), reason="no data/")
async def test_official_dataset_seeds_completely_and_idempotently(app: FastAPI) -> None:
    data_dir = PROJECT_DIR / "data"
    async with app.state.db.sessionmaker() as session:
        first = await load(session, data_dir)
        second = await load(session, data_dir)
        r001 = await session.scalar(select(Restaurant).where(Restaurant.external_id == "R001"))
        d0001 = await session.scalar(select(Dish).where(Dish.external_id == "D0001"))
    assert first.inserted == {"restaurants": 120, "dishes": 3000}
    assert first.skipped == {}
    assert second.inserted == {}
    assert second.updated == {"restaurants": 120, "dishes": 3000}
    assert r001 is not None
    assert r001.open_time is not None
    assert d0001 is not None
    assert d0001.restaurant_id == r001.id
    assert d0001.prep_time_min is not None
