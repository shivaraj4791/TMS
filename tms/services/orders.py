"""Order status: Received → In progress → Ready → Delivered. Delivered never marks a bill as paid."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from ..extensions import db
from ..models import Bill, Order, OrderStatusHistory, utcnow
from . import audit
from .errors import NotAllowed

LABELS = {"received": "Received", "in_progress": "In progress", "ready": "Ready", "delivered": "Delivered",
          "cancelled": "Cancelled"}
ALLOWED = {
    "received": {"in_progress", "ready"},
    "in_progress": {"received", "ready"},
    "ready": {"in_progress", "delivered"},
    "delivered": set(),
    "cancelled": set(),
}
FILTERS = {
    "active": ("received", "in_progress"),
    "ready": ("ready",),
    "delivered": ("delivered",),
    "all": ("received", "in_progress", "ready", "delivered", "cancelled"),
}


def change_status(order: Order, new_status: str, user_id: int, note: str | None = None) -> None:
    if new_status not in ALLOWED.get(order.status, set()):
        raise NotAllowed(f"An order that is {LABELS[order.status]} cannot be marked {LABELS.get(new_status, new_status)}.")
    db.session.add(OrderStatusHistory(order_id=order.id, from_status=order.status, to_status=new_status,
                                      changed_by_user_id=user_id, note=note))
    old = order.status
    order.status = new_status
    if new_status == "ready":
        order.ready_at = utcnow()
    elif new_status == "delivered":
        order.delivered_at = utcnow()
    audit.record(user_id, "order.status", "order", order.id, {"from": old, "to": new_status})
    db.session.flush()
    if new_status == "ready":
        from .notifications import prepare_ready
        prepare_ready(order, user_id)


def list_orders(filter_key: str = "active", today: date | None = None) -> list[Order]:
    today = today or date.today()
    stmt = select(Order).join(Bill)
    if filter_key == "overdue":
        stmt = stmt.where(Order.status.in_(("received", "in_progress")), Order.due_date < today)
    else:
        stmt = stmt.where(Order.status.in_(FILTERS.get(filter_key, FILTERS["active"])))
    stmt = stmt.order_by(Order.due_date.is_(None), Order.due_date, Bill.id)
    return list(db.session.execute(stmt).scalars())


def is_overdue(order: Order, today: date | None = None) -> bool:
    return bool(order.due_date and order.status in ("received", "in_progress") and order.due_date < (today or date.today()))
