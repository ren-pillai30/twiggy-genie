import asyncio
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse

from app.agent import GenieAgent
from app.auth import bind_user
from app.deps import AUTHENTICATED, CurrentUserId, Service
from app.enums import TERMINAL_STATUSES
from app.errors import LLMUnavailable
from app.rate_limit import limit
from app.schemas import ChatMessageList, ChatRequest, ChatSessionList
from app.sse import Emit, sse_response

router = APIRouter(tags=["chat"], dependencies=AUTHENTICATED)

TITLE_CHARS = 60


def _agent(request: Request) -> GenieAgent:
    state = request.app.state
    if state.llm is None:
        raise LLMUnavailable()
    return GenieAgent(
        settings=state.settings,
        factory=state.services,
        llm=state.llm,
        weather=state.weather,
        clock=state.clock,
    )


@router.post("/api/chat")
@limit("chat")
async def chat(
    request: Request, body: ChatRequest, service: Service, user_id: CurrentUserId
) -> StreamingResponse:
    agent = _agent(request)
    session = await service.open_chat_session(body.session_id, body.message[:TITLE_CHARS])
    request_id = getattr(request.state, "request_id", None)

    async def produce(emit: Emit) -> None:
        await emit("session", {"session_id": str(session.id)})
        await agent.run_turn(
            user_id=user_id,
            session_id=session.id,
            message=body.message,
            emit=emit,
            request_id=request_id,
        )

    return sse_response(request, produce, request.app.state.settings.sse_ping_seconds)


@router.get("/api/chat/sessions", response_model=ChatSessionList)
async def list_sessions(
    service: Service, limit_: Annotated[int, Query(alias="limit", ge=1, le=50)] = 20
) -> ChatSessionList:
    return await service.list_chat_sessions(limit_)


@router.get("/api/chat/sessions/{session_id}/messages", response_model=ChatMessageList)
async def session_messages(session_id: uuid.UUID, service: Service) -> ChatMessageList:
    return await service.chat_messages(session_id)


@router.get("/api/orders/{order_id}/events")
async def order_events(
    request: Request, order_id: uuid.UUID, service: Service, user_id: CurrentUserId
) -> StreamingResponse:
    await service.track_order(order_id)
    settings = request.app.state.settings
    services = request.app.state.services

    async def produce(emit: Emit) -> None:
        bind_user(user_id)
        sent = 0
        while True:
            async with services() as fresh:
                order = await fresh.track_order(order_id)
            payload: dict[str, Any] = order.model_dump(mode="json")
            if len(order.status_history) > sent:
                for event in payload["status_history"][sent:]:
                    await emit("status", {"order_id": str(order_id), **event, "order": payload})
                sent = len(order.status_history)
            if order.status in TERMINAL_STATUSES:
                await emit("done", {"order_id": str(order_id), "status": order.status.value})
                return
            await asyncio.sleep(settings.order_events_poll_seconds)

    return sse_response(request, produce, settings.sse_ping_seconds)
