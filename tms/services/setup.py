"""First-run setup: owner account, shop details, first bill number, default lists."""

from __future__ import annotations

from ..extensions import db
from ..models import ROLE_OWNER, User
from . import audit, lists, numbering, settings, users
from .database import immediate_transaction
from .errors import ValidationError


def is_complete() -> bool:
    return users.count_users() > 0


def parse_bill_start(raw: str) -> int:
    text = (raw or "").strip()
    if not text.isdigit():
        raise ValidationError(
            "Enter the first bill number as digits. Example: if your last paper bill was 47327, enter 47328."
        )
    return int(text)


def run_setup(form: dict) -> User:
    """Create everything in one transaction, or nothing."""
    if is_complete():
        raise ValidationError("Setup has already been completed.")
    start = parse_bill_start(form.get("bill_number_start"))
    shop_values = {k: form.get(k, "") for k in
                   ("shop.name", "shop.proprietor", "shop.brand", "shop.phone_1", "shop.phone_2", "shop.address")}
    with immediate_transaction():
        if is_complete():  # re-check under the write lock
            raise ValidationError("Setup has already been completed.")
        owner = users.create_user(form.get("username"), form.get("display_name"), form.get("password"),
                                  ROLE_OWNER, confirm=form.get("confirm"))
        settings.update_many(shop_values, owner.id)
        numbering.set_start(numbering.BILL, start)
        numbering.set_start(numbering.CUSTOMER, 1)
        lists.seed_defaults()
        audit.record(owner.id, "setup.complete", details={"bill_number_start": start})
    db.session.refresh(owner)
    return owner
