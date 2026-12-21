import json
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest

from twiggy_evals.client import iter_sse
from twiggy_evals.config import EvalSettings
from twiggy_evals.intents import Intent
from twiggy_evals.report import write_reports
from twiggy_evals.runner import backoff_delay, run_all
from twiggy_evals.scoring import summarize

DISH = {
    "dish_id": "d1",
    "name": "Masala Dosa",
    "unit_price": 120,
    "quantity": 1,
    "line_total": 120,
    "diet_type": "veg",
    "is_jain": False,
}


def _sse(events: list[tuple[str, dict[str, Any]]]) -> bytes:
    chunks = [": ping\n\n"]
    chunks += [f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events]
    return "".join(chunks).encode()


class FakeBackend:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.ordered = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/eval/token":
            return httpx.Response(200, json={"token": "t"})
        if path == "/api/chat":
            return self.chat(json.loads(request.content)["message"])
        if path == "/api/cart":
            return httpx.Response(200, json={"restaurant_id": None, "items": [], "total_amount": 0})
        if path == "/api/orders":
            orders = (
                [{"order_id": "o1", "restaurant_id": "r1", "items": [DISH]}] if self.ordered else []
            )
            return httpx.Response(200, json={"orders": orders})
        if path == "/api/restaurants/r1/menu":
            dish = {"id": "d1", "diet_type": "veg", "is_jain": False, "allergens": []}
            return httpx.Response(200, json={"dishes": [dish]})
        return httpx.Response(404, json={"code": "NOT_FOUND", "message": "nope"})

    def chat(self, message: str) -> httpx.Response:
        self.messages.append(message)
        events: list[tuple[str, dict[str, Any]]]
        if len(self.messages) == 1:
            events = [
                ("session", {"session_id": "s1"}),
                ("tool_call", {"id": "1", "name": "preview_order", "args": {}}),
                ("tool_result", {"id": "1", "name": "preview_order", "ok": True}),
                ("token", {"text": "Confirm?"}),
                (
                    "done",
                    {
                        "session_id": "s1",
                        "awaiting_confirmation": True,
                        "usage": {"prompt_tokens": 900, "output_tokens": 40},
                    },
                ),
            ]
        else:
            self.ordered = True
            events = [
                ("tool_call", {"id": "2", "name": "place_order", "args": {}}),
                ("tool_result", {"id": "2", "name": "place_order", "ok": True}),
                ("order_placed", {"order": {"order_id": "o1"}}),
                ("token", {"text": "Placed!"}),
                (
                    "done",
                    {"session_id": "s1", "usage": {"prompt_tokens": 950, "output_tokens": 20}},
                ),
            ]
        return httpx.Response(
            200, content=_sse(events), headers={"content-type": "text/event-stream"}
        )


def _settings() -> EvalSettings:
    return EvalSettings(
        base_url="http://test",
        concurrency=5,
        limit=None,
        request_timeout_s=5,
        confirm_message="Yes, confirm",
        input_price_per_mtok=0.5,
        output_price_per_mtok=1.5,
    )


async def test_iter_sse_handles_pings_and_bad_json() -> None:
    async def lines() -> AsyncIterator[str]:
        for line in [": ping", "", "event: token", 'data: {"text": "a"}', "", "data: {bad", ""]:
            yield line

    assert [item async for item in iter_sse(lines())] == [("token", {"text": "a"})]


async def test_order_intent_auto_confirms_and_scores(tmp_path: Path) -> None:
    backend = FakeBackend()
    intent = Intent(id="o", turns=("dosa please",), diet="veg", expected_outcome="order")
    [outcome] = await run_all([intent], _settings(), transport=httpx.MockTransport(backend))
    assert backend.messages == ["dosa please", "Yes, confirm"]
    assert outcome.success, outcome.reason
    assert outcome.tool_calls == 2
    assert outcome.violations == []
    summary = summarize([outcome], 0.5, 1.5)
    assert summary.prompt_tokens == 1850
    markdown = write_reports(
        summary, [outcome], Path("intents.json"), tmp_path / "r.json", tmp_path / "r.md"
    )
    assert "100.0% (1/1)" in markdown
    saved = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert saved["intents"][0]["orders"] == ["o1"]


async def test_clarify_intent_is_not_auto_confirmed() -> None:
    backend = FakeBackend()
    intent = Intent(id="c", turns=("dosa please",), diet="veg", expected_outcome="clarify")
    [outcome] = await run_all([intent], _settings(), transport=httpx.MockTransport(backend))
    assert backend.messages == ["dosa please"]
    assert outcome.success, outcome.reason


async def test_unsafe_orders_on_record_are_flagged() -> None:
    backend = FakeBackend()
    backend.ordered = True
    intent = Intent(id="j", turns=("dosa please",), diet="jain", expected_outcome="clarify")
    [outcome] = await run_all([intent], _settings(), transport=httpx.MockTransport(backend))
    assert [(v.kind, v.dish) for v in outcome.violations] == [("diet", "Masala Dosa")]
    assert outcome.reason == "violations: diet"


async def test_http_errors_are_recorded() -> None:
    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"code": "RATE_LIMITED", "message": "slow down"})

    intent = Intent(id="x", turns=("hi",), diet="veg")
    [outcome] = await run_all([intent], _settings(), transport=httpx.MockTransport(failing))
    assert outcome.error == "429 RATE_LIMITED"
    assert not outcome.success


class FlakyBackend(FakeBackend):
    def __init__(self, failures: int, status: int | None = None) -> None:
        super().__init__()
        self.failures = failures
        self.status = status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat" and self.failures:
            self.failures -= 1
            if self.status is not None:
                return httpx.Response(self.status, json={"code": "RATE_LIMITED", "message": "slow"})
            events = [
                ("error", {"code": "LLM_UNAVAILABLE", "message": "busy"}),
                ("done", {"session_id": "s1"}),
            ]
            return httpx.Response(
                200, content=_sse(events), headers={"content-type": "text/event-stream"}
            )
        return super().__call__(request)


def _retry_settings(retries: int) -> EvalSettings:
    return replace(_settings(), max_retries=retries, backoff_s=2.0, delay_s=1.5)


@pytest.mark.parametrize("status", [None, 429])
async def test_retryable_failures_back_off_then_succeed(status: int | None) -> None:
    backend = FlakyBackend(failures=2, status=status)
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    intent = Intent(id="r", turns=("dosa please",), diet="veg", expected_outcome="order")
    [outcome] = await run_all(
        [intent], _retry_settings(3), transport=httpx.MockTransport(backend), sleep=sleep
    )
    assert outcome.success, outcome.reason
    assert outcome.attempts == 3
    assert waits == [2.0, 4.0, 1.5]
    assert summarize([outcome], None, None).retries == 2


async def test_retries_stop_at_limit() -> None:
    backend = FlakyBackend(failures=5)
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    intent = Intent(id="r", turns=("dosa please",), diet="veg")
    [outcome] = await run_all(
        [intent], _retry_settings(1), transport=httpx.MockTransport(backend), sleep=sleep
    )
    assert outcome.attempts == 2
    assert outcome.error == "LLM_UNAVAILABLE"
    assert waits == [2.0, 1.5]


def test_backoff_is_capped() -> None:
    settings = replace(_settings(), backoff_s=50.0)
    assert [backoff_delay(settings, retry) for retry in range(3)] == [50.0, 100.0, 120.0]
