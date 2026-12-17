"""The 14 main sections. `phase` marks sections not built yet (shown honestly as planned)."""

from flask_babel import lazy_gettext as _l

# (endpoint, label, Bootstrap icon, phase in which it is built; None = available now)
NAV = [
    ("dashboard.index", _l("Dashboard"), "speedometer2", None),
    ("customers.index", _l("Customers"), "people", None),
    ("measurements.index", _l("Measurements"), "rulers", None),
    ("bills.new", _l("New Bill"), "receipt", None),
    ("bills.index", _l("Search Bills"), "search", None),
    ("orders.index", _l("Orders"), "scissors", None),
    ("orders.ready", _l("Ready for Delivery"), "bag-check", None),
    ("sections.payments", _l("Payments"), "cash-coin", 3),
    ("sections.inventory", _l("Inventory"), "boxes", 7),
    ("sections.staff", _l("Staff"), "person-badge", 7),
    ("sections.expenses", _l("Expenses"), "wallet2", 7),
    ("sections.reports", _l("Reports"), "graph-up", 7),
    ("sections.reminders", _l("Reminders"), "bell", 6),
    ("settings.index", _l("Settings & Backup"), "gear", None),
]

# Phone bottom bar: the five most used places.
MOBILE_BAR = ["dashboard.index", "customers.index", "bills.new", "orders.index", "bills.index"]
