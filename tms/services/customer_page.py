"""The customer's own bill page: opened from the QR on the printed bill, no login.

Shows only what the customer already holds on paper plus progress: bill number, date, dresses,
status, delivery date and money. Never measurements, phone numbers or other bills.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import segno
from sqlalchemy import select

from ..extensions import db
from ..models import BILL_ACTIVE, Bill
from . import settings
from .billing import dresses_text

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
