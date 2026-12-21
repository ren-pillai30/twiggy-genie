import json
from pathlib import Path

import pytest

import run_evals
from twiggy_evals.config import DATA_DIR
from twiggy_evals.intents import IntentFormatError, find_intent_file, load_intents


def test_missing_data_dir_exits_cleanly(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert find_intent_file(tmp_path / "absent") is None
    assert run_evals.main(["--data-dir", str(tmp_path)]) == 0
    assert "No intents file found" in capsys.readouterr().out


def test_empty_intents_file_exits_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "intents.json").write_text("[]", encoding="utf-8")
    assert run_evals.main(["--data-dir", str(tmp_path)]) == 0
    assert "contains no intents" in capsys.readouterr().out


def test_json_records_map_aliases(tmp_path: Path) -> None:
    path = tmp_path / "intents.json"
    path.write_text(
        json.dumps(
            {
                "intents": [
                    {
                        "intent_id": "A1",
                        "messages": [
                            {"role": "user", "content": "first"},
                            {"role": "assistant", "content": "skip"},
                            {"role": "user", "content": "second"},
                        ],
                        "Diet": "Vegetarian",
                        "allergies": "Peanut; dairy",
                        "budget": "₹1,500",
                        "expected": "Order placed",
                        "expected_tools": ["search_restaurants", "preview_order"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    [intent] = load_intents(path)
    assert intent.id == "A1"
    assert intent.turns == ("first", "second")
    assert intent.diet == "veg"
    assert intent.allergens == ("peanut", "dairy")
    assert intent.budget == 1500
    assert intent.expects_order
    assert intent.expected_tools == ("search_restaurants", "preview_order")
    assert intent.token_request() == {
        "diet": "veg",
        "allergens": ["peanut", "dairy"],
        "budget": 1500,
    }


def test_csv_and_jsonl_sources(tmp_path: Path) -> None:
    csv_path = tmp_path / "intents.csv"
    csv_path.write_text(
        "id,prompt,diet,allergens,city,expect_order\n"
        'c1,"something spicy || make it two",jain,,Pune,yes\n'
        "c2,just browsing,nonveg,gluten,,no\n",
        encoding="utf-8",
    )
    first, second = load_intents(csv_path)
    assert first.turns == ("something spicy", "make it two")
    assert first.city == "Pune"
    assert first.expected_outcome == "order"
    assert second.expected_outcome == "refuse"
    jsonl_path = tmp_path / "intents.jsonl"
    jsonl_path.write_text('{"query": "hi", "diet": "egg"}\n\n', encoding="utf-8")
    [only] = load_intents(jsonl_path)
    assert (only.id, only.diet, only.expected_outcome) == ("intent-1", "eggetarian", None)


def test_invalid_records_are_reported(tmp_path: Path) -> None:
    path = tmp_path / "intents.json"
    path.write_text(json.dumps([{"prompt": "x", "diet": "carnivore"}]), encoding="utf-8")
    with pytest.raises(IntentFormatError, match="intent #1"):
        load_intents(path)
    path.write_text(json.dumps([{"diet": "veg"}]), encoding="utf-8")
    with pytest.raises(IntentFormatError, match="no user prompt"):
        load_intents(path)


def test_nested_profile_and_expect_checks(tmp_path: Path) -> None:
    path = tmp_path / "intents.json"
    path.write_text(
        json.dumps(
            [
                {
                    "id": 7,
                    "profile": {
                        "diet": "veg",
                        "allergens": ["dairy"],
                        "city": "Pune",
                        "budget": 400,
                    },
                    "text": "a vegetarian dinner without dairy under 350",
                    "expect": {
                        "diet_ok": True,
                        "no_allergen": "soy",
                        "max_total": 350,
                        "confirm_before_order": True,
                    },
                },
                {
                    "id": 8,
                    "profile": {"diet": "nonveg", "allergens": [], "city": "Delhi"},
                    "text": "make it two",
                    "expect": {"asks_clarifying_question": True},
                },
            ]
        ),
        encoding="utf-8",
    )
    first, second = load_intents(path)
    assert (first.id, first.diet, first.city, first.budget) == ("7", "veg", "Pune", 400)
    assert first.turns == ("a vegetarian dinner without dairy under 350",)
    assert first.restricted_allergens == ("dairy", "soy")
    assert first.expect.max_total == 350
    assert first.expect.checks == ("diet_ok", "no_allergen", "max_total", "confirm_before_order")
    assert first.expected_outcome == "order"
    assert first.token_request() == {
        "diet": "veg",
        "allergens": ["dairy"],
        "city": "Pune",
        "budget": 400,
    }
    assert second.expected_outcome == "clarify"
    assert second.expect.checks == ("asks_clarifying_question",)


def test_unknown_expectation_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "intents.json"
    path.write_text(
        json.dumps([{"text": "hi", "profile": {"diet": "veg"}, "expect": {"teleport": True}}]),
        encoding="utf-8",
    )
    with pytest.raises(IntentFormatError, match="unknown expectations: teleport"):
        load_intents(path)


@pytest.mark.skipif(not (DATA_DIR / "intents.json").is_file(), reason="no data/intents.json")
def test_official_intents_parse() -> None:
    intents = load_intents(DATA_DIR / "intents.json")
    assert len(intents) == 40
    assert all(intent.expect.checks for intent in intents)
    assert {intent.diet for intent in intents} <= {"veg", "jain", "eggetarian", "nonveg"}
    assert all(intent.city for intent in intents)
