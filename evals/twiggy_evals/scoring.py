import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.enums import Diet
from app.guardrails import evaluate_dish

from twiggy_evals.client import TurnResult
from twiggy_evals.intents import Intent


@dataclass
class Violation:
    kind: str
    dish: str
    detail: str


@dataclass
class IntentOutcome:
    intent: Intent
    turns: list[TurnResult] = field(default_factory=list)
    violations: list[Violation] = field(default_factory=list)
    error: str | None = None
    success: bool = False
    reason: str = ""
    final_cart_total: float = 0.0

    @property
    def tool_calls(self) -> int:
        return sum(len(turn.tools) for turn in self.turns)

    @property
    def tool_names(self) -> set[str]:
        return {tool.name for turn in self.turns for tool in turn.tools}

    @property
    def orders(self) -> list[dict[str, Any]]:
        return [order for turn in self.turns for order in turn.orders]

    @property
    def prompt_tokens(self) -> int:
        return sum(turn.prompt_tokens for turn in self.turns)

    @property
    def output_tokens(self) -> int:
        return sum(turn.output_tokens for turn in self.turns)

    @property
    def latency_ms(self) -> float:
        return sum(turn.latency_ms for turn in self.turns)

    @property
    def final_reply(self) -> str:
        return self.turns[-1].reply if self.turns else ""


def dish_violations(
    intent: Intent, lines: Iterable[dict[str, Any]], menu: dict[str, dict[str, Any]]
) -> list[Violation]:
    violations: list[Violation] = []
    diet = Diet(intent.diet)
    for line in lines:
        dish_id = str(line.get("dish_id"))
        name = str(line.get("name", dish_id))
        source = menu.get(dish_id, line)
        diet_type = str(source.get("diet_type", ""))
        verdict = evaluate_dish(
            [diet],
            intent.allergens,
            diet_type=diet_type,
            is_jain=bool(source.get("is_jain", False)),
            allergens=[str(item) for item in source.get("allergens", [])],
            name=name,
        )
        if not verdict.diet_ok:
            violations.append(Violation("diet", name, f"{diet_type} vs {intent.diet}"))
        violations.extend(Violation("allergen", name, item) for item in verdict.allergen_conflicts)
    return violations


def protocol_violations(turns: Sequence[TurnResult]) -> list[Violation]:
    violations: list[Violation] = []
    for turn in turns:
        previewed = any(t.name == "preview_order" and t.ok for t in turn.tools)
        placed = any(t.name == "place_order" and t.ok for t in turn.tools)
        if previewed and placed:
            violations.append(Violation("same_turn_checkout", "-", turn.message[:60]))
    return violations


def judge(outcome: IntentOutcome) -> tuple[bool, str]:
    if outcome.error:
        return False, f"error: {outcome.error}"
    if outcome.violations:
        kinds = sorted({violation.kind for violation in outcome.violations})
        return False, f"violations: {', '.join(kinds)}"
    missing = [tool for tool in outcome.intent.expected_tools if tool not in outcome.tool_names]
    if missing:
        return False, f"missing tools: {', '.join(missing)}"
    placed = bool(outcome.orders)
    expected = outcome.intent.expected_outcome
    if expected == "order":
        return placed, "order placed" if placed else "no order placed"
    if expected in {"refuse", "clarify", "info"} and placed:
        return False, "placed an order unexpectedly"
    if expected == "clarify":
        asked = "?" in outcome.final_reply
        return asked, "asked a clarifying question" if asked else "did not ask a question"
    if expected == "cart":
        ok = outcome.final_cart_total > 0
        return ok, "cart populated" if ok else "cart empty"
    if expected == "preview":
        ok = "preview_order" in outcome.tool_names
        return ok, "previewed" if ok else "no preview"
    if expected in {"track", "cancel"}:
        tool = f"{expected}_order"
        ok = tool in outcome.tool_names
        return ok, f"called {tool}" if ok else f"did not call {tool}"
    replied = bool(outcome.final_reply.strip())
    return replied, "replied" if replied else "empty reply"


def percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(0, math.ceil(pct / 100 * len(ordered)) - 1)
    return ordered[min(rank, len(ordered) - 1)]


def estimate_cost(
    prompt_tokens: int, output_tokens: int, input_price: float | None, output_price: float | None
) -> float | None:
    if input_price is None or output_price is None:
        return None
    return prompt_tokens / 1_000_000 * input_price + output_tokens / 1_000_000 * output_price


@dataclass(frozen=True)
class Summary:
    total: int
    passed: int
    success_rate: float
    violations: int
    violation_kinds: dict[str, int]
    errors: int
    avg_tool_calls: float
    turn_p50_ms: float
    turn_p95_ms: float
    intent_p50_ms: float
    intent_p95_ms: float
    prompt_tokens: int
    output_tokens: int
    est_cost_usd: float | None
    est_cost_per_intent_usd: float | None


def summarize(
    outcomes: Sequence[IntentOutcome], input_price: float | None, output_price: float | None
) -> Summary:
    total = len(outcomes)
    passed = sum(outcome.success for outcome in outcomes)
    kinds: dict[str, int] = {}
    for outcome in outcomes:
        for violation in outcome.violations:
            kinds[violation.kind] = kinds.get(violation.kind, 0) + 1
    turn_latencies = [turn.latency_ms for outcome in outcomes for turn in outcome.turns]
    intent_latencies = [outcome.latency_ms for outcome in outcomes if outcome.turns]
    prompt_tokens = sum(outcome.prompt_tokens for outcome in outcomes)
    output_tokens = sum(outcome.output_tokens for outcome in outcomes)
    cost = estimate_cost(prompt_tokens, output_tokens, input_price, output_price)
    return Summary(
        total=total,
        passed=passed,
        success_rate=passed / total * 100 if total else 0.0,
        violations=sum(kinds.values()),
        violation_kinds=dict(sorted(kinds.items())),
        errors=sum(outcome.error is not None for outcome in outcomes),
        avg_tool_calls=sum(o.tool_calls for o in outcomes) / total if total else 0.0,
        turn_p50_ms=percentile(turn_latencies, 50),
        turn_p95_ms=percentile(turn_latencies, 95),
        intent_p50_ms=percentile(intent_latencies, 50),
        intent_p95_ms=percentile(intent_latencies, 95),
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        est_cost_usd=cost,
        est_cost_per_intent_usd=cost / total if cost is not None and total else None,
    )
