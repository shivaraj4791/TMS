"""Customer registration, editing, duplicate-mobile detection and search."""

from __future__ import annotations

import re
from datetime import date

from sqlalchemy import func, or_, select

from ..extensions import db
from ..models import Customer, CustomerCategory
from . import audit, numbering, settings
from .errors import ValidationError
from .phones import normalize_phone

EDITABLE = ("full_name", "phone_raw", "alt_phone_raw", "address", "category_id", "birthday", "notes")


class DuplicatePhone(ValidationError):
    """Raised when the mobile number is already on file and the user has not confirmed."""

    def __init__(self, matches: list[Customer]):
        self.matches = matches
        names = ", ".join(f"{c.full_name} ({c.customer_code})" for c in matches)
        super().__init__(f"This mobile number is already saved for: {names}. "
                         "Tick “Same number is correct” to save anyway (for example, family members).")


def _parse_date(raw, label: str, *, required: bool = False) -> date | None:
    text = (raw or "").strip() if isinstance(raw, str) or raw is None else raw
    if not text:
        if required:
            raise ValidationError(f"Enter the {label}.")
        return None
    if isinstance(text, date):
        return text
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError(f"The {label} must be a valid date.") from None


def _clean(form: dict) -> dict:
    name = re.sub(r"\s+", " ", (form.get("full_name") or "").strip())
    if not name:
        raise ValidationError("Enter the customer's name.")
    if len(name) > 120:
        raise ValidationError("Name must be at most 120 characters.")
    phone_raw, phone_e164 = normalize_phone(form.get("phone"))
    alt = (form.get("alt_phone") or "").strip() or None
    if alt:
        alt = normalize_phone(alt)[0]
    try:
        category_id = int(form.get("category_id") or 0)
    except ValueError:
        category_id = 0
    category = db.session.get(CustomerCategory, category_id)
    if category is None or not category.is_active:
        raise ValidationError("Choose a customer category.")
    birthday = _parse_date(form.get("birthday"), "birthday")
    if birthday and birthday > date.today():
        raise ValidationError("Birthday cannot be in the future.")
    address = (form.get("address") or "").strip() or None
    notes = (form.get("notes") or "").strip() or None
    if address and len(address) > 500 or notes and len(notes) > 2000:
        raise ValidationError("Address or notes are too long.")
    return {"full_name": name, "phone_raw": phone_raw, "phone_e164": phone_e164, "alt_phone_raw": alt,
            "address": address, "category_id": category.id, "birthday": birthday, "notes": notes}


def find_by_phone(phone_e164: str, exclude_id: int | None = None) -> list[Customer]:
    q = select(Customer).filter_by(phone_e164=phone_e164).order_by(Customer.id)
    return [c for c in db.session.execute(q).scalars() if c.id != exclude_id]


def default_category_id() -> int | None:
    row = db.session.execute(select(CustomerCategory.id).filter_by(name="New", is_active=True)).scalar()
    return row or db.session.execute(
        select(CustomerCategory.id).filter_by(is_active=True).order_by(CustomerCategory.sort_order)).scalar()


def next_code_preview() -> str | None:
    value = numbering.peek_next(numbering.CUSTOMER)
    return None if value is None else _format_code(value)


def _format_code(value: int) -> str:
    return numbering.format_number(value, prefix=settings.get("customers.code_prefix"), min_digits=5)


def register(form: dict, user_id: int, *, confirm_duplicate: bool = False) -> Customer:
    """Create a customer. Must run inside immediate_transaction() (allocates the customer code)."""
    data = _clean(form)
    matches = find_by_phone(data["phone_e164"])
    if matches and not confirm_duplicate:
        raise DuplicatePhone(matches)
    registered_on = _parse_date(form.get("registered_on"), "registration date") or date.today()
    code = _format_code(numbering.allocate(numbering.CUSTOMER))
    customer = Customer(customer_code=code, registered_on=registered_on, created_by_user_id=user_id, **data)
    db.session.add(customer)
    db.session.flush()
    audit.record(user_id, "customer.create", "customer", customer.id,
                 {"code": code, "duplicate_phone_confirmed": bool(matches)})
    return customer


def update(customer: Customer, form: dict, user_id: int, *, confirm_duplicate: bool = False) -> list[str]:
    data = _clean(form)
    if data["phone_e164"] != customer.phone_e164:
        matches = find_by_phone(data["phone_e164"], exclude_id=customer.id)
        if matches and not confirm_duplicate:
            raise DuplicatePhone(matches)
    changed = [k for k, v in data.items() if getattr(customer, k) != v]
    for k in changed:
        setattr(customer, k, data[k])
    if changed:
        audit.record(user_id, "customer.update", "customer", customer.id, {"fields": changed})
    return changed


def set_active(customer: Customer, active: bool, user_id: int) -> None:
    customer.is_active = active
    audit.record(user_id, "customer.activate" if active else "customer.deactivate", "customer", customer.id)


def search(query: str, *, include_inactive: bool = False, limit: int = 50) -> list[Customer]:
    """Match customer ID (exact), phone digits, or part of the name. Bill numbers join in Phase 3."""
    q = (query or "").strip()
    if not q:
        return []
    conditions = [func.lower(Customer.customer_code) == q.lower(),
                  Customer.full_name.ilike(f"%{_escape_like(q)}%", escape="\\")]
    digits = re.sub(r"\D", "", q)
    if len(digits) >= 4:
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        conditions.append(Customer.phone_e164.contains(digits))
        conditions.append(Customer.alt_phone_raw.contains(digits))
    stmt = select(Customer).where(or_(*conditions))
    if not include_inactive:
        stmt = stmt.where(Customer.is_active.is_(True))
    stmt = stmt.order_by(Customer.full_name, Customer.id).limit(limit)
    return list(db.session.execute(stmt).scalars())


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def recent(limit: int = 20) -> list[Customer]:
    return list(db.session.execute(select(Customer).order_by(Customer.id.desc()).limit(limit)).scalars())
