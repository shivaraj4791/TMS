"""The customer's own bill page: opened from the QR on the printed bill, no login.

Shows only what the customer already holds on paper plus progress: bill number, date, dresses,
status, delivery date and money. Never measurements, phone numbers or other bills.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from datetime import date

import segno
from sqlalchemy import select

from ..extensions import db
from ..models import BILL_ACTIVE, Bill, Customer
from . import settings
from .billing import dresses_text
from .errors import ValidationError
from .phones import normalize_phone

TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{32}")

# (English, Telugu) - customers read either.
STATUS_TEXT = {
    "received": ("Order received", "ఆర్డర్ అందింది"),
    "in_progress": ("Stitching in progress", "కుట్టడం జరుగుతోంది"),
    "ready": ("Ready - please collect", "సిద్ధంగా ఉంది - తీసుకెళ్లండి"),
    "delivered": ("Delivered", "అందజేశాం"),
    "cancelled": ("Cancelled", "రద్దు చేయబడింది"),
}
STEPS = ["received", "in_progress", "ready", "delivered"]


def find(token: str) -> Bill | None:
    if not settings.get("customer_page.enabled") or not TOKEN_RE.fullmatch(token or ""):
        return None
    return db.session.execute(select(Bill).filter_by(customer_token=token)).scalar_one_or_none()


def url_for_bill(bill: Bill) -> str | None:
    """Full public address for the QR, or None when the shop has not set one up."""
    base = settings.get("customer_page.base_url")
    if not base or not settings.get("customer_page.enabled") or not bill.customer_token:
        return None
    return f"{base}/c/{bill.customer_token}"


def qr_svg(url: str, scale: int = 3) -> str:
    """Inline SVG (no external service, works offline)."""
    return segno.make(url, error="m").svg_inline(scale=scale, border=2, dark="#000", light="#fff")


@dataclass
class View:
    bill_no: str
    bill_date: date
    first_name: str
    dresses: str
    status: str
    status_en: str
    status_te: str
    step: int
    delivery_date: date | None
    total_paise: int
    paid_paise: int
    balance_paise: int
    cancelled: bool


def view(bill: Bill) -> View:
    cancelled = bill.status != BILL_ACTIVE
    status = "cancelled" if cancelled else bill.order.status
    en, te = STATUS_TEXT[status]
    return View(bill_no=bill.bill_no, bill_date=bill.bill_date,
                first_name=bill.customer_name_on_bill.split(" ")[0],
                dresses=dresses_text(bill), status=status, status_en=en, status_te=te,
                step=STEPS.index(status) if status in STEPS else -1,
                delivery_date=bill.expected_delivery_date, total_paise=bill.final_paise,
                paid_paise=bill.paid_paise, balance_paise=bill.balance_paise, cancelled=cancelled)


# ---------- shop QR card: customer types mobile + bill number ----------

class TooManyTries(ValidationError):
    pass


class _Limiter:
    """In-memory failure counter (single shop process). Stops guessing bill numbers for a mobile."""

    def __init__(self, limit: int, window_s: int):
        self.limit, self.window = limit, window_s
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [t for t in self._fails.get(key, []) if now - t < self.window]
            self._fails[key] = recent
            return len(recent) >= self.limit

    def fail(self, key: str) -> None:
        with self._lock:
            self._fails.setdefault(key, []).append(time.monotonic())

    def reset(self) -> None:
        with self._lock:
            self._fails.clear()


PHONE_LIMIT = _Limiter(5, 30 * 60)    # 5 wrong tries per mobile per 30 minutes
CLIENT_LIMIT = _Limiter(60, 30 * 60)  # per address; behind the tunnel all customers may share one
NOT_FOUND = "No order found for this mobile number and bill number. Check the red number on your bill."


def lookup(phone: str, bill_no: str, client: str) -> Bill:
    if not settings.get("customer_page.enabled"):
        raise ValidationError("This service is switched off. Please call the shop.")
    try:
        e164 = normalize_phone(phone)[1]
    except ValidationError as exc:
        raise ValidationError(str(exc)) from exc
    number = re.sub(r"\s", "", bill_no or "")
    if not re.fullmatch(r"[A-Za-z0-9/-]{1,20}", number):
        raise ValidationError("Enter the bill number printed in red on your bill.")
    if PHONE_LIMIT.blocked(e164) or CLIENT_LIMIT.blocked(client):
        raise TooManyTries("Too many wrong tries. Please wait 30 minutes or call the shop.")
    candidates = db.session.execute(
        select(Bill).join(Customer, Customer.id == Bill.customer_id)
        .where(Customer.phone_e164 == e164, Bill.customer_token.is_not(None))
    ).scalars().all()
    match = next((b for b in candidates
                  if b.bill_no.upper() == number.upper() or b.bill_no.lstrip("0") == number.lstrip("0")), None)
    if match is None:
        PHONE_LIMIT.fail(e164)
        CLIENT_LIMIT.fail(client)
        raise ValidationError(NOT_FOUND)
    return match


def other_open_bills(bill: Bill) -> list[tuple[str, str, str]]:
    """The same customer's other orders not yet delivered: (bill_no, token, English status)."""
    rows = db.session.execute(
        select(Bill).where(Bill.customer_id == bill.customer_id, Bill.id != bill.id, Bill.status == BILL_ACTIVE,
                           Bill.customer_token.is_not(None)).order_by(Bill.id.desc()).limit(20)
    ).scalars().all()
    return [(b.bill_no, b.customer_token, STATUS_TEXT[b.order.status][0]) for b in rows
            if b.order.status != "delivered"][:10]


def shop_url() -> str | None:
    base = settings.get("customer_page.base_url")
    return f"{base}/get" if base and settings.get("customer_page.enabled") else None
