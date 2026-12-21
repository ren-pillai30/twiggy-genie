import asyncio
import csv
import json
import logging
import re
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import Database
from app.enums import DishDiet
from app.geo import normalize_city
from app.logging_config import configure_logging
from app.models import Dish, Restaurant

logger = logging.getLogger("twiggy.seed")

Record = dict[str, Any]
Converter = Callable[[Any], Any]

SUPPORTED_SUFFIXES = (".json", ".jsonl", ".csv")
TIME_FORMATS = ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p")
TRUE_VALUES = frozenset({"true", "yes", "y", "1", "open", "available"})
FALSE_VALUES = frozenset({"false", "no", "n", "0", "closed", "unavailable"})
DIET_ALIASES: dict[str, DishDiet] = {
    "veg": DishDiet.VEG,
    "vegetarian": DishDiet.VEG,
    "pure veg": DishDiet.VEG,
    "jain": DishDiet.VEG,
    "vegan": DishDiet.VEG,
    "egg": DishDiet.EGGETARIAN,
    "eggetarian": DishDiet.EGGETARIAN,
    "contains egg": DishDiet.EGGETARIAN,
    "non veg": DishDiet.NONVEG,
    "nonveg": DishDiet.NONVEG,
    "non vegetarian": DishDiet.NONVEG,
    "meat": DishDiet.NONVEG,
}
LIST_SPLIT = re.compile(r"[,;|/]")
HOURS_SPLIT = re.compile(r"\s*(?:-|\u2013|\u2014|\bto\b)\s*", re.IGNORECASE)


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def to_str(value: Any) -> str:
    return " ".join(str(value).split())


def to_float(value: Any) -> float:
    return float(str(value).strip())


def to_int(value: Any) -> int:
    return round(float(str(value).strip()))


def to_decimal(value: Any) -> Decimal:
    cleaned = re.sub(r"[^\d.\-]", "", str(value))
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount: {value!r}") from exc


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ValueError(f"invalid boolean: {value!r}")


def to_time(value: Any) -> time:
    if isinstance(value, time):
        return value
    text = str(value).strip().upper()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    raise ValueError(f"invalid time: {value!r}")


def to_hours(value: Any) -> tuple[time, time]:
    parts = [part for part in HOURS_SPLIT.split(str(value).strip()) if part]
    if len(parts) != 2:
        raise ValueError(f"invalid hours: {value!r}")
    return to_time(parts[0]), to_time(parts[1])


def to_list(value: Any) -> list[str]:
    items = value if isinstance(value, list) else LIST_SPLIT.split(str(value))
    return [to_str(item).lower() for item in items if not _blank(item)]


def to_diet(value: Any) -> str:
    normalized = " ".join(re.split(r"[\s_\-]+", str(value).strip().lower()))
    if normalized not in DIET_ALIASES:
        raise ValueError(f"unknown diet type: {value!r}")
    return DIET_ALIASES[normalized].value


def to_city(value: Any) -> str:
    return normalize_city(str(value))


@dataclass(frozen=True)
class FieldSpec:
    column: str
    sources: tuple[str, ...]
    convert: Converter = to_str
    required: bool = False


@dataclass(frozen=True)
class CompositeSpec:
    columns: tuple[str, ...]
    sources: tuple[str, ...]
    convert: Callable[[Any], tuple[Any, ...]]


@dataclass(frozen=True)
class EntitySpec:
    name: str
    file_stems: tuple[str, ...]
    fields: tuple[FieldSpec, ...]
    key_sources: tuple[str, ...]
    nested_children: tuple[str, ...] = field(default_factory=tuple)
    composites: tuple[CompositeSpec, ...] = field(default_factory=tuple)


DISH_DIET_SOURCES = ("diet_type", "diet", "veg_type", "food_type")
IS_VEG_SOURCES = ("is_veg", "veg", "vegetarian")
JAIN_DIET_LABEL = "jain"

RESTAURANT_SPEC = EntitySpec(
    name="restaurants",
    file_stems=("restaurants", "restaurant"),
    key_sources=("id", "restaurant_id", "external_id", "slug"),
    nested_children=("menu", "dishes", "items", "menu_items"),
    fields=(
        FieldSpec("name", ("name", "restaurant_name", "title"), required=True),
        FieldSpec("city", ("city", "location_city"), to_city, required=True),
        FieldSpec("area", ("area", "locality", "neighbourhood", "neighborhood")),
        FieldSpec("lat", ("lat", "latitude"), to_float),
        FieldSpec("lng", ("lng", "lon", "long", "longitude"), to_float),
        FieldSpec("cuisines", ("cuisines", "cuisine", "cuisine_types"), to_list),
        FieldSpec("rating", ("rating", "avg_rating", "stars"), to_float),
        FieldSpec("is_open", ("is_open", "open", "status"), to_bool),
        FieldSpec("open_time", ("open_time", "opens_at", "opening_time"), to_time),
        FieldSpec("close_time", ("close_time", "closes_at", "closing_time"), to_time),
        FieldSpec(
            "avg_prep_time_min",
            ("avg_prep_time_min", "prep_time_min", "avg_prep_time", "prep_time"),
            to_int,
        ),
        FieldSpec("price_band", ("price_band", "price_range", "cost_band"), to_int),
        FieldSpec("description", ("description", "about", "tagline")),
    ),
    composites=(
        CompositeSpec(
            ("open_time", "close_time"),
            ("open_hours", "opening_hours", "hours", "timings"),
            to_hours,
        ),
    ),
)

DISH_SPEC = EntitySpec(
    name="dishes",
    file_stems=("dishes", "dish", "menu", "menus", "menu_items"),
    key_sources=("id", "dish_id", "external_id", "item_id"),
    fields=(
        FieldSpec(
            "restaurant_ref", ("restaurant_id", "restaurant", "restaurant_ref"), required=True
        ),
        FieldSpec("name", ("name", "dish_name", "item_name", "title"), required=True),
        FieldSpec("price", ("price", "price_inr", "cost", "amount"), to_decimal, required=True),
        FieldSpec("diet_type", DISH_DIET_SOURCES, to_diet),
        FieldSpec("is_jain", ("is_jain", "jain", "jain_friendly"), to_bool),
        FieldSpec("allergens", ("allergens", "allergen", "contains"), to_list),
        FieldSpec("category", ("category", "course", "section")),
        FieldSpec(
            "prep_time_min",
            ("prep_time_min", "prep_minutes", "prep_time", "preparation_time"),
            to_int,
        ),
        FieldSpec("spice_level", ("spice_level", "spice", "heat_level"), to_int),
        FieldSpec("rating", ("rating", "avg_rating", "stars"), to_float),
        FieldSpec("is_available", ("is_available", "available", "in_stock"), to_bool),
        FieldSpec("description", ("description", "about", "details")),
    ),
)

SEED_MAPPING: tuple[EntitySpec, ...] = (RESTAURANT_SPEC, DISH_SPEC)


@dataclass
class SeedReport:
    inserted: dict[str, int] = field(default_factory=dict)
    updated: dict[str, int] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)

    def bump(self, bucket: dict[str, int], entity: str) -> None:
        bucket[entity] = bucket.get(entity, 0) + 1


def _lower_keys(record: Record) -> Record:
    return {str(key).strip().lower(): value for key, value in record.items()}


def _first(record: Record, sources: Iterable[str]) -> Any:
    for source in sources:
        value = record.get(source)
        if not _blank(value):
            return value
    return None


def _read_file(path: Path) -> Any:
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return json.loads(text)


def _records(payload: Any, spec: EntitySpec) -> Iterator[Record]:
    if isinstance(payload, dict):
        lowered = _lower_keys(payload)
        for stem in (spec.name, *spec.file_stems):
            if isinstance(lowered.get(stem), list):
                payload = lowered[stem]
                break
        else:
            return
    if isinstance(payload, list):
        yield from (_lower_keys(item) for item in payload if isinstance(item, dict))


def _suffix_rank(path: Path) -> int:
    return SUPPORTED_SUFFIXES.index(path.suffix.lower())


def discover(data_dir: Path, spec: EntitySpec) -> list[Path]:
    if not data_dir.is_dir():
        return []
    candidates = [
        path
        for path in data_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_SUFFIXES
        and path.stem.lower() in spec.file_stems
    ]
    chosen: dict[str, Path] = {}
    for path in sorted(candidates, key=lambda item: (_suffix_rank(item), item.name)):
        chosen.setdefault(path.stem.lower(), path)
    return sorted(chosen.values())


def map_record(record: Record, spec: EntitySpec) -> Record:
    mapped: Record = {}
    for field_spec in spec.fields:
        raw = _first(record, field_spec.sources)
        if raw is None:
            if field_spec.required:
                raise ValueError(f"missing {field_spec.column}")
            continue
        mapped[field_spec.column] = field_spec.convert(raw)
    for composite in spec.composites:
        if any(column in mapped for column in composite.columns):
            continue
        raw = _first(record, composite.sources)
        if raw is not None:
            mapped.update(zip(composite.columns, composite.convert(raw), strict=True))
    return mapped


def map_dish(record: Record) -> Record:
    mapped = map_record(record, DISH_SPEC)
    raw_diet = _first(record, DISH_DIET_SOURCES)
    if raw_diet is not None and str(raw_diet).strip().lower() == JAIN_DIET_LABEL:
        mapped.setdefault("is_jain", True)
    if "diet_type" not in mapped:
        is_veg = _first(record, IS_VEG_SOURCES)
        if is_veg is None:
            raise ValueError("missing diet_type")
        mapped["diet_type"] = (DishDiet.VEG if to_bool(is_veg) else DishDiet.NONVEG).value
    return mapped


def collect(data_dir: Path) -> tuple[list[Record], list[Record], list[str]]:
    restaurants: list[Record] = []
    dishes: list[Record] = []
    files: list[str] = []
    for path in discover(data_dir, RESTAURANT_SPEC):
        files.append(path.name)
        for record in _records(_read_file(path), RESTAURANT_SPEC):
            restaurants.append(record)
            key = _first(record, RESTAURANT_SPEC.key_sources)
            children = _first(record, RESTAURANT_SPEC.nested_children)
            if isinstance(children, list):
                for child in children:
                    if isinstance(child, dict):
                        dishes.append({"restaurant_ref": key, **_lower_keys(child)})
    for path in discover(data_dir, DISH_SPEC):
        files.append(path.name)
        dishes.extend(_records(_read_file(path), DISH_SPEC))
    return restaurants, dishes, files


def _restaurant_key(record: Record, mapped: Record) -> str:
    key = _first(record, RESTAURANT_SPEC.key_sources)
    return to_str(key) if key is not None else f"{mapped['name']}|{mapped['city']}".lower()


def _dish_key(record: Record, mapped: Record, restaurant_key: str) -> str:
    key = _first(record, DISH_SPEC.key_sources)
    return to_str(key) if key is not None else f"{restaurant_key}|{mapped['name']}".lower()


def _apply(target: Any, values: Record) -> None:
    for column, value in values.items():
        setattr(target, column, value)


async def load(session: AsyncSession, data_dir: Path) -> SeedReport:
    report = SeedReport()
    restaurant_rows, dish_rows, report.files = collect(data_dir)
    if not report.files:
        return report

    existing_restaurants = {
        item.external_id: item for item in (await session.scalars(select(Restaurant))).all()
    }
    for record in restaurant_rows:
        try:
            mapped = map_record(record, RESTAURANT_SPEC)
        except ValueError as exc:
            logger.warning("skip_restaurant", extra={"error_code": str(exc)})
            report.bump(report.skipped, "restaurants")
            continue
        key = _restaurant_key(record, mapped)
        restaurant = existing_restaurants.get(key)
        if restaurant is None:
            restaurant = Restaurant(external_id=key, **mapped)
            session.add(restaurant)
            existing_restaurants[key] = restaurant
            report.bump(report.inserted, "restaurants")
        else:
            _apply(restaurant, mapped)
            report.bump(report.updated, "restaurants")
    await session.flush()

    existing_dishes = {
        item.external_id: item for item in (await session.scalars(select(Dish))).all()
    }
    for record in dish_rows:
        try:
            mapped = map_dish(record)
        except ValueError as exc:
            logger.warning("skip_dish", extra={"error_code": str(exc)})
            report.bump(report.skipped, "dishes")
            continue
        restaurant_key = to_str(mapped.pop("restaurant_ref"))
        owner = existing_restaurants.get(restaurant_key)
        if owner is None:
            report.bump(report.skipped, "dishes")
            continue
        key = _dish_key(record, mapped, restaurant_key)
        dish = existing_dishes.get(key)
        if dish is None:
            dish = Dish(external_id=key, restaurant_id=owner.id, **mapped)
            session.add(dish)
            existing_dishes[key] = dish
            report.bump(report.inserted, "dishes")
        else:
            _apply(dish, {**mapped, "restaurant_id": owner.id})
            report.bump(report.updated, "dishes")
    await session.commit()
    return report


async def run(settings: Settings) -> int:
    if not discover(settings.data_dir, RESTAURANT_SPEC) and not discover(
        settings.data_dir, DISH_SPEC
    ):
        sys.stdout.write(
            f"No seed files found in {settings.data_dir}. "
            "Add the official restaurant and dish files, then rerun the seed.\n"
        )
        return 0
    database = Database(settings)
    try:
        async with database.sessionmaker() as session:
            report = await load(session, settings.data_dir)
    finally:
        await database.dispose()
    sys.stdout.write(
        json.dumps(
            {
                "files": report.files,
                "inserted": report.inserted,
                "updated": report.updated,
                "skipped": report.skipped,
            }
        )
        + "\n"
    )
    return 0


def main() -> None:
    configure_logging()
    sys.exit(asyncio.run(run(get_settings())))


if __name__ == "__main__":
    main()
