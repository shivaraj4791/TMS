"""The 14 main sections. `phase` marks sections not built yet (shown honestly as planned)."""

from flask_babel import lazy_gettext as _l

# (endpoint, label, Bootstrap icon, phase in which it is built; None = available now)
NAV = [
    ("dashboard.index", _l("Dashboard"), "speedometer2", None),
    ("sections.customers", _l("Customers"), "people", 2),
    ("sections.measurements", _l("Measurements"), "rulers", 2),
    ("sections.new_bill", _l("New Bill"), "receipt", 3),
    ("sections.bills", _l("Search Bills"), "search", 3),
    ("sections.orders", _l("Orders"), "scissors", 4),
    ("sections.ready", _l("Ready for Delivery"), "bag-check", 4),
    ("sections.payments", _l("Payments"), "cash-coin", 3),
    ("sections.inventory", _l("Inventory"), "boxes", 7),
    ("sections.staff", _l("Staff"), "person-badge", 7),
    ("sections.expenses", _l("Expenses"), "wallet2", 7),
    ("sections.reports", _l("Reports"), "graph-up", 7),
    ("sections.reminders", _l("Reminders"), "bell", 6),
    ("settings.index", _l("Settings & Backup"), "gear", None),
]

# Phone bottom bar: the five most used places.
MOBILE_BAR = ["dashboard.index", "sections.customers", "sections.new_bill", "sections.orders", "sections.bills"]
