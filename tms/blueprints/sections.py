"""Sections planned for later phases. Each says plainly when it will be built."""

from flask import Blueprint, render_template

bp = Blueprint("sections", __name__)

PLANNED = {
    "payments": ("Payments", 3, "Advance, part payments and balances, with a full history."),
    "inventory": ("Inventory", 7, "Fabric and material stock."),
    "staff": ("Staff", 7, "Staff details and order assignment."),
    "expenses": ("Expenses", 7, "Daily shop expenses."),
    "reports": ("Reports", 7, "Sales, collections, festival and marriage orders, from your real records."),
    "reminders": ("Reminders", 6, "Delivery, pending payment and birthday reminders through WhatsApp."),
}


def _make_view(key):
    def view():
        title, phase, text = PLANNED[key]
        return render_template("sections/planned.html", title=title, phase=phase, text=text)
    view.__name__ = key
    return view


for _key in PLANNED:
    bp.add_url_rule(f"/{_key.replace('_', '-')}", endpoint=_key, view_func=_make_view(_key))
