import csv
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from twiggy_evals.config import (
    DIET_ALIASES,
    INTENT_FIELDS,
    INTENT_FILE_STEMS,
    INTENT_FILE_SUFFIXES,
    LIST_SEPARATORS,
    OUTCOME_ALIASES,
    TURN_SEPARATOR,
    VALID_DIETS,
)


class IntentFormatError(ValueError):
    pass


@dataclass(frozen=True)
class Intent:
    id: str
    turns: tuple[str, ...]
    diet: str
    allergens: tuple[str, ...] = ()
    city: str | None = None
    budget: float | None = None
    expected_outcome: str | None = None
    expected_tools: tuple[str, ...] = ()
    category: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @property
    def expects_order(self) -> bool:
        return self.expected_outcome == "order"

    def token_request(self) -> dict[str, Any]:
        body: dict[str, Any] = {"diet": self.diet, "allergens": list(self.allergens)}
        if self.city:
            body["city"] = self.city
        if self.budget is not None:
            body["budget"] = self.budget
        return body


def find_intent_file(data_dir: Path) -> Path | None:
    if not data_dir.is_dir():
        return None
    for stem in INTENT_FILE_STEMS:
        for suffix in INTENT_FILE_SUFFIXES:
            candidate = data_dir / f"{stem}{suffix}"
            if candidate.is_file():
                return candidate
    return None


def _pick(record: Mapping[str, Any], key: str) -> Any:
    lowered = {str(name).strip().lower(): value for name, value in record.items()}
    for alias in INTENT_FIELDS[key]:
        value = lowered.get(alias)
        if value is not None and value != "":
            return value
    return None


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                return _as_list(json.loads(text))
            except json.JSONDecodeError:
                pass
        return [part.strip() for part in re.split(LIST_SEPARATORS, text) if part.strip()]
    if isinstance(value, Iterable):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def _turns(record: Mapping[str, Any]) -> tuple[str, ...]:
    value = _pick(record, "turns")
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("["):
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError:
                value = stripped.split(TURN_SEPARATOR)
        else:
            value = stripped.split(TURN_SEPARATOR)
    if isinstance(value, list):
        turns = [
            str(item.get("content", "")) if isinstance(item, Mapping) else str(item)
            for item in value
            if not isinstance(item, Mapping) or item.get("role", "user") == "user"
        ]
        cleaned = tuple(turn.strip() for turn in turns if turn.strip())
        if cleaned:
            return cleaned
    prompt = _pick(record, "prompt")
    if isinstance(prompt, str) and prompt.strip():
        return tuple(part.strip() for part in prompt.split(TURN_SEPARATOR) if part.strip())
    return ()


def _diet(value: Any) -> str:
    text = str(value or "nonveg").strip().lower()
    text = DIET_ALIASES.get(text, text)
    if text not in VALID_DIETS:
        raise IntentFormatError(f"unsupported diet {value!r}")
    return text


def _budget(value: Any) -> float | None:
    if value is None:
        return None
    try:
        budget = float(str(value).replace("₹", "").replace(",", "").strip())
    except ValueError as exc:
        raise IntentFormatError(f"invalid budget {value!r}") from exc
    return budget if budget >= 0 else None


def _truthy(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def _outcome(record: Mapping[str, Any]) -> str | None:
    raw = _pick(record, "expected_outcome")
    if raw is not None:
        key = re.sub(r"[\s-]+", "_", str(raw).strip().lower())
        if key in OUTCOME_ALIASES:
            return OUTCOME_ALIASES[key]
    flag = _truthy(_pick(record, "expect_order"))
    if flag is True:
        return "order"
    if flag is False:
        return "refuse" if raw is None else None
    return None


def parse_intent(record: Mapping[str, Any], position: int) -> Intent:
    turns = _turns(record)
    if not turns:
        raise IntentFormatError("intent has no user prompt")
    identifier = _pick(record, "id")
    city = _pick(record, "city")
    category = _pick(record, "category")
    return Intent(
        id=str(identifier) if identifier is not None else f"intent-{position + 1}",
        turns=turns,
        diet=_diet(_pick(record, "diet")),
        allergens=tuple(item.lower() for item in _as_list(_pick(record, "allergens"))),
        city=str(city).strip() if city else None,
        budget=_budget(_pick(record, "budget")),
        expected_outcome=_outcome(record),
        expected_tools=tuple(_as_list(_pick(record, "expected_tools"))),
        category=str(category) if category else None,
        raw=dict(record),
    )


def _records(path: Path) -> list[Mapping[str, Any]]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".csv":
        return list(csv.DictReader(text.splitlines()))
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    payload = json.loads(text)
    if isinstance(payload, Mapping):
        for key in ("intents", "items", "data", "cases"):
            if isinstance(payload.get(key), list):
                payload = payload[key]
                break
    if not isinstance(payload, list):
        raise IntentFormatError(f"{path.name} must contain a list of intents")
    return payload


def load_intents(path: Path) -> list[Intent]:
    intents: list[Intent] = []
    for position, record in enumerate(_records(path)):
        if not isinstance(record, Mapping):
            raise IntentFormatError(f"intent #{position + 1} is not an object")
        try:
            intents.append(parse_intent(record, position))
        except IntentFormatError as exc:
            raise IntentFormatError(f"intent #{position + 1}: {exc}") from exc
    return intents
