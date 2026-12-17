import re
from datetime import date, timedelta
from urllib.parse import unquote

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from tms.extensions import db
from tms.models import Bill, Customer, GarmentType, Notification, Order, PaymentMethod
from tms.services import billing, notifications, numbering, orders
from tms.services.database import immediate_transaction
from tms.services.errors import NotAllowed, ValidationError

from ..factories import make_customer


def gid(name):
    return db.session.execute(db.select(GarmentType.id).filter_by(name=name)).scalar_one()


def mid(name="Cash"):
    return db.session.execute(db.select(PaymentMethod.id).filter_by(name=name)).scalar_one()


def form(**kw):
    f = {"full_name": "Test Customer", "phone": "9000000001", "number_mode": "auto"}
    f.update(kw)
    return f


def make_bill(**kw) -> Bill:
    with immediate_transaction():
        return billing.create_quick_bill(form(**kw), 1)


def test_quick_bill_creates_customer_bill_order_and_advance(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Shirt')}": "2", f"amount_{gid('Shirt')}": "700",
                            f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "450.50",
                            "advance": "500", "method_id": str(mid("UPI"))})
        assert bill.bill_no == "47328" and bill.number_source == "auto"
        assert billing.dresses_text(bill) == "1 Pant, 2 Shirt"
        assert (bill.subtotal_paise, bill.final_paise, bill.paid_paise, bill.balance_paise) == (115050, 115050, 50000, 65050)
        assert bill.order.status == "received" and bill.order.history[0].to_status == "received"
        assert bill.payments[0].kind == "advance" and bill.payments[0].method.name == "UPI"
        assert bill.customer.full_name == "Test Customer" and bill.customer.phone_e164 == "+919000000001"


def test_unique_sequential_numbers_and_rollback_does_not_consume(setup_done):
    with setup_done.app_context():
        a = make_bill(**{f"qty_{gid('Pant')}": "1"})
        with pytest.raises(ValidationError):
            make_bill(**{f"qty_{gid('Pant')}": "1", "advance": "5"})  # advance > total 0
        b = make_bill(**{f"qty_{gid('Pant')}": "1"})
        assert (a.bill_no, b.bill_no) == ("47328", "47329")


def test_paper_number_kept_and_auto_skips_it(setup_done):
    with setup_done.app_context():
        p = make_bill(number_mode="paper", paper_no="47328", **{f"qty_{gid('Shirt')}": "1"})
        assert p.bill_no == "47328" and p.number_source == "paper"
        with pytest.raises(ValidationError, match="already used"):
            make_bill(number_mode="paper", paper_no="047328", **{f"qty_{gid('Shirt')}": "1"})
        auto = make_bill(**{f"qty_{gid('Shirt')}": "1"})
        assert auto.bill_no == "47329"


def test_rate_from_settings_used_when_amount_empty(setup_done):
    with setup_done.app_context():
        db.session.get(GarmentType, gid("Shirt")).default_rate_paise = 35000
        db.session.commit()
        bill = make_bill(**{f"qty_{gid('Shirt')}": "3"})
        item = bill.items[0]
        assert (item.rate_paise, item.amount_paise, bill.final_paise) == (35000, 105000, 105000)


@pytest.mark.parametrize("extra,msg", [
    ({}, "at least one garment"),
    ({"qty_X": "1", "full_name": ""}, "customer's name"),
    ({"qty_X": "1", "phone": "123"}, "10-digit"),
    ({"qty_X": "abc"}, "whole number"),
    ({"amount_X": "100"}, "how many"),
    ({"qty_X": "1", "amount_X": "100", "discount": "200"}, "Discount cannot"),
    ({"qty_X": "1", "amount_X": "100", "advance": "100.001"}, "2 decimal"),
    ({"qty_X": "1", "expected_delivery_date": "2000-01-01"}, "before the bill date"),
    ({"qty_X": "1", "number_mode": "paper", "paper_no": "4a"}, "red bill number"),
])
def test_quick_bill_validation(setup_done, extra, msg):
    with setup_done.app_context():
        g = gid("Pant")
        f = {k.replace("X", str(g)): v for k, v in extra.items()}
        with pytest.raises(ValidationError, match=msg):
            make_bill(**f)
        assert db.session.execute(db.select(db.func.count(Bill.id))).scalar() == 0
        assert numbering.peek_next(numbering.BILL) == 47328


def test_existing_customer_by_phone_and_name_is_reused(setup_done):
    with setup_done.app_context():
        c = make_customer("Test Ravi", "9000000001")
        bill = make_bill(full_name="test ravi", **{f"qty_{gid('Pant')}": "1"})
        assert bill.customer_id == c.id
        assert db.session.execute(db.select(db.func.count(Customer.id))).scalar() == 1


def test_same_phone_different_name_asks_who(setup_done):
    with setup_done.app_context():
        c = make_customer("Test Ravi", "9000000001")
        with pytest.raises(billing.NeedCustomerChoice) as exc:
            make_bill(full_name="Test Brother", **{f"qty_{gid('Pant')}": "1"})
        assert [m.id for m in exc.value.matches] == [c.id]
        b1 = make_bill(full_name="Test Brother", customer_choice=str(c.id), **{f"qty_{gid('Pant')}": "1"})
        assert b1.customer_id == c.id and b1.customer_name_on_bill == "Test Brother"
        b2 = make_bill(full_name="Test Brother", customer_choice="new", **{f"qty_{gid('Pant')}": "1"})
        assert b2.customer_id != c.id and b2.customer.full_name == "Test Brother"


def test_partial_payments_and_outstanding(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "1000",
                            "advance": "300", "method_id": str(mid())})
        billing.add_payment(bill, {"amount": "200", "method_id": str(mid("UPI"))}, 1)
        db.session.commit()
        assert bill.balance_paise == 50000
        with pytest.raises(ValidationError, match="balance is only"):
            billing.add_payment(bill, {"amount": "600", "method_id": str(mid())}, 1)
        billing.add_payment(bill, {"amount": "500", "method_id": str(mid())}, 1)
        db.session.commit()
        assert bill.balance_paise == 0 and len(bill.payments) == 3


def test_payment_correction_keeps_original(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "1000",
                            "advance": "300", "method_id": str(mid())})
        original = bill.payments[0]
        billing.reverse_payment(bill, original.id, "Test typo", 1)
        db.session.commit()
        db.session.refresh(bill)
        assert bill.paid_paise == 0 and [p.kind for p in bill.payments] == ["advance", "reversal"]
        with pytest.raises(ValidationError, match="already been reversed"):
            billing.reverse_payment(bill, original.id, "again", 1)


@pytest.mark.parametrize("sql", ["UPDATE payments SET amount_paise = 1", "DELETE FROM payments",
                                 "DELETE FROM bills", "DELETE FROM orders", "UPDATE bills SET bill_no = '1'",
                                 "DELETE FROM order_status_history"])
def test_database_protects_financial_records(setup_done, sql):
    with setup_done.app_context():
        make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "100", "advance": "50",
                     "method_id": str(mid())})
        db.session.commit()
        with pytest.raises(DatabaseError):
            db.session.execute(text(sql))
        db.session.rollback()


def test_cancelled_bill_number_never_reused(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Pant')}": "1"})
        billing.cancel_bill(bill, "Test mistake", 1)
        db.session.commit()
        assert bill.status == "cancelled" and bill.order.status == "cancelled"
        assert make_bill(**{f"qty_{gid('Pant')}": "1"}).bill_no == "47329"
        with pytest.raises(ValidationError, match="already used"):
            make_bill(number_mode="paper", paper_no="47328", **{f"qty_{gid('Pant')}": "1"})


def test_order_flow_ready_prepares_one_message_and_delivered_keeps_balance(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Shirt')}": "2", f"amount_{gid('Shirt')}": "800",
                            "advance": "300", "method_id": str(mid())})
        order = bill.order
        orders.change_status(order, "in_progress", 1)
        orders.change_status(order, "ready", 1)
        db.session.commit()
        notes = notifications.for_bill(bill.id)
        assert len(notes) == 1 and notes[0].status == "prepared"
        msg = notes[0].message
        assert "Test Customer" in msg and "47328" in msg and "2 Shirt" in msg and "₹500.00" in msg
        # back to stitching and ready again: no duplicate message
        orders.change_status(order, "in_progress", 1)
        orders.change_status(order, "ready", 1)
        db.session.commit()
        assert db.session.execute(db.select(db.func.count(Notification.id))).scalar() == 1
        orders.change_status(order, "delivered", 1)
        db.session.commit()
        assert order.status == "delivered" and bill.balance_paise == 50000  # delivered is not paid
        with pytest.raises(NotAllowed):
            orders.change_status(order, "ready", 1)
        assert [h.to_status for h in order.history] == ["received", "in_progress", "ready", "in_progress", "ready",
                                                       "delivered"]


def test_whatsapp_and_call_links(setup_done):
    with setup_done.app_context():
        bill = make_bill(full_name="Test Sita & Co", **{f"qty_{gid('Pant')}": "1"})
        orders.change_status(bill.order, "ready", 1)
        note = notifications.for_bill(bill.id)[0]
        url = notifications.whatsapp_url(note)
        assert url.startswith("https://wa.me/919000000001?text=")
        assert "&" not in url.split("?text=")[1] and "Test Sita & Co" in unquote(url)
        assert notifications.tel_url(note) == "tel:+919000000001"
        sms = notifications.sms_url(note)
        assert sms.startswith("sms:+919000000001?&body=") and "Test Sita & Co" in unquote(sms)
        notifications.record_opened(note, "whatsapp", 1)
        assert note.status == "opened" and note.whatsapp_opened_at  # opened, not "delivered"
        notifications.confirm_informed(note, 1)
        assert note.status == "confirmed_sent" and note.confirmed_by_user_id == 1


def test_overdue_filter(setup_done):
    with setup_done.app_context():
        bill = make_bill(**{f"qty_{gid('Pant')}": "1"})
        bill.order.due_date = date.today() - timedelta(days=1)
        db.session.commit()
        assert [o.id for o in orders.list_orders("overdue")] == [bill.order.id]
        assert orders.list_orders("ready") == []


def test_search_bills(setup_done):
    with setup_done.app_context():
        a = make_bill(full_name="Test Ravi", **{f"qty_{gid('Pant')}": "1"})
        make_bill(full_name="Test Sita", phone="9000000002", **{f"qty_{gid('Pant')}": "1"})
        code = a.customer.customer_code
        for q in ("47328", "Ravi", "9000000001", code):
            assert [b.id for b in billing.search(q)] == [a.id], q


def test_quick_bill_web_flow(owner_client, staff_client, setup_done):
    with setup_done.app_context():
        pant, cash = gid("Pant"), mid()
    page = staff_client.get("/bills/new").get_data(as_text=True)
    assert "47328" in page and "Red number from paper book" in page
    resp = staff_client.post("/bills/new", data={"full_name": "Test Web", "phone": "9000000009", "number_mode": "auto",
                                                 f"qty_{pant}": "2", f"amount_{pant}": "900", "advance": "400",
                                                 "method_id": cash})
    assert resp.status_code == 302
    bill_url = resp.headers["Location"]
    page = staff_client.get(bill_url).get_data(as_text=True)
    assert "47328" in page and "2" in page and "₹500.00" in page
    with setup_done.app_context():
        order_id = db.session.execute(db.select(Order.id)).scalar_one()
    resp = staff_client.post(f"/orders/{order_id}/status", data={"status": "ready"})
    assert resp.headers["Location"].endswith("#inform")
    page = staff_client.get(bill_url).get_data(as_text=True)
    assert 'href="tel:+919000000009"' in page and "https://wa.me/919000000009?text=" in page
    assert 'href="sms:+919000000009?&amp;body=' in page
    ready = staff_client.get("/orders/ready").get_data(as_text=True)
    assert "Test Web" in ready and "Balance ₹500.00" in ready
    with setup_done.app_context():
        nid = db.session.execute(db.select(Notification.id)).scalar_one()
    assert staff_client.post(f"/orders/notifications/{nid}/opened/call").get_json() == {"status": "opened"}
    staff_client.post(f"/orders/notifications/{nid}/confirm")
    assert "Customer informed" in staff_client.get(bill_url).get_data(as_text=True)
    # search by number goes straight to the bill
    assert staff_client.get("/bills/?q=47328").headers["Location"] == bill_url
    # staff cannot cancel or correct; owner can
    with setup_done.app_context():
        bill_id = db.session.execute(db.select(Bill.id)).scalar_one()
    assert staff_client.post(f"/bills/{bill_id}/cancel", data={"reason": "x"}).status_code == 403
    assert owner_client.post(f"/bills/{bill_id}/cancel", data={"reason": "Test"}).status_code == 302
    dash = owner_client.get("/").get_data(as_text=True)
    figures = re.search(r'data-testid="order-figures">(.*?)</dl>', dash, re.S).group(1)
    assert "₹400.00" in figures  # today's collection is the real advance


def test_customer_choice_page(staff_client, setup_done):
    with setup_done.app_context():
        make_customer("Test Ravi", "9000000001")
        pant = gid("Pant")
    resp = staff_client.post("/bills/new", data={"full_name": "Test Other", "phone": "9000000001",
                                                 "number_mode": "auto", f"qty_{pant}": "1"})
    assert resp.status_code == 409 and b"Test Ravi" in resp.data and b"New customer with this name" in resp.data
