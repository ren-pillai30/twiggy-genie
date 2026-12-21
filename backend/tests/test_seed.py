import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.models import Dish, Restaurant
from app.seed import load, run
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
