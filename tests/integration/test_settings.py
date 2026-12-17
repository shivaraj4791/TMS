import pytest

from tms.extensions import db
from tms.models import AuditEvent, GarmentType, Occasion, User
from tms.services import numbering, settings
from tms.services.database import immediate_transaction


def test_staff_cannot_open_settings(staff_client):
    for url in ("/settings/", "/settings/group/shop", "/settings/bill-number", "/settings/lists/garments",
                "/settings/users"):
        assert staff_client.get(url).status_code == 403
    assert staff_client.post("/settings/group/shop", data={"shop.name": "X"}).status_code == 403


def test_owner_edits_shop_details_with_audit(owner_client, setup_done):
    form = {"shop.name": "MARKANDEYA TAILORS", "shop.proprietor": "Markandeya", "shop.brand": "Slimfit",
            "shop.phone_1": "7000000001", "shop.phone_2": "7013918953", "shop.address": "Test address",
            "shop.opens": "09:30", "shop.closes": "20:30", "shop.weekly_holiday": "sunday",
            "shop.delivery_time_default": "20:00"}
    resp = owner_client.post("/settings/group/shop", data=form)
    assert resp.status_code == 302
    with setup_done.app_context():
        assert settings.get("shop.phone_1") == "7000000001"
        assert settings.get("shop.opens") == "09:30"
        event = db.session.execute(db.select(AuditEvent).filter_by(action="settings.update")
                                   .order_by(AuditEvent.id.desc())).scalars().first()
        assert "shop.phone_1" in event.details_json


@pytest.mark.parametrize("key,value,msg", [
    ("shop.opens", "25:00", b"must be a time"),
    ("shop.closes", "08:00", b"Closing time must be after opening time"),
    ("shop.weekly_holiday", "funday", b"Choose a valid option"),
    ("shop.name", "", b"Shop name is required"),
])
def test_invalid_shop_settings_rejected(owner_client, setup_done, key, value, msg):
    base = settings_form(setup_done, "shop")
    base[key] = value
    resp = owner_client.post("/settings/group/shop", data=base)
    assert resp.status_code == 400 and msg in resp.data
    with setup_done.app_context():
        assert settings.get("shop.name") == "MARKANDEYA TAILORS"


def settings_form(app, group):
    with app.app_context():
        return {d.key: str(settings.get(d.key)) for d in settings.defs_for_group(group)}


def test_measurement_settings_keep_circled_rules_configurable(owner_client, setup_done):
    form = settings_form(setup_done, "measurements")
    assert form["measurements.circled_inside_entry"] == "keep_marked"
    form["measurements.circled_beside_garment"] = "keep_as_note"
    assert owner_client.post("/settings/group/measurements", data=form).status_code == 302
    with setup_done.app_context():
        assert settings.get("measurements.circled_beside_garment") == "keep_as_note"


def test_bool_setting_toggles(owner_client, setup_done):
    form = settings_form(setup_done, "system")
    form["system.lan_mode"] = "1"
    owner_client.post("/settings/group/system", data=form)
    with setup_done.app_context():
        assert settings.get("system.lan_mode") is True
    form["system.lan_mode"] = "0"
    owner_client.post("/settings/group/system", data=form)
    with setup_done.app_context():
        assert settings.get("system.lan_mode") is False


def test_bill_number_change_forward_and_block_used(owner_client, setup_done):
    assert owner_client.post("/settings/bill-number", data={"next_value": "50000"}).status_code == 302
    with setup_done.app_context():
        assert numbering.peek_next(numbering.BILL) == 50000
        with immediate_transaction():
            assert numbering.allocate(numbering.BILL) == 50000
    resp = owner_client.post("/settings/bill-number", data={"next_value": "49999"})
    assert resp.status_code == 400 and b"50001 or higher" in resp.data
    resp = owner_client.post("/settings/bill-number", data={"next_value": "abc"})
    assert resp.status_code == 400


def test_garment_rate_set_in_paise_and_dashboard_checklist(owner_client, setup_done):
    page = owner_client.get("/").data
    assert b"No rate yet for: Pant, Shirt" in page
    with setup_done.app_context():
        pant = db.session.execute(db.select(GarmentType).filter_by(name="Pant")).scalar_one()
        pant_id = pant.id
    resp = owner_client.post("/settings/lists/garments", data={
        "item_id": pant_id, "name": "Pant", "name_te": "", "rate": "450.50",
        "slip_sections": ["pant"], "is_active": "1"})
    assert resp.status_code == 302
    with setup_done.app_context():
        assert db.session.get(GarmentType, pant_id).default_rate_paise == 45050
    assert b"No rate yet for: Shirt" in owner_client.get("/").data


def test_garment_needs_a_slip_and_valid_rate(owner_client, setup_done):
    resp = owner_client.post("/settings/lists/garments", data={"name": "Kurta", "rate": "100"})
    assert resp.status_code == 400 and b"at least one measurement slip" in resp.data
    resp = owner_client.post("/settings/lists/garments", data={"name": "Kurta", "rate": "1.234",
                                                               "slip_sections": ["shirt"]})
    assert resp.status_code == 400 and b"at most 2 decimal" in resp.data
    resp = owner_client.post("/settings/lists/garments", data={"name": "Kurta", "rate": "",
                                                               "slip_sections": ["shirt"]})
    assert resp.status_code == 302
    with setup_done.app_context():
        kurta = db.session.execute(db.select(GarmentType).filter_by(name="Kurta")).scalar_one()
        assert kurta.default_rate_paise is None and kurta.slip_section_list == ["shirt"]


def test_custom_occasion_added_and_duplicates_blocked(owner_client, setup_done):
    assert owner_client.post("/settings/lists/occasions", data={"name": "Bathukamma"}).status_code == 302
    resp = owner_client.post("/settings/lists/occasions", data={"name": "bathukamma"})
    assert resp.status_code == 400 and b"already exists" in resp.data
    with setup_done.app_context():
        assert db.session.execute(db.select(Occasion).filter_by(name="Bathukamma")).scalar_one()


def test_occasion_switched_off_not_deleted(owner_client, setup_done):
    with setup_done.app_context():
        eid = db.session.execute(db.select(Occasion).filter_by(name="Eid")).scalar_one().id
    owner_client.post("/settings/lists/occasions", data={"item_id": eid, "name": "Eid"})  # is_active unticked
    with setup_done.app_context():
        assert db.session.get(Occasion, eid).is_active is False


def test_owner_manages_logins(owner_client, setup_done):
    resp = owner_client.post("/settings/users", data={"action": "create", "username": "helper",
                             "display_name": "Test Helper", "role": "staff",
                             "password": "helper-pass-1", "confirm": "helper-pass-1"})
    assert resp.status_code == 302
    resp = owner_client.post("/settings/users", data={"action": "create", "username": "helper",
                             "display_name": "Dup", "role": "staff",
                             "password": "helper-pass-1", "confirm": "helper-pass-1"})
    assert resp.status_code == 400 and b"already taken" in resp.data
    with setup_done.app_context():
        owner_id = db.session.execute(db.select(User.id).filter_by(username="owner")).scalar_one()
    resp = owner_client.post("/settings/users", data={"action": "toggle", "user_id": owner_id})
    assert resp.status_code == 400 and b"your own account" in resp.data


def test_change_own_password(staff_client):
    resp = staff_client.post("/account/password", data={"current": "wrong", "new": "x" * 9, "confirm": "x" * 9})
    assert resp.status_code == 400
    resp = staff_client.post("/account/password", data={"current": "staff-pass-123",
                             "new": "brand-new-9", "confirm": "brand-new-9"})
    assert resp.status_code == 302


def test_dashboard_shows_real_next_bill_and_no_fake_figures(owner_client):
    page = owner_client.get("/").get_data(as_text=True)
    assert "47328" in page
    assert "Total customers" in page and "Balance to collect" in page and "₹0.00" in page


def test_dashboard_customer_counts_are_real(owner_client, setup_done):
    from ..factories import make_customer
    with setup_done.app_context():
        make_customer("Test One", "9000000081")
        make_customer("Test Two", "9000000082")
    page = owner_client.get("/").get_data(as_text=True)
    import re
    figures = re.search(r'data-testid="customer-figures">(.*?)</dl>', page, re.S).group(1)
    assert re.search(r"Total customers</dt><dd>2<", figures) and re.search(r"New</dt><dd>2<", figures)


def test_switch_settings_save_on_and_off(owner_client, setup_done):
    """The form sends a hidden "0" before the ticked box's "1"; the tick must win."""
    from tms.services import settings
    form = {"customers.code_prefix": "C", "customer_page.base_url": ""}
    owner_client.post("/settings/group/customers", data={**form, "customer_page.enabled": ["0", "1"]})
    with setup_done.app_context():
        assert settings.get("customer_page.enabled") is True
    owner_client.post("/settings/group/customers", data={**form, "customer_page.enabled": "0"})
    with setup_done.app_context():
        assert settings.get("customer_page.enabled") is False
