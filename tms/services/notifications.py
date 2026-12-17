"""Customer messages through free WhatsApp click-to-chat and one-tap phone calls.

Status ladder: prepared → opened (WhatsApp or the dialler was opened) → confirmed_sent (the
shop confirmed the customer was told). Opening WhatsApp is never reported as delivered.
One notification per event key, so the same event is never prepared twice.
"""

from __future__ import annotations

from urllib.parse import quote

from sqlalchemy import select

from ..extensions import db
from ..models import Notification, Order, utcnow
from . import audit, settings
from .billing import dresses_text
from .money import format_inr
from .phones import whatsapp_digits


class _Keep(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def ready_message(order: Order, template_key: str = "messages.ready") -> str:
    bill = order.bill
    s = settings.get_many([template_key, "shop.name", "shop.opens", "shop.closes"])
    balance = bill.balance_paise
    values = _Keep(name=bill.customer_name_on_bill, bill_no=bill.bill_no, dresses=dresses_text(bill),
                   shop=s["shop.name"], opens=s["shop.opens"], closes=s["shop.closes"],
                   balance_line=f"Balance to pay: {format_inr(balance)}. " if balance > 0 else "")
    return s[template_key].format_map(values)


def prepare_ready(order: Order, user_id: int) -> Notification:
    key = f"order:{order.id}:ready"
    existing = db.session.execute(select(Notification).filter_by(event_key=key)).scalar_one_or_none()
    if existing:
        return existing
    customer = order.bill.customer
    note = Notification(event_key=key, kind="ready", customer_id=customer.id, bill_id=order.bill_id,
                        order_id=order.id, phone_e164=customer.phone_e164, message=ready_message(order))
    db.session.add(note)
    db.session.flush()
    audit.record(user_id, "notification.prepare", "notification", note.id, {"event": key})
    return note


def whatsapp_url(note: Notification) -> str:
    return f"https://wa.me/{whatsapp_digits(note.phone_e164)}?text={quote(note.message, safe='')}"


def sms_url(note: Notification) -> str:
    """Opens the phone's own SMS app with the message filled in ("?&body=" works on Android and iPhone)."""
    return f"sms:{note.phone_e164}?&body={quote(note.message, safe='')}"


def tel_url(note: Notification) -> str:
    return f"tel:{note.phone_e164}"


def record_opened(note: Notification, channel: str, user_id: int) -> None:
    if channel not in ("whatsapp", "call", "sms"):
        raise ValueError(channel)
    if channel in ("whatsapp", "sms"):
        note.whatsapp_opened_at = utcnow() if channel == "whatsapp" else note.whatsapp_opened_at
    else:
        note.call_opened_at = utcnow()
    if note.status == "prepared":
        note.status = "opened"
    audit.record(user_id, f"notification.{channel}_opened", "notification", note.id)


def confirm_informed(note: Notification, user_id: int) -> None:
    if note.status in ("confirmed_sent", "provider_delivered"):
        return
    note.status = "confirmed_sent"
    note.confirmed_at = utcnow()
    note.confirmed_by_user_id = user_id
    audit.record(user_id, "notification.confirmed", "notification", note.id)


def for_bill(bill_id: int) -> list[Notification]:
    return list(db.session.execute(select(Notification).filter_by(bill_id=bill_id).order_by(Notification.id)).scalars())


SMS_LABELS = {"sent_to_phone": "SMS handed to the shop phone for sending", "failed": "SMS not sent"}
STATUS_LABELS = {"prepared": "Prepared, not opened yet", "opened": "Opened or sent, not confirmed",
                 "confirmed_sent": "Customer informed (confirmed by shop)", "provider_delivered": "Delivered",
                 "cancelled": "Cancelled"}


def send_sms(note: Notification, user_id: int) -> bool:
    """Send the ready SMS through the shop phone. Records the result; returns True if the phone accepted it."""
    from . import sms
    order = db.session.get(Order, note.order_id)
    text = ready_message(order, "messages.ready_sms")
    try:
        gateway_id = sms.send(note.phone_e164, text)
    except sms.SmsError as exc:
        note.sms_status, note.sms_error, note.sms_text = "failed", str(exc), text
        audit.record(user_id, "notification.sms_failed", "notification", note.id)
        return False
    note.sms_status, note.sms_error, note.sms_text = "sent_to_phone", None, text
    note.sms_sent_at, note.sms_gateway_id = utcnow(), gateway_id or None
    if note.status == "prepared":
        note.status = "opened"
    audit.record(user_id, "notification.sms_sent", "notification", note.id)
    return True


def auto_sms(note: Notification, user_id: int) -> bool | None:
    """Automatic send on Ready: only when switched on, and only once per order (no duplicates)."""
    from . import sms
    if not sms.is_enabled() or note.sms_status == "sent_to_phone":
        return None
    return send_sms(note, user_id)
