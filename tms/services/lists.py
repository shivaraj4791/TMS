"""Configurable lists: customer categories, occasions, payment methods, garment types."""

from __future__ import annotations

from sqlalchemy import func, select

from ..extensions import db
from ..models import SLIP_SECTIONS, CustomerCategory, GarmentType, Occasion, PaymentMethod
from . import audit
from .errors import ValidationError
from .money import parse_rupees

LIST_MODELS = {
    "occasions": (Occasion, "Occasions", "Selected on each bill. Festival and marriage reports use these."),
    "categories": (CustomerCategory, "Customer categories", "Permanent category of a customer."),
    "payment-methods": (PaymentMethod, "Payment methods", "How customers pay."),
    "garments": (GarmentType, "Garments and rates", "Garments offered, their default rate and measurement slip."),
}

SEED = {
    CustomerCategory: ["New", "Regular"],
    Occasion: ["Regular / No special occasion", "Sankranti", "Ugadi", "Eid", "Dussehra",
               "Diwali", "Christmas", "Marriage", "Other"],
    PaymentMethod: ["Cash", "UPI"],
}
# Garment names from the printed bill. Slip sections are editable defaults:
# trousers on the Pant slip, Shirt on the Shirt slip, the rest on both until the owner says otherwise.
SEED_GARMENTS = [("Pant", "pant"), ("Shirt", "shirt"), ("Jeans", "pant"), ("Safari", "shirt,pant"),
                 ("Suit", "shirt,pant"), ("Lalachi", "shirt,pant"), ("West Coat", "shirt,pant"),
                 ("Sherwani", "shirt,pant")]


def seed_defaults() -> None:
    """Insert the starting lists if they are empty. Never inserts rates. Does not commit."""
    for model, names in SEED.items():
        if db.session.execute(select(func.count(model.id))).scalar_one() == 0:
            for i, name in enumerate(names):
                db.session.add(model(name=name, is_system=True, sort_order=i))
    if db.session.execute(select(func.count(GarmentType.id))).scalar_one() == 0:
        for i, (name, sections) in enumerate(SEED_GARMENTS):
            db.session.add(GarmentType(name=name, is_system=True, sort_order=i,
                                       slip_sections=sections, default_rate_paise=None))


def all_items(model):
    return db.session.execute(select(model).order_by(model.sort_order, model.id)).scalars().all()


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Enter a name.")
    if len(name) > 80:
        raise ValidationError("Name must be at most 80 characters.")
    return name


def _check_unique(model, name: str, exclude_id: int | None = None) -> None:
    q = select(model).where(func.lower(model.name) == name.lower())
    existing = db.session.execute(q).scalar_one_or_none()
    if existing and existing.id != exclude_id:
        raise ValidationError(f"'{name}' already exists.")


def _clean_sections(values: list[str]) -> str:
    chosen = [s for s in SLIP_SECTIONS if s in (values or [])]
    if not chosen:
        raise ValidationError("Choose at least one measurement slip (Shirt or Pant).")
    return ",".join(chosen)


def add_item(model, form: dict, user_id: int):
    name = _clean_name(form.get("name"))
    _check_unique(model, name)
    max_order = db.session.execute(select(func.max(model.sort_order))).scalar() or 0
    item = model(name=name, name_te=(form.get("name_te") or "").strip() or None, sort_order=max_order + 1)
    if model is GarmentType:
        item.default_rate_paise = parse_rupees(form.get("rate"), allow_empty=True)
        item.slip_sections = _clean_sections(form.get("slip_sections", []))
    db.session.add(item)
    db.session.flush()
    audit.record(user_id, f"{model.__tablename__}.add", model.__tablename__, item.id, {"name": name})
    return item


def update_item(model, item_id: int, form: dict, user_id: int):
    item = db.session.get(model, item_id)
    if item is None:
        raise ValidationError("That item no longer exists.")
    name = _clean_name(form.get("name"))
    _check_unique(model, name, exclude_id=item.id)
    before = {"name": item.name, "active": item.is_active}
    item.name = name
    item.name_te = (form.get("name_te") or "").strip() or None
    item.is_active = form.get("is_active") in ("1", "on", True)
    if model is GarmentType:
        before["rate_paise"] = item.default_rate_paise
        item.default_rate_paise = parse_rupees(form.get("rate"), allow_empty=True)
        item.slip_sections = _clean_sections(form.get("slip_sections", []))
    if db.session.execute(select(func.count(model.id)).filter_by(is_active=True)).scalar_one() == 0:
        raise ValidationError("Keep at least one active item in this list.")
    audit.record(user_id, f"{model.__tablename__}.update", model.__tablename__, item.id,
                 {"before": before, "name": name, "active": item.is_active})
    return item
