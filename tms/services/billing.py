"""Quick bill: bill number, customer, dresses per garment, amounts, advance.

One transaction creates the bill, its items, its order (status Received), the
order history entry and the advance payment. Bill numbers are never reused.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, or_, select

from ..extensions import db
from ..models import (
    BILL_ACTIVE,
    BILL_CANCELLED,
    Bill,
    BillItem,
    Customer,
    GarmentType,
    Occasion,
    Order,
    OrderStatusHistory,
    Payment,
    PaymentMethod,
    utcnow,
)
from . import audit, customers, numbering, settings
from .errors import NotAllowed, ValidationError
from .money import format_inr, parse_rupees
from .phones import normalize_phone


class NeedCustomerChoice(ValidationError):
    """The mobile number belongs to saved customer(s) with a different name: ask which one."""

    def __init__(self, matches: list[Customer]):
        self.matches = matches
        super().__init__("This mobile number is already saved. Choose the customer, or save as a new customer.")


@dataclass
class ItemInput:
    garment: GarmentType
    quantity: int
    rate_paise: int | None
    amount_paise: int


def _int(raw, label: str, *, minimum: int = 0, maximum: int = 999) -> int:
    text = (raw or "").strip() if isinstance(raw, str) or raw is None else str(raw)
    if not text:
        return 0
    if not re.fullmatch(r"\d+", text):
        raise ValidationError(f"{label} must be a whole number.")
    value = int(text)
    if not minimum <= value <= maximum:
        raise ValidationError(f"{label} must be between {minimum} and {maximum}.")
    return value


def _date(raw, label: str) -> date | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError(f"{label} must be a valid date.") from None


def active_garments() -> list[GarmentType]:
    return list(db.session.execute(select(GarmentType).filter_by(is_active=True)
                                   .order_by(GarmentType.sort_order)).scalars())


def active_occasions() -> list[Occasion]:
    return list(db.session.execute(select(Occasion).filter_by(is_active=True).order_by(Occasion.sort_order)).scalars())


def active_methods() -> list[PaymentMethod]:
    return list(db.session.execute(select(PaymentMethod).filter_by(is_active=True)
                                   .order_by(PaymentMethod.sort_order)).scalars())


def default_delivery_date(today: date | None = None) -> date | None:
    days = settings.get("bill.default_delivery_days")
    return (today or date.today()) + timedelta(days=days) if days else None


def read_items(form: dict) -> list[ItemInput]:
    items = []
    for g in active_garments():
        qty = _int(form.get(f"qty_{g.id}"), f"Number of {g.name}")
        amount_raw = (form.get(f"amount_{g.id}") or "").strip()
        if not qty:
            if amount_raw:
                raise ValidationError(f"Enter how many {g.name} for the amount given.")
            continue
        if amount_raw:
            items.append(ItemInput(g, qty, None, parse_rupees(amount_raw)))
        elif g.default_rate_paise is not None:
            items.append(ItemInput(g, qty, g.default_rate_paise, qty * g.default_rate_paise))
        else:
            items.append(ItemInput(g, qty, None, 0))
    if not items:
        raise ValidationError("Enter how many dresses (at least one garment).")
    return items


def format_bill_no(value: int, *, paper: bool = False) -> str:
    prefix = "" if paper else settings.get("bill.number_prefix")
    return numbering.format_number(value, prefix=prefix, min_digits=settings.get("bill.number_min_digits"))


def find_bill_by_no(bill_no: str) -> Bill | None:
    return db.session.execute(select(Bill).filter_by(bill_no=bill_no)).scalar_one_or_none()


def _paper_number(raw: str) -> str:
    text = (raw or "").strip()
    if not re.fullmatch(r"\d{1,9}", text):
        raise ValidationError("Enter the red bill number from the paper book (digits only).")
    bill_no = format_bill_no(int(text), paper=True)
    existing = find_bill_by_no(bill_no)
    if existing:
        raise ValidationError(f"Bill number {bill_no} is already used (bill of {existing.customer_name_on_bill}).")
    return bill_no


def _next_auto_number() -> str:
    for _ in range(10_000):
        bill_no = format_bill_no(numbering.allocate(numbering.BILL))
        if find_bill_by_no(bill_no) is None:  # skip numbers already typed from the paper book
            return bill_no
    raise ValidationError("Could not find a free bill number. Check the bill number in Settings.")


def _resolve_customer(form: dict, user_id: int) -> Customer:
    name = re.sub(r"\s+", " ", (form.get("full_name") or "").strip())
    phone_raw, phone_e164 = normalize_phone(form.get("phone"))
    choice = (form.get("customer_choice") or "").strip()
    if choice and choice != "new":
        customer = db.session.get(Customer, int(choice)) if choice.isdigit() else None
        if customer is None or customer.phone_e164 != phone_e164:
            raise ValidationError("Choose one of the customers listed for this mobile number.")
    else:
        matches = customers.find_by_phone(phone_e164)
        same = [c for c in matches if c.full_name.casefold() == name.casefold()]
        if choice == "new" or not matches:
            customer = customers.register(
                {"full_name": name, "phone": phone_raw, "category_id": customers.default_category_id()},
                user_id, confirm_duplicate=True)
            return customer
        if len(same) == 1:
            customer = same[0]
        else:
            raise NeedCustomerChoice(matches)
    if not customer.is_active:
        raise ValidationError(f"{customer.full_name} is switched off. Switch them on in Customers first.")
    return customer


def new_customer_token() -> str:
    return secrets.token_urlsafe(24)  # 192 bits: cannot be guessed


def renew_customer_link(bill: Bill, user_id: int) -> None:
    """Owner: make the old QR/link stop working (for example if a bill photo was shared)."""
    bill.customer_token = new_customer_token()
    audit.record(user_id, "bill.customer_link_renewed", "bill", bill.id, {"bill_no": bill.bill_no})


def create_quick_bill(form: dict, user_id: int) -> Bill:
    """Must run inside immediate_transaction(). Validates everything before using a number."""
    name = re.sub(r"\s+", " ", (form.get("full_name") or "").strip())
    if not name:
        raise ValidationError("Enter the customer's name.")
    if len(name) > 120:
        raise ValidationError("Name must be at most 120 characters.")
    phone_raw, _ = normalize_phone(form.get("phone"))
    items = read_items(form)
    subtotal = sum(i.amount_paise for i in items)
    discount = parse_rupees(form.get("discount"), allow_empty=True) or 0
    if discount > subtotal:
        raise ValidationError("Discount cannot be more than the total.")
    final = subtotal - discount
    advance = parse_rupees(form.get("advance"), allow_empty=True) or 0
    if advance > final:
        raise ValidationError(f"Advance ({format_inr(advance)}) cannot be more than the bill total "
                              f"({format_inr(final)}).")
    method = None
    if advance:
        method = db.session.get(PaymentMethod, _int(form.get("method_id"), "Payment method", maximum=10**9))
        if method is None or not method.is_active:
            raise ValidationError("Choose how the advance was paid.")
    bill_date = _date(form.get("bill_date"), "Bill date") or date.today()
    if bill_date > date.today():
        raise ValidationError("Bill date cannot be in the future.")
    delivery = _date(form.get("expected_delivery_date"), "Delivery date")
    if delivery and delivery < bill_date:
        raise ValidationError("Delivery date cannot be before the bill date.")
    occasion = None
    if (form.get("occasion_id") or "").strip():
        occasion = db.session.get(Occasion, _int(form.get("occasion_id"), "Occasion", maximum=10**9))
        if occasion is None:
            raise ValidationError("Choose a valid occasion.")
    notes = (form.get("notes") or "").strip() or None
    paper = form.get("number_mode") == "paper"
    bill_no = _paper_number(form.get("paper_no")) if paper else None

    customer = _resolve_customer(form, user_id)
    if not paper:
        bill_no = _next_auto_number()
    bill = Bill(customer_token=new_customer_token(), bill_no=bill_no, number_source="paper" if paper else "auto", bill_date=bill_date,
                customer_id=customer.id, customer_name_on_bill=name, phone_on_bill=phone_raw,
                occasion_id=occasion.id if occasion else None, expected_delivery_date=delivery,
                subtotal_paise=subtotal, discount_paise=discount, final_paise=final, paid_paise=0,
                is_quick=True, notes=notes, created_by_user_id=user_id)
    db.session.add(bill)
    db.session.flush()
    for line_no, i in enumerate(items, start=1):
        db.session.add(BillItem(bill_id=bill.id, line_no=line_no, garment_type_id=i.garment.id, quantity=i.quantity,
                                rate_paise=i.rate_paise, amount_paise=i.amount_paise))
    order = Order(bill_id=bill.id, status="received", due_date=delivery)
    db.session.add(order)
    db.session.flush()
    db.session.add(OrderStatusHistory(order_id=order.id, from_status=None, to_status="received",
                                      changed_by_user_id=user_id, note="Bill saved"))
    if advance:
        _add_payment(bill, "advance", advance, method, bill_date, None, None, user_id)
    audit.record(user_id, "bill.create", "bill", bill.id,
                 {"bill_no": bill_no, "source": bill.number_source, "final_paise": final, "advance_paise": advance})
    db.session.flush()
    db.session.refresh(bill)
    return bill


def _add_payment(bill, kind, amount, method, paid_on, reference, note, user_id, reverses=None) -> Payment:
    pay = Payment(bill_id=bill.id, kind=kind, amount_paise=amount, method_id=method.id if method else None,
                  paid_on=paid_on, reference=reference, note=note, created_by_user_id=user_id,
                  reverses_payment_id=reverses.id if reverses else None)
    db.session.add(pay)
    bill.paid_paise += -amount if kind == "reversal" else amount
    db.session.flush()
    return pay


def add_payment(bill: Bill, form: dict, user_id: int) -> Payment:
    if bill.status != BILL_ACTIVE:
        raise ValidationError("This bill is cancelled. Payments cannot be added.")
    amount = parse_rupees(form.get("amount"))
    if amount <= 0:
        raise ValidationError("Enter an amount above zero.")
    if amount > bill.balance_paise:
        raise ValidationError(f"The balance is only {format_inr(bill.balance_paise)}.")
    method = db.session.get(PaymentMethod, _int(form.get("method_id"), "Payment method", maximum=10**9))
    if method is None or not method.is_active:
        raise ValidationError("Choose how it was paid.")
    paid_on = _date(form.get("paid_on"), "Payment date") or date.today()
    if paid_on > date.today():
        raise ValidationError("Payment date cannot be in the future.")
    ref = (form.get("reference") or "").strip()[:60] or None
    pay = _add_payment(bill, "payment", amount, method, paid_on, ref, None, user_id)
    audit.record(user_id, "payment.add", "payment", pay.id, {"bill_no": bill.bill_no, "amount_paise": amount})
    return pay


def reverse_payment(bill: Bill, payment_id: int, reason: str, user_id: int) -> Payment:
    """Owner correction: a new reversal row; the wrong payment stays on record."""
    original = db.session.get(Payment, payment_id)
    if original is None or original.bill_id != bill.id or original.kind == "reversal":
        raise ValidationError("That payment cannot be reversed.")
    if db.session.execute(select(Payment).filter_by(reverses_payment_id=original.id)).scalar_one_or_none():
        raise ValidationError("That payment has already been reversed.")
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Enter the reason for the correction.")
    pay = _add_payment(bill, "reversal", original.amount_paise, original.method, date.today(), None, reason,
                       user_id, reverses=original)
    audit.record(user_id, "payment.reverse", "payment", pay.id,
                 {"bill_no": bill.bill_no, "reverses": original.id, "reason": reason})
    return pay


def cancel_bill(bill: Bill, reason: str, user_id: int) -> None:
    if bill.status == BILL_CANCELLED:
        raise NotAllowed("This bill is already cancelled.")
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("Enter the reason for cancelling.")
    if bill.order.status == "delivered":
        raise NotAllowed("Delivered bills cannot be cancelled.")
    bill.status, bill.cancelled_at, bill.cancelled_by_user_id, bill.cancel_reason = \
        BILL_CANCELLED, utcnow(), user_id, reason
    order = bill.order
    db.session.add(OrderStatusHistory(order_id=order.id, from_status=order.status, to_status="cancelled",
                                      changed_by_user_id=user_id, note=reason))
    order.status = "cancelled"
    audit.record(user_id, "bill.cancel", "bill", bill.id, {"bill_no": bill.bill_no, "reason": reason})


def search(query: str, limit: int = 50) -> list[Bill]:
    """By bill number (with or without zeros/prefix), customer name, mobile or customer ID."""
    q = (query or "").strip()
    if not q:
        return []
    conditions = [func.lower(Bill.bill_no) == q.lower()]
    if re.fullmatch(r"\d{1,9}", q):
        conditions += [Bill.bill_no == format_bill_no(int(q)), Bill.bill_no == format_bill_no(int(q), paper=True)]
    customer_ids = [c.id for c in customers.search(q, include_inactive=True, limit=200)]
    if customer_ids:
        conditions.append(Bill.customer_id.in_(customer_ids))
    stmt = select(Bill).where(or_(*conditions)).order_by(Bill.bill_date.desc(), Bill.id.desc()).limit(limit)
    return list(db.session.execute(stmt).scalars())


def bills_for_customer(customer_id: int) -> list[Bill]:
    return list(db.session.execute(select(Bill).filter_by(customer_id=customer_id)
                                   .order_by(Bill.bill_date.desc(), Bill.id.desc())).scalars())


def dresses_text(bill: Bill) -> str:
    return ", ".join(f"{i.quantity} {i.garment_type.name}" for i in bill.items)


# ---------- measurements for each dress on a bill ----------

def _check_measurable(bill: Bill, item: BillItem) -> None:
    if item.bill_id != bill.id:
        raise ValidationError("That dress is not on this bill.")
    if bill.status != BILL_ACTIVE:
        raise ValidationError("This bill is cancelled.")
    if bill.order.status == "delivered":
        raise ValidationError("This order is delivered; its measurements can no longer be changed.")


def _link_snapshot(bill: Bill, item: BillItem, snap, user_id: int, how: str) -> None:
    previous = item.snapshot_id
    item.snapshot_id = snap.id
    audit.record(user_id, "bill.measurements", "bill_item", item.id,
                 {"bill_no": bill.bill_no, "snapshot": snap.id, "replaced": previous, "how": how})


def measure_item(bill: Bill, item: BillItem, form: dict, user_id: int, *, update_profile: bool) -> None:
    """Typed measurements for one dress: a locked copy for this bill, and optionally a new
    version of the customer's saved measurements."""
    from . import measurements
    _check_measurable(bill, item)
    customer, garment = bill.customer, item.garment_type
    if update_profile:
        profile = measurements.save_profile(customer, garment, form, user_id, source="bill")
        snap = measurements.snapshot_from_profile(profile, user_id)
    else:
        if not measurements.read_values(garment, form) and not (form.get("design_notes") or form.get("notes")):
            raise ValidationError("Enter at least one measurement or note.")
        snap = measurements.snapshot_from_form(customer, garment, form, user_id)
    _link_snapshot(bill, item, snap, user_id, "typed")


def use_saved_measurements(bill: Bill, item: BillItem, user_id: int) -> None:
    from . import measurements
    _check_measurable(bill, item)
    profile = measurements.latest_profile(bill.customer_id, item.garment_type_id)
    if profile is None:
        raise ValidationError(f"No saved {item.garment_type.name} measurements for this customer yet.")
    _link_snapshot(bill, item, measurements.snapshot_from_profile(profile, user_id), user_id, "saved")
