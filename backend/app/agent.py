import asyncio
import json
import logging
import math
import random
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol

from app.auth import bind_user
from app.commerce import Clock
from app.config import Settings
from app.enums import ChatRole, Diet, ReplyLanguage
from app.genie_app_tools import PROFILE, SETTING, loosened_safety
from app.genie_tools import (
    CANCEL,
    CATALOG_TOOLS,
    DELIVERY_NOTE,
    GENIE_TOOLS,
    LOOKUP_TOOLS,
    PLACE,
    PREVIEW,
    brief,
    focus_restaurant,
    found_dish_ids,
    is_different_dish,
    llm_payload,
    named_ids,
    with_delivery_note,
)
from app.guardrails import is_explicit_confirmation
from app.llm import (
    TIMEOUT_STATUS,
    LLMClient,
    LLMError,
    LLMMessage,
    StreamItem,
    TextDelta,
    ToolCall,
    Usage,
)
from app.prompts import (
    dynamic_context,
    kept_cart_context,
    language_rule,
    synthesis_context,
    system_prompt,
)
from app.schemas import CartView, ChatHistoryItem, ToolResult
from app.tools import (
    ADD,
    CLEAR,
    UPDATE,
    ServiceFactory,
    ToolRunner,
    ToolSpec,
    failure,
)
from app.weather import Weather

logger = logging.getLogger("twiggy.agent")

_jitter = random.SystemRandom()

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]

LIMIT_CODE = "TOOL_LIMIT_REACHED"
NOTE_KEY = "delivery_note"
PENDING_KEY = "pending_confirmation_id"
PROFILE_KEY = "pending_profile_change"
FAILED_KEY = "failed"
UNAVAILABLE_CODE = "LLM_UNAVAILABLE"
REJECTED_CODE = "LLM_REQUEST_REJECTED"
TIMEOUT_REPLY = "Sorry, that took too long. Please try again."
UNAVAILABLE_REPLY = "Sorry, I can't reach the assistant right now. Please try again shortly."


class WeatherProvider(Protocol):
    async def current(self, lat: object, lng: object) -> Weather | None: ...


@dataclass(frozen=True)
class DeliveryNote:
    text: str
    set_at: datetime

    def as_meta(self) -> dict[str, str]:
        return {"text": self.text, "set_at": self.set_at.isoformat()}

    @classmethod
    def from_meta(cls, value: dict[str, str] | None) -> "DeliveryNote | None":
        return cls(value["text"], datetime.fromisoformat(value["set_at"])) if value else None


@dataclass
class ChatMemory:
    messages: list[LLMMessage] = field(default_factory=list)
    pending: str | None = None
    profile_change: dict[str, Any] | None = None
    lookups: list[str] = field(default_factory=list)
    focus: str | None = None
    note: DeliveryNote | None = None


@dataclass
class TurnState:
    pending_in: str | None
    profile_change_in: dict[str, Any] | None = None
    profile_change: dict[str, Any] | None = None
    profile_edited: bool = False
    diet: Diet = Diet.JAIN
    allergens: list[str] = field(default_factory=list)
    note: DeliveryNote | None = None
    language: ReplyLanguage | None = None
    user_confirmed: bool = False
    ready_to_place: bool = False
    tool_calls: int = 0
    previewed: str | None = None
    placed: bool = False
    text: str = ""
    failed: bool = False
    rejected: bool = False
    deadline: float = math.inf
    prompt_tokens: int = 0
    output_tokens: int = 0
    provider_index: int = 0
    served_by: list[str] = field(default_factory=list)
    records: list[ChatHistoryItem] = field(default_factory=list)
    cart_version: int = 0
    clear_held: bool = False
    wants_food: bool = False
    step_failed: bool = False
    message: str = ""
    remembered: dict[str, str] = field(default_factory=dict)
    looked_up: set[str] = field(default_factory=set)
    seen: dict[str, tuple[int, ToolResult[Any]]] = field(default_factory=dict)
    evidence: dict[str, dict[str, Any]] = field(default_factory=dict)


def _empty_cart() -> CartView:
    return CartView(
        restaurant_id=None,
        restaurant_name=None,
        items=[],
        item_count=0,
        subtotal=Decimal(0),
        total_amount=Decimal(0),
        requires_high_value_ack=False,
    )


def _cart_kept() -> ToolResult[Any]:
    return failure(
        "CART_KEPT",
        "The cart keeps its old dishes until a replacement is added. If you found a match, call "
        "add_to_cart now and the old dishes are removed automatically. If not, tell the user "
        "their cart was kept and ask what they want.",
    )


def _replaces_cart(spec: ToolSpec) -> bool:
    return spec.mutates_cart and spec.name not in {CLEAR, UPDATE}


def _starts_replacement(call: ToolCall, state: TurnState) -> bool:
    asked = call.args.get("replace_cart") is True and call.args.get("set_quantity") is True
    return call.name == ADD and asked and state.cart_version == 0


async def _prompt_start(
    stream: AsyncIterator[StreamItem], patience: float | None
) -> AsyncIterator[StreamItem]:
    try:
        async with asyncio.timeout(patience):
            item = await anext(stream, None)
    except TimeoutError as exc:
        raise LLMError("Language model timed out.", status=TIMEOUT_STATUS) from exc
    while item is not None:
        yield item
        item = await anext(stream, None)


def _repeats(messages: Sequence[LLMMessage], text: str) -> bool:
    return bool(messages) and messages[-1].role == "user" and messages[-1].text == text


def _call_key(call: ToolCall) -> str:
    return json.dumps([call.name, call.args], sort_keys=True, default=str)


def _condense_catalog(messages: list[LLMMessage], keep: int) -> None:
    step = max((i for i, message in enumerate(messages) if message.tool_calls), default=0)
    full: set[str] = set()
    for index in range(len(messages) - 1, -1, -1):
        call, payload = messages[index].tool_call, messages[index].tool_result
        if call is None or call.name not in CATALOG_TOOLS or not payload or "data" not in payload:
            continue
        summary = brief(call.name, payload)
        if summary is None:
            continue
        key = _call_key(call)
        if index > step or (key not in full and len(full) < keep):
            full.add(key)
        else:
            messages[index] = replace(messages[index], tool_result={"ok": True, "summary": summary})


def _record(call: ToolCall, result: ToolResult[Any]) -> ChatHistoryItem:
    payload = llm_payload(call.name, result)
    seen, focus = brief(call.name, payload), focus_restaurant(payload)
    summary = {"name": call.name, "ok": result.ok, "code": result.code}
    return ChatHistoryItem(
        role=ChatRole.TOOL,
        content=json.dumps(summary),
        tool_calls=[
            {
                "id": call.id,
                "name": call.name,
                "args": call.args,
                **summary,
                "brief": seen,
                "focus": focus,
            }
        ],
    )


class GenieAgent:
    def __init__(
        self,
        *,
        settings: Settings,
        factory: ServiceFactory,
        llm: LLMClient,
        weather: WeatherProvider,
        clock: Clock,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        tools: Sequence[ToolSpec] = GENIE_TOOLS,
        fallbacks: Sequence[LLMClient] = (),
    ) -> None:
        self.settings = settings
        self.factory = factory
        self.providers = (llm, *fallbacks)
        self.weather = weather
        self.clock = clock
        self.sleep = sleep
        self.tools = tuple(tools)
        self.tools_by_name = {spec.name: spec for spec in self.tools}
        self.runner = ToolRunner(factory)

    async def _history(self, session_id: uuid.UUID) -> ChatMemory:
        async with self.factory() as service:
            items = await service.chat_history(session_id, self.settings.agent_history_messages)
        memory = ChatMemory()
        messages = memory.messages
        turn_lookups: list[str] = []
        for item in items:
            if item.role is ChatRole.USER and item.content:
                if not _repeats(messages, item.content):
                    messages.append(LLMMessage(role="user", text=item.content))
            elif item.role is ChatRole.TOOL:
                for call in item.tool_calls or []:
                    if call.get("brief"):
                        turn_lookups.append(str(call["brief"]))
                    memory.focus = call.get("focus") or memory.focus
            elif item.role is ChatRole.ASSISTANT:
                memory.lookups = turn_lookups[-1:] or memory.lookups
                turn_lookups = []
                meta = item.meta or {}
                memory.pending = meta.get(PENDING_KEY)
                memory.profile_change = meta.get(PROFILE_KEY)
                memory.note = DeliveryNote.from_meta(meta.get(NOTE_KEY))
                if item.content and not meta.get(FAILED_KEY):
                    messages.append(LLMMessage(role="assistant", text=item.content))
        while messages and messages[0].role != "user":
            messages.pop(0)
        if memory.note is not None:
            async with self.factory() as service:
                if await service.ordered_since(memory.note.set_at):
                    memory.note = None
        return memory

    async def _pending_is_current(self, memory: ChatMemory) -> bool:
        if memory.pending is None:
            return False
        async with self.factory() as service:
            return await service.is_confirmation_current(uuid.UUID(memory.pending))

    async def _context(
        self, memory: ChatMemory, state: TurnState, language: ReplyLanguage | None
    ) -> str:
        current = await self._pending_is_current(memory)
        state.ready_to_place = current and state.user_confirmed
        async with self.factory() as service:
            profile = await service.agent_profile()
            past = await service.top_past_dishes(3)
            usual = await service.usual_orders(2)
            cart = await service.view_cart()
        state.diet, state.allergens = profile.diet, list(profile.allergens)
        try:
            weather = await self.weather.current(profile.lat, profile.lng)
        except Exception:
            weather = None
        return dynamic_context(
            local_now=self.clock().astimezone(self.settings.local_timezone),
            profile=profile,
            weather=weather,
            past_dishes=past,
            usual_orders=usual.usuals,
            cart=cart,
            pending_confirmation_id=memory.pending,
            pending_is_current=current,
            pending_profile_change=memory.profile_change,
            user_confirmed=state.user_confirmed,
            high_value_threshold=self.settings.high_value_threshold,
            language=language,
            lookups=memory.lookups,
            focus=memory.focus,
            delivery_note=memory.note.text if memory.note else None,
        )

    async def _complete(
        self,
        context: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
        emit: Emit,
        state: TurnState,
    ) -> tuple[str, list[ToolCall]]:
        first = state.provider_index
        live = [*range(first, len(self.providers)), *range(first)]
        rounds = self.settings.llm_max_retries + 1
        for attempt in range(1, rounds + 1):
            hints: list[float] = []
            order = list(live)
            for position, index in enumerate(order):
                provider = self.providers[index]
                try:
                    reply = await self._attempt(
                        provider, context, messages, tools, emit, state, impatient=len(live) > 1
                    )
                except LLMError as exc:
                    too_long = (exc.retry_after or 0) > self.settings.llm_retry_after_max_seconds
                    if not exc.retryable or too_long or (exc.timed_out and len(live) > 1):
                        live.remove(index)
                    if exc.retry_after is not None:
                        hints.append(exc.retry_after)
                    state.rejected = state.rejected or exc.rejected
                    failover = not exc.partial_reply and position + 1 < len(order)
                    logger.log(
                        logging.ERROR if exc.rejected else logging.WARNING,
                        "llm_call_failed",
                        extra={
                            "error_code": REJECTED_CODE if exc.rejected else UNAVAILABLE_CODE,
                            "provider_error": exc.provider_error,
                            "retry_after": exc.retry_after,
                            "provider": provider.label,
                            "status_code": exc.status,
                            "exception_class": exc.reason,
                            "attempt": attempt,
                            "failover_triggered": failover,
                        },
                    )
                    if failover:
                        continue
                    delay = self._delay(attempt - 1, hints)
                    hopeless = attempt == rounds or not live
                    if exc.partial_reply or hopeless or self._now() + delay > state.deadline:
                        exc.retry_after = min(hints, default=None)
                        raise
                    if hints:
                        await emit("waiting", {"seconds": math.ceil(delay)})
                    await self.sleep(delay)
                else:
                    state.provider_index = index
                    if provider.label not in state.served_by:
                        state.served_by.append(provider.label)
                    return reply
        raise LLMError("Language model retries exhausted.")

    def _delay(self, attempt: int, hints: Sequence[float]) -> float:
        ceiling = min(
            self.settings.llm_backoff_base_seconds * 2**attempt,
            self.settings.llm_backoff_max_seconds,
        )
        backoff = _jitter.uniform(ceiling / 2, ceiling)
        limit = self.settings.llm_retry_after_max_seconds
        return min((hint for hint in hints if hint <= limit), default=0.0) + backoff

    @staticmethod
    def _now() -> float:
        return asyncio.get_running_loop().time()

    async def _attempt(
        self,
        provider: LLMClient,
        context: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
        emit: Emit,
        state: TurnState,
        *,
        impatient: bool,
    ) -> tuple[str, list[ToolCall]]:
        text: list[str] = []
        calls: list[ToolCall] = []
        stream = provider.stream(
            system=system_prompt(state.language), context=context, messages=messages, tools=tools
        )
        patience = self.settings.llm_failover_timeout_seconds if impatient else None
        try:
            async for item in _prompt_start(stream, patience):
                if isinstance(item, TextDelta):
                    text.append(item.text)
                    await emit("token", {"text": item.text})
                elif isinstance(item, Usage):
                    state.prompt_tokens += item.prompt_tokens
                    state.output_tokens += item.output_tokens
                else:
                    calls.append(item)
        except LLMError as exc:
            exc.partial_reply = bool(text)
            raise
        return "".join(text), calls

    def _guard_profile(self, call: ToolCall, state: TurnState) -> ToolResult[Any] | None:
        change = loosened_safety(call.args, state.diet, state.allergens)
        approved = (
            state.user_confirmed and state.pending_in is None and change == state.profile_change_in
        )
        if change is None or approved:
            return None
        state.profile_change = change
        return failure(
            "PROFILE_CONFIRMATION_REQUIRED",
            "Nothing was changed. This loosens the user's food safety settings. Tell them exactly "
            f"what would change ({json.dumps(change)}) and ask them to reply yes. "
            "Call this again only after they agree in their next message.",
        )

    def _guard(self, call: ToolCall, state: TurnState) -> ToolResult[Any] | None:
        if call.name == PROFILE:
            return self._guard_profile(call, state)
        if call.name == PREVIEW and state.step_failed:
            return failure(
                "PREVIEW_SKIPPED",
                "An earlier call in this step failed, so nothing was previewed. Deal with that "
                "result first.",
            )
        if call.name == PREVIEW and state.ready_to_place and state.cart_version == 0:
            return failure(
                "ALREADY_CONFIRMED",
                "The user already saw this preview and confirmed it. Nothing changed since, so "
                f"call place_order with confirmation_id {state.pending_in}.",
            )
        if call.name != PLACE:
            return None
        if state.previewed is not None:
            return failure(
                "PREVIEW_CONFIRMATION_REQUIRED",
                "Show the preview to the user and wait for explicit confirmation in their next "
                "message before placing the order.",
            )
        if state.profile_edited:
            return failure(
                "PREVIEW_CONFIRMATION_REQUIRED",
                "The profile changed in this turn. Call preview_order and show the new preview.",
            )
        if state.pending_in is None:
            return failure(
                "CONFIRMATION_NOT_PENDING",
                "No preview is awaiting confirmation. Call preview_order and show it first.",
            )
        if not state.user_confirmed:
            return failure(
                "CONFIRMATION_NOT_EXPLICIT",
                "The user's latest message is not an explicit confirmation. Show the preview "
                "again and ask them to reply yes before placing the order.",
            )
        if str(call.args.get("confirmation_id")) != state.pending_in:
            return failure(
                "CONFIRMATION_MISMATCH",
                "Use the pending confirmation_id from the context.",
            )
        return None

    @staticmethod
    def _guard_remembered(call: ToolCall, state: TurnState) -> ToolResult[Any] | None:
        dish_id = str(call.args.get("dish_id")).strip()
        name = state.remembered.get(dish_id)
        if name is None or dish_id in state.looked_up or not is_different_dish(state.message, name):
            return None
        return failure(
            "DISH_NOT_CONFIRMED",
            f"Nothing was added. That id is {json.dumps(name, ensure_ascii=False)} from an earlier "
            "message, which may not be the dish the user named now. Call get_menu with query to "
            "find the dish they named, then add that id.",
        )

    async def _hold_clear(self, state: TurnState) -> ToolResult[Any]:
        state.clear_held = True
        return _cart_kept() if state.wants_food else ToolResult[Any](ok=True, data=_empty_cart())

    async def _apply_clear(
        self, state: TurnState, *, user_id: uuid.UUID, request_id: str | None, emit: Emit
    ) -> None:
        if not state.clear_held or state.wants_food:
            return
        state.clear_held = False
        spec = self.tools_by_name[CLEAR]
        result = await self.runner.run(spec, {}, user_id=user_id, request_id=request_id)
        if result.ok:
            state.cart_version += 1
            await emit("cart_updated", {"cart": result.model_dump(mode="json")["data"]})

    async def _replace_held_cart(
        self,
        spec: ToolSpec,
        call: ToolCall,
        state: TurnState,
        *,
        user_id: uuid.UUID,
        request_id: str | None,
    ) -> ToolResult[Any]:
        state.wants_food = True
        fields = spec.input_model.model_fields
        forced: dict[str, Any] = {
            name: True for name in ("replace_cart", "set_quantity") if name in fields
        }
        call = replace(call, args={**call.args, **forced})
        result = await self._run_once(spec, call, state, user_id=user_id, request_id=request_id)
        if not result.ok or getattr(result.data, "added_count", 1) == 0:
            return result
        state.clear_held = False
        if spec.name != ADD or not isinstance(result.data, CartView):
            return result
        added = str(call.args.get("dish_id")).strip()
        for line in result.data.items:
            if line.dish_id != added:
                result = await self.runner.run(
                    self.tools_by_name[UPDATE],
                    {"dish_id": line.dish_id, "quantity": 0},
                    user_id=user_id,
                    request_id=request_id,
                )
        state.cart_version += 1
        return result

    async def _dispatch(
        self,
        spec: ToolSpec,
        call: ToolCall,
        state: TurnState,
        *,
        user_id: uuid.UUID,
        request_id: str | None,
        emit: Emit,
    ) -> ToolResult[Any]:
        if spec.name == CLEAR:
            return await self._hold_clear(state)
        if spec.name == ADD and (unconfirmed := self._guard_remembered(call, state)):
            return unconfirmed
        if spec.name in LOOKUP_TOOLS:
            state.wants_food = True
        elif (state.clear_held and _replaces_cart(spec)) or _starts_replacement(call, state):
            return await self._replace_held_cart(
                spec, call, state, user_id=user_id, request_id=request_id
            )
        else:
            await self._apply_clear(state, user_id=user_id, request_id=request_id, emit=emit)
        if state.clear_held and spec.name == PREVIEW:
            return _cart_kept()
        return self._guard(call, state) or await self._run_once(
            spec, call, state, user_id=user_id, request_id=request_id
        )

    async def _run_once(
        self,
        spec: ToolSpec,
        call: ToolCall,
        state: TurnState,
        *,
        user_id: uuid.UUID,
        request_id: str | None,
    ) -> ToolResult[Any]:
        key = _call_key(call)
        seen_at, earlier = state.seen.get(key, (-1, None))
        if earlier is not None and seen_at == state.cart_version:
            return earlier
        noted = with_delivery_note(spec, state.note.text if state.note else None)
        result = await self.runner.run(noted, call.args, user_id=user_id, request_id=request_id)
        placing = spec.name == PLACE
        if result.ok and (spec.mutates_cart or spec.writes or spec.name in {PLACE, CANCEL}):
            state.cart_version += 1
        if not placing and result.code != "INTERNAL_ERROR":
            state.seen[key] = (state.cart_version, result)
        return result

    async def _execute(
        self,
        call: ToolCall,
        state: TurnState,
        *,
        user_id: uuid.UUID,
        request_id: str | None,
        emit: Emit,
    ) -> ToolResult[Any]:
        await emit("tool_call", {"id": call.id, "name": call.name, "args": call.args})
        spec = self.tools_by_name.get(call.name)
        if spec is None:
            result = failure("UNKNOWN_TOOL", f"There is no tool named {call.name}.")
        elif state.tool_calls >= self.settings.agent_max_tool_calls:
            result = failure(LIMIT_CODE, "Tool limit reached for this turn. Reply now.")
        else:
            state.tool_calls += 1
            result = await self._dispatch(
                spec, call, state, user_id=user_id, request_id=request_id, emit=emit
            )
        payload = result.model_dump(mode="json")
        await emit("tool_result", {"id": call.id, "name": call.name, **payload})
        if call.name == PLACE and not result.ok:
            state.ready_to_place = False
        if result.ok and spec is not None:
            if spec.name in LOOKUP_TOOLS:
                state.looked_up |= found_dish_ids(payload["data"])
            if spec.name == DELIVERY_NOTE:
                text = payload["data"]["delivery_instructions"]
                state.note = DeliveryNote(text, self.clock()) if text else None
            if spec.name == PROFILE:
                state.profile_edited = state.profile_edited or bool(call.args)
                state.diet = Diet(payload["data"]["diet"])
                state.allergens = payload["data"]["allergens"]
            if spec.name == SETTING and payload["data"]["language"]:
                state.language = ReplyLanguage(payload["data"]["language"])
            if spec.name == PREVIEW:
                state.previewed = str(payload["data"]["confirmation_id"])
            if spec.name == PLACE:
                state.placed = True
                state.note = None
                await emit("order_placed", {"order": payload["data"]})
            if spec.mutates_cart and spec.name != CLEAR:
                await emit("cart_updated", {"cart": payload["data"].get("cart", payload["data"])})
        state.records.append(_record(call, result))
        return result

    @staticmethod
    def _cart_context(context: str, state: TurnState) -> str:
        return kept_cart_context(context) if state.clear_held and state.wants_food else context

    def _full_results(self, state: TurnState) -> int:
        if state.previewed is not None:
            return 0
        return 1 if state.cart_version else self.settings.agent_full_catalog_results

    async def _loop(
        self,
        state: TurnState,
        messages: list[LLMMessage],
        context: str,
        *,
        user_id: uuid.UUID,
        request_id: str | None,
        emit: Emit,
    ) -> None:
        conversation = list(messages)
        while state.tool_calls < self.settings.agent_max_tool_calls:
            _condense_catalog(messages, self._full_results(state))
            noted = self._cart_context(context, state)
            text, calls = await self._complete(noted, messages, self.tools, emit, state)
            if not calls:
                state.text = text
                break
            messages.append(LLMMessage(role="assistant", text=text, tool_calls=calls))
            step_failed = False
            for call in calls:
                spoken = language_rule(state.language)
                state.step_failed = step_failed
                result = await self._execute(
                    call, state, user_id=user_id, request_id=request_id, emit=emit
                )
                step_failed = step_failed or not result.ok
                context = context.replace(spoken, language_rule(state.language))
                payload = llm_payload(call.name, result)
                messages.append(LLMMessage(role="tool", tool_call=call, tool_result=payload))
                if result.code != LIMIT_CODE:
                    state.evidence[_call_key(call)] = {
                        "tool": call.name,
                        "args": call.args,
                        "result": payload,
                    }
        if not state.text.strip():
            state.text = await self._synthesize(state, conversation, context, emit)

    async def _synthesize(
        self,
        state: TurnState,
        conversation: Sequence[LLMMessage],
        context: str,
        emit: Emit,
    ) -> str:
        noted = self._cart_context(context, state)
        grounded = synthesis_context(noted, list(state.evidence.values()))
        for _ in range(self.settings.llm_max_retries + 1):
            text, _calls = await self._complete(grounded, conversation, (), emit, state)
            if text.strip():
                return text
            logger.warning("llm_empty_reply", extra={"error_code": "EMPTY_REPLY"})
        raise LLMError("The language model returned no text.")

    async def _persist(self, session_id: uuid.UUID, message: str, state: TurnState) -> None:
        carried = state.pending_in if state.failed else None
        pending = (state.previewed or carried) if not state.placed else None
        profile_change = state.profile_change or (
            state.profile_change_in if state.failed and not state.profile_edited else None
        )
        assistant = ChatHistoryItem(
            role=ChatRole.ASSISTANT,
            content=state.text,
            meta={
                PENDING_KEY: pending,
                PROFILE_KEY: profile_change,
                FAILED_KEY: state.failed,
                NOTE_KEY: state.note.as_meta() if state.note else None,
                "tool_calls": state.tool_calls,
                "providers": state.served_by,
            },
        )
        user = ChatHistoryItem(role=ChatRole.USER, content=message)
        async with self.factory() as service:
            await service.append_chat_messages(session_id, [user, *state.records, assistant])

    def _log_turn(self, state: TurnState, started: float) -> None:
        provider, _, model = state.served_by[-1].partition("/") if state.served_by else ("", "", "")
        logger.info(
            "genie_turn",
            extra={
                "provider": provider or None,
                "model": model or None,
                "latency_ms": round((self._now() - started) * 1000),
                "prompt_tokens": state.prompt_tokens,
                "output_tokens": state.output_tokens,
                "tool_calls": state.tool_calls,
                "ok": not state.failed,
            },
        )

    async def _fail(
        self,
        state: TurnState,
        code: str,
        message: str,
        emit: Emit,
        retry_after: float | None = None,
    ) -> None:
        state.failed = True
        state.text = state.text or message
        await emit(
            "error",
            {
                "code": code,
                "message": message,
                "retryable": state.cart_version == 0,
                "retry_after": None if retry_after is None else math.ceil(retry_after),
            },
        )

    async def run_turn(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        message: str,
        emit: Emit,
        request_id: str | None = None,
        language: ReplyLanguage | None = None,
    ) -> None:
        bind_user(user_id)
        text = message.strip()
        if not text or len(text) > self.settings.agent_max_message_chars:
            await emit(
                "error",
                {
                    "code": "MESSAGE_INVALID",
                    "message": f"Messages must be 1-{self.settings.agent_max_message_chars} "
                    "characters.",
                },
            )
            await emit("done", {"session_id": str(session_id), "tool_calls": 0})
            return
        started = self._now()
        memory = await self._history(session_id)
        state = TurnState(
            pending_in=memory.pending,
            profile_change_in=memory.profile_change,
            note=memory.note,
            language=language,
            message=text,
            user_confirmed=is_explicit_confirmation(text),
            deadline=self._now() + self.settings.agent_turn_timeout_seconds,
        )
        try:
            async with asyncio.timeout(self.settings.agent_turn_timeout_seconds):
                context = await self._context(memory, state, language)
                state.remembered = named_ids(context)
                earlier = (
                    memory.messages[:-1] if _repeats(memory.messages, text) else memory.messages
                )
                messages = [*earlier, LLMMessage(role="user", text=text)]
                await self._loop(
                    state, messages, context, user_id=user_id, request_id=request_id, emit=emit
                )
                await self._apply_clear(state, user_id=user_id, request_id=request_id, emit=emit)
        except TimeoutError:
            await self._fail(state, "AGENT_TIMEOUT", TIMEOUT_REPLY, emit)
        except LLMError as exc:
            logger.error(
                "llm_unavailable",
                extra={
                    "error_code": REJECTED_CODE if state.rejected else UNAVAILABLE_CODE,
                    "provider_error": exc.provider_error,
                    "status_code": exc.status,
                    "exception_class": exc.reason,
                },
            )
            await self._fail(
                state, UNAVAILABLE_CODE, UNAVAILABLE_REPLY, emit, retry_after=exc.retry_after
            )
        await self._persist(session_id, text, state)
        self._log_turn(state, started)
        await emit(
            "done",
            {
                "session_id": str(session_id),
                "tool_calls": state.tool_calls,
                "awaiting_confirmation": state.previewed is not None and not state.placed,
                "usage": {
                    "prompt_tokens": state.prompt_tokens,
                    "output_tokens": state.output_tokens,
                },
                "providers": state.served_by,
            },
        )
