"""Dashboard figures. Only real database values; nothing sample or estimated."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from ..extensions import db
from ..models import Customer, CustomerCategory, GarmentType, User
from . import numbering, settings


def shop_today(tz: str = "Asia/Kolkata") -> dict:
    now = datetime.now(ZoneInfo(tz))
    s = settings.get_many(["shop.opens", "shop.closes", "shop.weekly_holiday"])
    weekday = now.strftime("%A").lower()
    hhmm = now.strftime("%H:%M")
    if s["shop.weekly_holiday"] == weekday:
        state = "holiday"
    elif s["shop.opens"] <= hhmm < s["shop.closes"]:
        state = "open"
    else:
        state = "closed"
    return {"now": now, "state": state, "opens": s["shop.opens"], "closes": s["shop.closes"],
            "holiday": s["shop.weekly_holiday"]}


def next_bill_number() -> str | None:
    value = numbering.peek_next(numbering.BILL)
    if value is None:
        return None
    return numbering.format_number(value, prefix=settings.get("bill.number_prefix"),
                                   min_digits=settings.get("bill.number_min_digits"))


def setup_checklist() -> list[dict]:
    """Things the owner still needs to fill in before the first bill. All counted from the DB."""
    missing_rates = db.session.execute(
        select(GarmentType.name).filter_by(is_active=True, default_rate_paise=None).order_by(GarmentType.sort_order)
    ).scalars().all()
    staff_accounts = db.session.execute(select(func.count(User.id)).filter_by(role="staff")).scalar_one()
    return [
        {"done": not missing_rates, "label": "Set garment rates",
         "detail": ("No rate yet for: " + ", ".join(missing_rates)) if missing_rates else "All active garments have a rate.",
         "endpoint": "settings.list_page", "args": {"list_key": "garments"}},
        {"done": staff_accounts > 0, "label": "Add staff logins (optional)",
         "detail": f"{staff_accounts} staff login(s).", "endpoint": "settings.users", "args": {}},
    ]


def customer_counts() -> dict:
    """Counted from saved customers (active only). Categories come from Settings."""
    total = db.session.execute(select(func.count(Customer.id)).filter_by(is_active=True)).scalar_one()
    rows = db.session.execute(
        select(CustomerCategory.name, func.count(Customer.id))
        .join(Customer, Customer.category_id == CustomerCategory.id)
        .where(Customer.is_active.is_(True)).group_by(CustomerCategory.id)
        .order_by(CustomerCategory.sort_order)).all()
    return {"total": total, "by_category": [(name, n) for name, n in rows]}
