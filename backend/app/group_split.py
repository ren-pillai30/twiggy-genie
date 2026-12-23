from collections import Counter
from collections.abc import Sequence
from decimal import Decimal

from app.models import GroupOrder, Order
from app.presenters import money
from app.schemas import CartLine, GroupLine, OrderSplit


def _ordered(order: Order) -> Counter[str]:
    return Counter({str(item["dish_id"]): int(item["quantity"]) for item in order.items})


def _requested(group: GroupOrder) -> Counter[str]:
    wanted: Counter[str] = Counter()
    for item in group.items:
        wanted[item.dish.external_id] += item.quantity
    return wanted


def order_for_group(group: GroupOrder, orders: Sequence[Order]) -> Order | None:
    if not group.items:
        return None
    ready_at = max(item.created_at for item in group.items)
    wanted = _requested(group)
    later = [order for order in orders if order.placed_at >= ready_at]
    complete = next((order for order in later if wanted <= _ordered(order)), None)
    return complete or next((order for order in later if wanted & _ordered(order)), None)


def split_order(order: Order, group: GroupOrder | None) -> OrderSplit:
    if group is None:
        return OrderSplit(lines=[], unassigned_total=money(order.total_amount))
    bill = {line.dish_id: line for line in map(CartLine.model_validate, order.items)}
    left = _ordered(order)
    lines: list[GroupLine] = []
    for item in group.items:
        dish_id = item.dish.external_id
        quantity = min(item.quantity, left[dish_id])
        if quantity == 0:
            continue
        left[dish_id] -= quantity
        lines.append(
            GroupLine(
                participant_name=item.participant_name,
                dish_id=dish_id,
                dish_name=bill[dish_id].name,
                quantity=quantity,
                line_total=money(bill[dish_id].unit_price * quantity),
            )
        )
    assigned = sum((line.line_total for line in lines), Decimal(0))
    return OrderSplit(lines=lines, unassigned_total=money(order.total_amount - assigned))
