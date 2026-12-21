from datetime import datetime, timedelta
from typing import Any

from app.enums import CANCELLABLE_STATUSES, ORDER_FLOW, TERMINAL_STATUSES, OrderStatus
from app.models import Order


def status_event(status: OrderStatus, at: datetime) -> dict[str, Any]:
    return {"status": status.value, "at": at.isoformat()}


def advance_order(order: Order, now: datetime, step_seconds: int) -> bool:
    current = OrderStatus(order.status)
    if current in TERMINAL_STATUSES:
        return False
    elapsed = max((now - order.placed_at).total_seconds(), 0.0)
    target_index = min(int(elapsed // step_seconds), len(ORDER_FLOW) - 1)
    current_index = ORDER_FLOW.index(current)
    if target_index <= current_index:
        return False
    history = list(order.status_history)
    for index in range(current_index + 1, target_index + 1):
        reached_at = order.placed_at + timedelta(seconds=index * step_seconds)
        history.append(status_event(ORDER_FLOW[index], reached_at))
    order.status = ORDER_FLOW[target_index].value
    order.status_history = history
    return True


def can_cancel(order: Order) -> bool:
    return OrderStatus(order.status) in CANCELLABLE_STATUSES


def mark_cancelled(order: Order, now: datetime) -> None:
    order.status = OrderStatus.CANCELLED.value
    order.status_history = [*order.status_history, status_event(OrderStatus.CANCELLED, now)]
    order.cancelled_at = now
