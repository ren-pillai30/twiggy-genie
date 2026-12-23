import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from twiggy_evals.scoring import IntentOutcome, Summary


def _money(value: float | None) -> str:
    return "n/a (set EVAL_*_PRICE_PER_MTOK)" if value is None else f"${value:.4f}"


def markdown_table(summary: Summary) -> str:
    kinds = ", ".join(f"{k}: {v}" for k, v in summary.violation_kinds.items()) or "none"
    checks = ", ".join(f"{k}: {v}" for k, v in summary.check_failures.items()) or "none"
    rows = [
        ("Intents run", str(summary.total)),
        ("Task success", f"{summary.success_rate:.1f}% ({summary.passed}/{summary.total})"),
        ("Constraint violations", f"{summary.violations} ({kinds})"),
        ("Failed expectation checks", checks),
        ("Errors", str(summary.errors)),
        ("Retries (LLM_UNAVAILABLE / HTTP 429)", str(summary.retries)),
        ("Avg tool calls / intent", f"{summary.avg_tool_calls:.2f}"),
        ("Turn latency p50 / p95", f"{summary.turn_p50_ms:.0f} ms / {summary.turn_p95_ms:.0f} ms"),
        (
            "Intent latency p50 / p95",
            f"{summary.intent_p50_ms:.0f} ms / {summary.intent_p95_ms:.0f} ms",
        ),
        ("Tokens (prompt / output)", f"{summary.prompt_tokens} / {summary.output_tokens}"),
        (
            "Avg tokens / intent (prompt / output)",
            f"{summary.prompt_tokens / max(summary.total, 1):.0f}"
            f" / {summary.output_tokens / max(summary.total, 1):.0f}",
        ),
        ("Estimated cost (total)", _money(summary.est_cost_usd)),
        ("Estimated cost / intent", _money(summary.est_cost_per_intent_usd)),
    ]
    lines = ["| Metric | Value |", "| --- | --- |", *(f"| {k} | {v} |" for k, v in rows)]
    return "\n".join(lines)


def failures_table(outcomes: list[IntentOutcome]) -> str:
    failed = [outcome for outcome in outcomes if not outcome.success]
    if not failed:
        return ""
    lines = ["| Intent | Reason | Tools |", "| --- | --- | --- |"]
    for outcome in failed:
        tools = " -> ".join(tool.name for turn in outcome.turns for tool in turn.tools) or "-"
        reason = outcome.reason.replace("|", "/")
        lines.append(f"| {outcome.intent.id} | {reason} | {tools} |")
    return "\n".join(lines)


def outcome_record(outcome: IntentOutcome) -> dict[str, Any]:
    return {
        "id": outcome.intent.id,
        "category": outcome.intent.category,
        "expected_outcome": outcome.intent.expected_outcome,
        "checks": outcome.checks,
        "success": outcome.success,
        "reason": outcome.reason,
        "error": outcome.error,
        "attempts": outcome.attempts,
        "tool_calls": outcome.tool_calls,
        "latency_ms": round(outcome.latency_ms, 1),
        "prompt_tokens": outcome.prompt_tokens,
        "output_tokens": outcome.output_tokens,
        "orders": [order.get("order_id") for order in outcome.orders],
        "violations": [asdict(violation) for violation in outcome.violations],
        "turns": [
            {
                "message": turn.message,
                "reply": turn.reply,
                "tools": [asdict(tool) for tool in turn.tools],
                "latency_ms": round(turn.latency_ms, 1),
                "awaiting_confirmation": turn.awaiting_confirmation,
                "errors": turn.errors,
            }
            for turn in outcome.turns
        ],
    }


def write_reports(
    summary: Summary,
    outcomes: list[IntentOutcome],
    source: Path,
    json_path: Path,
    md_path: Path,
) -> str:
    generated = datetime.now(UTC).isoformat(timespec="seconds")
    json_path.write_text(
        json.dumps(
            {
                "generated_at": generated,
                "source": source.name,
                "summary": asdict(summary),
                "intents": [outcome_record(outcome) for outcome in outcomes],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    sections = [
        f"## Eval results ({generated}, `{source.name}`)",
        markdown_table(summary),
    ]
    failures = failures_table(outcomes)
    if failures:
        sections.extend(["### Failures", failures])
    markdown = "\n\n".join(sections) + "\n"
    md_path.write_text(markdown, encoding="utf-8")
    return markdown
