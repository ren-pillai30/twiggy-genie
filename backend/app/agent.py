import asyncio
import json
import logging
import random
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Protocol

from app.auth import bind_user
from app.commerce import Clock
from app.config import Settings
from app.enums import ChatRole, Diet, ReplyLanguage
from app.genie_app_tools import PROFILE, SETTING, loosened_safety
from app.genie_tools import (
    CATALOG_TOOLS,
    DELIVERY_NOTE,
    GENIE_TOOLS,
    PLACE,
    PREVIEW,
    brief,
    focus_restaurant,
    llm_payload,
    with_delivery_note,
)
from app.guardrails import is_explicit_confirmation
from app.llm import LLMClient, LLMError, LLMMessage, TextDelta, ToolCall, Usage
from app.prompts import dynamic_context, language_rule, synthesis_context, system_prompt
from app.schemas import ChatHistoryItem, ToolResult
from app.tools import ServiceFactory, ToolRunner, ToolSpec, failure
from app.weather import Weather

logger = logging.getLogger("twiggy.agent")

_jitter = random.SystemRandom()

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]

LIMIT_CODE = "TOOL_LIMIT_REACHED"
NOTE_KEY = "delivery_note"
PENDING_KEY = "pending_confirmation_id"
PROFILE_KEY = "pending_profile_change"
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
    prompt_tokens: int = 0
    output_tokens: int = 0
    provider_index: int = 0
    served_by: list[str] = field(default_factory=list)
    records: list[ChatHistoryItem] = field(default_factory=list)
    cart_version: int = 0
    seen: dict[str, tuple[int, ToolResult[Any]]] = field(default_factory=dict)
    evidence: dict[str, dict[str, Any]] = field(default_factory=dict)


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
                if item.content:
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
        while True:
            provider = self.providers[state.provider_index]
            try:
                reply = await self._attempt(provider, context, messages, tools, emit, state)
            except LLMError as exc:
                if exc.partial_reply or state.provider_index + 1 == len(self.providers):
                    raise
                state.provider_index += 1
                logger.warning(
                    "llm_failover",
                    extra={
                        "error_code": str(exc.status),
                        "provider": self.providers[state.provider_index].label,
                    },
                )
                continue
            if provider.label not in state.served_by:
                state.served_by.append(provider.label)
            return reply

    def _backoff(self, attempt: int) -> float:
        ceiling = min(
            self.settings.llm_backoff_base_seconds * 2**attempt,
            self.settings.llm_backoff_max_seconds,
        )
        return _jitter.uniform(ceiling / 2, ceiling)

    async def _attempt(
        self,
        provider: LLMClient,
        context: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
        emit: Emit,
        state: TurnState,
    ) -> tuple[str, list[ToolCall]]:
        retries = self.settings.llm_max_retries
        has_fallback = state.provider_index + 1 < len(self.providers)
        for attempt in range(retries + 1):
            text: list[str] = []
            calls: list[ToolCall] = []
            streamed = False
            try:
                async for item in provider.stream(
                    system=system_prompt(state.language),
                    context=context,
                    messages=messages,
                    tools=tools,
                ):
                    if isinstance(item, TextDelta):
                        streamed = True
                        text.append(item.text)
                        await emit("token", {"text": item.text})
                    elif isinstance(item, Usage):
                        state.prompt_tokens += item.prompt_tokens
                        state.output_tokens += item.output_tokens
                    else:
                        calls.append(item)
                return "".join(text), calls
            except LLMError as exc:
                exc.partial_reply = streamed
                give_up = attempt == retries or (exc.timed_out and has_fallback)
                if streamed or not exc.retryable or give_up:
                    raise
                logger.warning(
                    "llm_retry", extra={"error_code": str(exc.status), "provider": provider.label}
                )
                await self.sleep(self._backoff(attempt))
        raise LLMError("Language model retries exhausted.")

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
        if result.ok and (spec.mutates_cart or spec.writes or placing):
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
            result = self._guard(call, state) or await self._run_once(
                spec, call, state, user_id=user_id, request_id=request_id
            )
        payload = result.model_dump(mode="json")
        await emit("tool_result", {"id": call.id, "name": call.name, **payload})
        if call.name == PLACE and not result.ok:
            state.ready_to_place = False
        if result.ok and spec is not None:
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
            if spec.mutates_cart:
                await emit("cart_updated", {"cart": payload["data"].get("cart", payload["data"])})
        state.records.append(_record(call, result))
        return result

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
            _condense_catalog(messages, self.settings.agent_full_catalog_results)
            text, calls = await self._complete(context, messages, self.tools, emit, state)
            if not calls:
                state.text = text
                break
            messages.append(LLMMessage(role="assistant", text=text, tool_calls=calls))
            for call in calls:
                spoken = language_rule(state.language)
                result = await self._execute(
                    call, state, user_id=user_id, request_id=request_id, emit=emit
                )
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
        grounded = synthesis_context(context, list(state.evidence.values()))
        for _ in range(self.settings.llm_max_retries + 1):
            text, _calls = await self._complete(grounded, conversation, (), emit, state)
            if text.strip():
                return text
            logger.warning("llm_empty_reply", extra={"error_code": "EMPTY_REPLY"})
        raise LLMError("The language model returned no text.")

    async def _persist(self, session_id: uuid.UUID, message: str, state: TurnState) -> None:
        pending = state.previewed if not state.placed else None
        assistant = ChatHistoryItem(
            role=ChatRole.ASSISTANT,
            content=state.text,
            meta={
                PENDING_KEY: pending,
                PROFILE_KEY: state.profile_change,
                NOTE_KEY: state.note.as_meta() if state.note else None,
                "tool_calls": state.tool_calls,
                "providers": state.served_by,
            },
        )
        user = ChatHistoryItem(role=ChatRole.USER, content=message)
        async with self.factory() as service:
            await service.append_chat_messages(session_id, [user, *state.records, assistant])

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
        memory = await self._history(session_id)
        state = TurnState(
            pending_in=memory.pending,
            profile_change_in=memory.profile_change,
            note=memory.note,
            language=language,
            user_confirmed=is_explicit_confirmation(text),
        )
        try:
            async with asyncio.timeout(self.settings.agent_turn_timeout_seconds):
                context = await self._context(memory, state, language)
                messages = [*memory.messages, LLMMessage(role="user", text=text)]
                await self._loop(
                    state, messages, context, user_id=user_id, request_id=request_id, emit=emit
                )
        except TimeoutError:
            state.text = state.text or TIMEOUT_REPLY
            await emit("error", {"code": "AGENT_TIMEOUT", "message": TIMEOUT_REPLY})
        except LLMError as exc:
            logger.warning("llm_unavailable", extra={"error_code": str(exc.status)})
            state.text = state.text or UNAVAILABLE_REPLY
            await emit("error", {"code": "LLM_UNAVAILABLE", "message": UNAVAILABLE_REPLY})
        await self._persist(session_id, text, state)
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
