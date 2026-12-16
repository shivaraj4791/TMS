import pytest

from tms.extensions import db
from tms.models import AuditEvent, Customer
from tms.services import customers
from tms.services.errors import ValidationError
from tms.services.phones import normalize_phone

from ..factories import category_id, make_customer


@pytest.mark.parametrize("raw,e164", [
    ("9000000001", "+919000000001"), ("90000 00001", "+919000000001"), ("+91 90000-00001", "+919000000001"),
    ("09000000001", "+919000000001"), ("919000000001", "+919000000001"), ("+44 20 7946 0000", "+442079460000"),
])
def test_normalize_phone(raw, e164):
    assert normalize_phone(raw) == (raw, e164)


@pytest.mark.parametrize("raw", ["", "12345", "5000000001", "90000000012", "abc9000000001", "+12"])
def test_normalize_phone_rejects(raw):
    with pytest.raises(ValidationError):
        normalize_phone(raw)


def test_register_customer_assigns_sequential_ids(setup_done):
    with setup_done.app_context():
        a = make_customer("Test Customer A", "9000000001")
        b = make_customer("Test Customer B", "9000000002")
        assert (a.customer_code, b.customer_code) == ("C00001", "C00002")
        assert a.phone_e164 == "+919000000001" and isinstance(a.phone_raw, str)
        assert a.category.name == "New"
        assert db.session.execute(db.select(AuditEvent).filter_by(action="customer.create")).scalars().all()


def test_detect_duplicate_number(setup_done):
    with setup_done.app_context():
        first = make_customer("Test Customer A", "9000000001")
        with pytest.raises(customers.DuplicatePhone) as exc:
            make_customer("Test Customer B", "+91 90000 00001")
        assert [c.id for c in exc.value.matches] == [first.id]
        second = make_customer("Test Customer B", "9000000001", confirm=True)
        assert second.customer_code == "C00002"  # failed attempt did not consume a number


def test_search_by_name_phone_and_id(setup_done):
    with setup_done.app_context():
        a = make_customer("Test Ravi Kumar", "9000000011")
        make_customer("Test Sita Devi", "9000000022")
        assert [c.id for c in customers.search("ravi")] == [a.id]
        assert [c.id for c in customers.search("RAVI KU")] == [a.id]
        assert [c.id for c in customers.search("90000 00011")] == [a.id]
        assert [c.id for c in customers.search("00011")] == [a.id]
        assert [c.id for c in customers.search("+91 9000000011")] == [a.id]
        assert [c.id for c in customers.search("c00001")] == [a.id]
        assert customers.search("nobody") == []
        assert customers.search("%") == [] and customers.search("_") == []


def test_register_customer_through_web_and_duplicate_flow(owner_client, setup_done):
    with setup_done.app_context():
        cat = category_id()
    form = {"full_name": "Test Web Customer", "phone": "9000000031", "category_id": cat, "address": "Test street"}
    resp = owner_client.post("/customers/new", data=form)
    assert resp.status_code == 302
    profile_url = resp.headers["Location"]
    assert b"Test Web Customer" in owner_client.get(profile_url).data

    resp = owner_client.post("/customers/new", data={**form, "full_name": "Test Brother"})
    assert resp.status_code == 409 and b"already saved" in resp.data and b"Test Web Customer" in resp.data
    resp = owner_client.post("/customers/new", data={**form, "full_name": "Test Brother", "confirm_duplicate": "1"})
    assert resp.status_code == 302
    page = owner_client.get(resp.headers["Location"]).data
    assert b"Same mobile number as" in page


@pytest.mark.parametrize("field,value,msg", [
    ("full_name", "", b"Enter the customer"), ("phone", "123", b"10-digit"), ("category_id", "999", b"category"),
    ("birthday", "2999-01-01", b"future"),
])
def test_register_validation(owner_client, setup_done, field, value, msg):
    with setup_done.app_context():
        form = {"full_name": "Test X", "phone": "9000000041", "category_id": category_id()}
    form[field] = value
    resp = owner_client.post("/customers/new", data=form)
    assert resp.status_code == 400 and msg in resp.data


def test_edit_customer_and_search_page(staff_client, setup_done):
    with setup_done.app_context():
        c = make_customer("Test Edit Me", "9000000051")
        cid, cat = c.id, category_id("Regular")
    resp = staff_client.post(f"/customers/{cid}/edit", data={"full_name": "Test Edited", "phone": "9000000051",
                                                            "category_id": cat})
    assert resp.status_code == 302
    page = staff_client.get("/customers/?q=edited").get_data(as_text=True)
    assert "Test Edited" in page and "Regular" in page
    assert b"No customer matches" in staff_client.get("/customers/?q=zzz").data


def test_only_owner_switches_customer_off_and_records_stay(owner_client, staff_client, setup_done):
    with setup_done.app_context():
        cid = make_customer("Test Off", "9000000061").id
    assert staff_client.post(f"/customers/{cid}/active").status_code == 403
    assert owner_client.post(f"/customers/{cid}/active").status_code == 302
    with setup_done.app_context():
        assert db.session.get(Customer, cid).is_active is False
        assert customers.search("Test Off") == []
        assert len(customers.search("Test Off", include_inactive=True)) == 1


def test_customer_delete_blocked_by_database(setup_done):
    """History must not disappear: a customer with measurements cannot be deleted."""
    from sqlalchemy.exc import IntegrityError

    from tms.services import measurements

    from ..factories import garment
    with setup_done.app_context():
        c = make_customer("Test Keep", "9000000071")
        measurements.save_profile(c, garment("Pant"), {"seq_pant": "38-36"}, 1)
        db.session.commit()
        with pytest.raises(IntegrityError):
            db.session.execute(db.text("DELETE FROM customers WHERE id = :i"), {"i": c.id})
            db.session.commit()
        db.session.rollback()
