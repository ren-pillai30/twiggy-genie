import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.llm import LLMError, LLMMessage, StreamItem, TextDelta, ToolCall
from app.tools import ToolSpec
from app.weather import Weather

Step = Callable[[Sequence[LLMMessage]], list[StreamItem]] | list[StreamItem] | LLMError


@dataclass
class LLMCall:
    context: str
    messages: list[LLMMessage]
    tool_names: list[str]
    system: str = ""


@dataclass
class FakeLLM:
    steps: list[Step] = field(default_factory=list)
    fallback: str = "Done."
    delay: float = 0.0
    calls: list[LLMCall] = field(default_factory=list)
    label: str = "fake/primary"

    async def stream(
        self,
        *,
        system: str,
        context: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
    ) -> AsyncIterator[StreamItem]:
        self.calls.append(LLMCall(context, list(messages), [spec.name for spec in tools], system))
        if self.delay:
            await asyncio.sleep(self.delay)
        step: Step = self.steps.pop(0) if self.steps else [TextDelta(self.fallback)]
        if isinstance(step, LLMError):
            raise step
        items = step(messages) if callable(step) else step
        for item in items:
            yield item


@dataclass
class FakeWeather:
    weather: Weather | None = None
    requests: list[tuple[object, object]] = field(default_factory=list)

    async def current(self, lat: object, lng: object) -> Weather | None:
        self.requests.append((lat, lng))
        return self.weather

    async def close(self) -> None:
        return None


def call(name: str, **args: Any) -> ToolCall:
    return ToolCall(id=f"call-{name}", name=name, args=args)


def last_tool_data(messages: Sequence[LLMMessage]) -> dict[str, Any]:
    for message in reversed(messages):
        if message.role == "tool" and message.tool_result is not None:
            data: dict[str, Any] = message.tool_result["data"]
            return data
    raise AssertionError("no tool result in messages")


def text(value: str) -> list[StreamItem]:
    return [TextDelta(value)]
