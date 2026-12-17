"""Payments list and shop reports. Every figure is counted from saved records; nothing is estimated."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import case, func, select

from ..extensions import db
from ..models import BILL_ACTIVE, Bill, BillItem, GarmentType, Occasion, Payment, PaymentMethod
from .errors import ValidationError

MAX_DAYS = 3660


def parse_range(start: str | None, end: str | None, today: date) -> tuple[date, date]:
    """Dates from the form (YYYY-MM-DD). Empty means today. Start after end is an error."""
    try:
        s = date.fromisoformat(start) if start else today
        e = date.fromisoformat(end) if end else (s if start else today)
    except ValueError as exc:
        raise ValidationError("Choose dates from the calendar.") from exc
    if s > e:
        raise ValidationError("The 'from' date is after the 'to' date.")
    if (e - s).days > MAX_DAYS:
        raise ValidationError("Choose at most ten years.")
    return s, e


def _signed():
    return case((Payment.kind == "reversal", -Payment.amount_paise), else_=Payment.amount_paise)


@dataclass
class PaymentDay:
    rows: list
    by_method: list[tuple[str, int]] = field(default_factory=list)
    total_paise: int = 0


def payments_between(start: date, end: date) -> PaymentDay:
    rows = db.session.execute(
        select(Payment, Bill).join(Bill, Bill.id == Payment.bill_id)
        .where(Payment.paid_on.between(start, end)).order_by(Payment.paid_on.desc(), Payment.id.desc())
    ).all()
    by_method = db.session.execute(
        select(func.coalesce(PaymentMethod.name, "—"), func.sum(_signed()))
        .select_from(Payment).outerjoin(PaymentMethod, PaymentMethod.id == Payment.method_id)
        .where(Payment.paid_on.between(start, end)).group_by(PaymentMethod.id).order_by(PaymentMethod.sort_order)
    ).all()
    return PaymentDay(rows=rows, by_method=[(n, int(t)) for n, t in by_method],
                      total_paise=sum(int(t) for _, t in by_method))


@dataclass
class Summary:
    bills: int
    billed_paise: int
    cancelled: int
    collected_paise: int
    outstanding_bills: int
    outstanding_paise: int
    by_occasion: list[tuple[str, int, int]]
    by_garment: list[tuple[str, int]]


def summary(start: date, end: date) -> Summary:
    in_range = Bill.bill_date.between(start, end)
    bills, billed = db.session.execute(
        select(func.count(Bill.id), func.coalesce(func.sum(Bill.final_paise), 0))
        .where(in_range, Bill.status == BILL_ACTIVE)).one()
    cancelled = db.session.execute(
        select(func.count(Bill.id)).where(in_range, Bill.status != BILL_ACTIVE)).scalar_one()
    collected = db.session.execute(
        select(func.coalesce(func.sum(_signed()), 0)).where(Payment.paid_on.between(start, end))).scalar_one()
    # Outstanding is as of now, across all active bills (not limited to the dates).
    out_n, out_sum = db.session.execute(
        select(func.count(Bill.id), func.coalesce(func.sum(Bill.final_paise - Bill.paid_paise), 0))
        .where(Bill.status == BILL_ACTIVE, Bill.final_paise > Bill.paid_paise)).one()
    by_occasion = db.session.execute(
        select(func.coalesce(Occasion.name, "Not given"), func.count(Bill.id), func.coalesce(func.sum(Bill.final_paise), 0))
        .select_from(Bill).outerjoin(Occasion, Occasion.id == Bill.occasion_id)
        .where(in_range, Bill.status == BILL_ACTIVE).group_by(Occasion.id).order_by(func.count(Bill.id).desc())
    ).all()
    by_garment = db.session.execute(
        select(GarmentType.name, func.sum(BillItem.quantity))
        .select_from(BillItem).join(Bill, Bill.id == BillItem.bill_id)
        .join(GarmentType, GarmentType.id == BillItem.garment_type_id)
        .where(in_range, Bill.status == BILL_ACTIVE).group_by(GarmentType.id).order_by(GarmentType.sort_order)
    ).all()
    return Summary(int(bills), int(billed), int(cancelled), int(collected), int(out_n), int(out_sum),
                   [(n, int(c), int(t)) for n, c, t in by_occasion], [(n, int(q)) for n, q in by_garment])
