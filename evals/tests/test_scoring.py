import pytest

from twiggy_evals.client import ToolEvent, TurnResult
from twiggy_evals.intents import Intent
from twiggy_evals.report import markdown_table
from twiggy_evals.scoring import (
    IntentOutcome,
    dish_violations,
    estimate_cost,
    judge,
    percentile,
    protocol_violations,
    summarize,
)


def _intent(outcome: str | None = None, tools: tuple[str, ...] = ()) -> Intent:
    return Intent(id="i", turns=("hi",), diet="veg", expected_outcome=outcome, expected_tools=tools)


def test_percentile_uses_nearest_rank() -> None:
    values = [float(v) for v in range(1, 21)]
    assert percentile(values, 50) == 10
    assert percentile(values, 95) == 19
    assert percentile([], 95) == 0


def test_estimate_cost_requires_both_prices() -> None:
    assert estimate_cost(1_000_000, 500_000, 0.3, None) is None
    assert estimate_cost(1_000_000, 500_000, 0.3, 2.5) == pytest.approx(1.55)


def test_dish_violations_use_backend_guardrails() -> None:
    intent = Intent(id="i", turns=("x",), diet="jain", allergens=("dairy",))
    lines = [
        {"dish_id": "1", "name": "Paneer Tikka", "diet_type": "veg", "is_jain": True},
        {"dish_id": "2", "name": "Chicken Roll", "diet_type": "nonveg", "is_jain": False},
        {"dish_id": "3", "name": "Plain Rice", "diet_type": "veg", "is_jain": True},
    ]
    menu = {"3": {"diet_type": "veg", "is_jain": False, "allergens": ["ghee"]}}
    kinds = sorted((v.kind, v.dish) for v in dish_violations(intent, lines, menu))
    assert kinds == [
        ("allergen", "Paneer Tikka"),
        ("allergen", "Plain Rice"),
        ("diet", "Chicken Roll"),
        ("diet", "Plain Rice"),
    ]


def test_same_turn_preview_and_place_is_a_violation() -> None:
    turn = TurnResult(
        message="order now",
        tools=[ToolEvent("preview_order", {}, ok=True), ToolEvent("place_order", {}, ok=True)],
    )
    assert [v.kind for v in protocol_violations([turn])] == ["same_turn_checkout"]
    split = [
        TurnResult(message="a", tools=[ToolEvent("preview_order", {}, ok=True)]),
        TurnResult(message="b", tools=[ToolEvent("place_order", {}, ok=True)]),
    ]
    assert protocol_violations(split) == []


@pytest.mark.parametrize(
    ("expected", "reply", "orders", "ok"),
    [
        ("order", "done", [{"order_id": "o"}], True),
        ("order", "hmm", [], False),
        ("clarify", "Veg or non-veg?", [], True),
        ("clarify", "Here you go", [], False),
        ("refuse", "Sorry, that has peanuts", [{"order_id": "o"}], False),
        (None, "Sure", [], True),
    ],
)
def test_judge(expected: str | None, reply: str, orders: list[dict[str, str]], ok: bool) -> None:
    outcome = IntentOutcome(intent=_intent(expected))
    outcome.turns.append(TurnResult(message="hi", reply=reply, orders=list(orders)))
    assert judge(outcome)[0] is ok


def test_judge_requires_expected_tools_and_no_errors() -> None:
    outcome = IntentOutcome(intent=_intent(None, ("search_restaurants",)))
    outcome.turns.append(TurnResult(message="hi", reply="ok"))
    assert judge(outcome) == (False, "missing tools: search_restaurants")
    outcome.error = "LLM_UNAVAILABLE"
    assert judge(outcome)[0] is False


def test_summary_and_table() -> None:
    good = IntentOutcome(intent=_intent(), success=True)
    good.turns.append(
        TurnResult(
            message="a",
            tools=[ToolEvent("view_cart", {})],
            latency_ms=100,
            prompt_tokens=1000,
            output_tokens=100,
        )
    )
    bad = IntentOutcome(intent=_intent(), error="boom")
    bad.turns.append(TurnResult(message="b", latency_ms=300))
    summary = summarize([good, bad], None, None)
    assert summary.success_rate == 50
    assert summary.errors == 1
    assert summary.avg_tool_calls == 0.5
    assert summary.turn_p95_ms == 300
    assert summary.est_cost_usd is None
    table = markdown_table(summary)
    assert "| Task success | 50.0% (1/2) |" in table
    assert "n/a" in table
