import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

import httpx

from twiggy_evals.client import EvalHTTPError, TwiggyClient
from twiggy_evals.config import (
    MAX_BACKOFF_S,
    RETRYABLE_ERROR_CODES,
    RETRYABLE_HTTP_STATUS,
    EvalSettings,
)
from twiggy_evals.intents import Intent
from twiggy_evals.scoring import (
    IntentOutcome,
    dish_violations,
    evaluate_checks,
    judge,
    protocol_violations,
)

Progress = Callable[[IntentOutcome], None]
Sleep = Callable[[float], Awaitable[None]]


async def _menus(
    client: TwiggyClient, token: str, restaurant_ids: set[str]
) -> dict[str, dict[str, Any]]:
    dishes: dict[str, dict[str, Any]] = {}
    for restaurant_id in sorted(restaurant_ids):
        try:
            menu = await client.menu(token, restaurant_id)
        except EvalHTTPError:
            continue
        for dish in menu.get("dishes", []):
            dishes[str(dish["id"])] = dish
    return dishes


async def _audit(client: TwiggyClient, token: str, outcome: IntentOutcome) -> None:
    cart = await client.cart(token)
    orders = await client.orders(token)
    outcome.final_cart_total = float(cart.get("total_amount") or 0)
    lines = [*cart.get("items", []), *(item for order in orders for item in order.get("items", []))]
    restaurants = {str(order["restaurant_id"]) for order in orders}
    if cart.get("restaurant_id"):
        restaurants.add(str(cart["restaurant_id"]))
    menu = await _menus(client, token, restaurants)
    outcome.violations.extend(dish_violations(outcome.intent, lines, menu))
    outcome.violations.extend(protocol_violations(outcome.turns))


async def _attempt(client: TwiggyClient, intent: Intent, settings: EvalSettings) -> IntentOutcome:
    outcome = IntentOutcome(intent=intent)
    try:
        token = await client.eval_token(intent.token_request())
        session_id: str | None = None
        for message in intent.turns:
            turn = await client.chat(token, message, session_id)
            session_id = turn.session_id
            outcome.turns.append(turn)
        last = outcome.turns[-1]
        if intent.expects_order and last.awaiting_confirmation and not outcome.orders:
            outcome.turns.append(await client.chat(token, settings.confirm_message, session_id))
        await _audit(client, token, outcome)
        errors = [code for turn in outcome.turns for code in turn.errors]
        if errors:
            outcome.error = ", ".join(errors)
        outcome.checks = evaluate_checks(outcome)
    except EvalHTTPError as exc:
        outcome.error = f"{exc.status} {exc.code}"
        outcome.http_status = exc.status
    except httpx.HTTPError as exc:
        outcome.error = type(exc).__name__
    outcome.success, outcome.reason = judge(outcome)
    return outcome


def is_retryable(outcome: IntentOutcome) -> bool:
    codes = {code for turn in outcome.turns for code in turn.errors}
    return bool(codes & RETRYABLE_ERROR_CODES) or outcome.http_status == RETRYABLE_HTTP_STATUS


def backoff_delay(settings: EvalSettings, retry: int) -> float:
    return float(min(settings.backoff_s * 2**retry, MAX_BACKOFF_S))


async def run_intent(
    client: TwiggyClient, intent: Intent, settings: EvalSettings, sleep: Sleep = asyncio.sleep
) -> IntentOutcome:
    retry = 0
    while True:
        outcome = await _attempt(client, intent, settings)
        outcome.attempts = retry + 1
        if retry >= settings.max_retries or not is_retryable(outcome):
            return outcome
        await sleep(backoff_delay(settings, retry))
        retry += 1


async def run_all(
    intents: Sequence[Intent],
    settings: EvalSettings,
    transport: httpx.AsyncBaseTransport | None = None,
    progress: Progress | None = None,
    sleep: Sleep = asyncio.sleep,
) -> list[IntentOutcome]:
    semaphore = asyncio.Semaphore(settings.concurrency)
    timeout = httpx.Timeout(settings.request_timeout_s, connect=10.0)
    async with httpx.AsyncClient(
        base_url=settings.base_url, timeout=timeout, transport=transport
    ) as http:
        client = TwiggyClient(http)

        async def guarded(intent: Intent) -> IntentOutcome:
            async with semaphore:
                outcome = await run_intent(client, intent, settings, sleep)
                if settings.delay_s:
                    await sleep(settings.delay_s)
            if progress:
                progress(outcome)
            return outcome

        return list(await asyncio.gather(*(guarded(intent) for intent in intents)))
