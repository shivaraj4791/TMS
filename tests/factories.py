"""Helpers that create obviously fake records for tests."""

from sqlalchemy import select

from tms.extensions import db
from tms.models import CustomerCategory, GarmentType
from tms.services import customers
from tms.services.database import immediate_transaction


def category_id(name="New"):
    return db.session.execute(select(CustomerCategory.id).filter_by(name=name)).scalar_one()


def garment(name):
    return db.session.execute(select(GarmentType).filter_by(name=name)).scalar_one()


def make_customer(name="Test Customer", phone="9000000001", user_id=1, **extra):
    form = {"full_name": name, "phone": phone, "category_id": category_id(), **extra}
    with immediate_transaction():
        c = customers.register(form, user_id, confirm_duplicate=extra.get("confirm", False))
    return c
