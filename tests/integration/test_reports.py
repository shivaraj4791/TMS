"""Payments page and Reports: real figures only, corrections subtract, cancelled bills excluded."""

from datetime import date, timedelta

import pytest

from tms.extensions import db
from tms.models import Bill
from tms.services import billing, reports
from tms.services.database import immediate_transaction
from tms.services.errors import ValidationError

from .test_quick_bill import gid, make_bill, mid


def test_empty_shop_shows_zeros(setup_done):
    with setup_done.app_context():
        today = date.today()
        s = reports.summary(today, today)
        assert (s.bills, s.billed_paise, s.collected_paise, s.outstanding_paise) == (0, 0, 0, 0)
        assert reports.payments_between(today, today).total_paise == 0


def test_figures_from_bills_payments_reversals_and_cancellations(setup_done):
    with setup_done.app_context():
        today = date.today()
        a = make_bill(**{f"qty_{gid('Shirt')}": "2", f"amount_{gid('Shirt')}": "1000", "advance": "300",
                         "method_id": str(mid("Cash"))})
        b = make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "500", "advance": "500",
                         "method_id": str(mid("UPI"))})
        c = make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "400"})
        with immediate_transaction():
            billing.add_payment(a, {"amount": "200", "method_id": str(mid("Cash"))}, 1)
        with immediate_transaction():
            billing.reverse_payment(b, db.session.get(Bill, b.id).payments[0].id, "Test wrong entry", 1)
        with immediate_transaction():
            billing.cancel_bill(c, "Test", 1)

        day = reports.payments_between(today, today)
        assert day.total_paise == 30000 + 20000 + 50000 - 50000
        assert dict(day.by_method) == {"Cash": 50000, "UPI": 0}
        s = reports.summary(today, today)
        assert (s.bills, s.billed_paise, s.cancelled, s.collected_paise) == (2, 150000, 1, 50000)
        assert (s.outstanding_bills, s.outstanding_paise) == (2, 50000 + 50000)
        assert dict(s.by_garment) == {"Pant": 1, "Shirt": 2}
        yesterday = today - timedelta(days=1)
        assert reports.summary(yesterday, yesterday).bills == 0


def test_range_parsing():
    t = date(2026, 12, 17)
    assert reports.parse_range(None, None, t) == (t, t)
    assert reports.parse_range("2026-12-01", "", t) == (date(2026, 12, 1), date(2026, 12, 1))
    for bad in (("2026-12-18", "2026-12-01"), ("xx", None)):
        with pytest.raises(ValidationError):
            reports.parse_range(*bad, t)


def test_pages(setup_done, owner_client, staff_client):
    with setup_done.app_context():
        make_bill(**{f"qty_{gid('Shirt')}": "1", f"amount_{gid('Shirt')}": "700", "advance": "700",
                     "method_id": str(mid("Cash"))})
    page = staff_client.get("/payments").get_data(as_text=True)
    assert "₹700.00" in page and "47328" in page
    assert staff_client.get("/reports").status_code == 403
    page = owner_client.get("/reports").get_data(as_text=True)
    assert "₹700.00" in page and "Shirt" in page
    r = owner_client.get("/reports?start=2026-12-18&end=2026-12-01", follow_redirects=True)
    assert r.status_code == 200 and b"after the" in r.data
