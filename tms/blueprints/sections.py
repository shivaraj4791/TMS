"""Sections planned for later phases. Each says plainly when it will be built."""

from flask import Blueprint, render_template

bp = Blueprint("sections", __name__)

PLANNED = {
    "customers": ("Customers", 2, "Register customers, find them by name, phone, customer ID or bill number, and see their full history."),
    "measurements": ("Measurements", 2, "Shirt and Pant slips with your own position names, history, and printable slips."),
    "new_bill": ("New Bill", 3, "Bill with occasion, garments, measurements, camera, advance and balance. Saving creates the order."),
    "bills": ("Search Bills", 3, "Find a bill and see the digital bill, original photos, exact measurements, payments and status."),
    "orders": ("Orders", 4, "Track each garment from received to delivered."),
    "ready": ("Ready for Delivery", 4, "Orders that are ready, with the customer's balance and a WhatsApp message."),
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
