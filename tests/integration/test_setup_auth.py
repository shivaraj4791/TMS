from datetime import timedelta

import pytest

from tms import create_app
from tms.config import Config
from tms.extensions import db
from tms.models import AuditEvent, CustomerCategory, GarmentType, Occasion, PaymentMethod, User
from tms.navigation import NAV
from tms.services import numbering, settings

from ..conftest import OWNER, STAFF, login, make_app, setup_form


def test_fresh_install_redirects_to_setup(client):
    for path in ("/", "/login", "/settings/", "/customers"):
        resp = client.get(path)
        assert resp.status_code == 302 and resp.headers["Location"].endswith("/setup")


def test_setup_wizard_creates_owner_settings_numbering_and_lists(client, app):
    resp = client.post("/setup", data=setup_form(**{"shop.phone_2": "7000000002"}))
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/")
    with app.app_context():
        owner = db.session.execute(db.select(User)).scalar_one()
        assert owner.username == "owner" and owner.role == "owner"
        assert owner.password_hash != OWNER["password"] and owner.password_hash.startswith("scrypt")
        assert settings.get("shop.phone_2") == "7000000002"
        assert numbering.peek_next(numbering.BILL) == 47328
        assert [o.name for o in db.session.execute(db.select(Occasion).order_by(Occasion.sort_order)).scalars()] == [
            "Regular / No special occasion", "Sankranti", "Ugadi", "Eid", "Dussehra", "Diwali", "Christmas",
            "Marriage", "Other"]
        assert {c.name for c in db.session.execute(db.select(CustomerCategory)).scalars()} == {"New", "Regular"}
        assert {p.name for p in db.session.execute(db.select(PaymentMethod)).scalars()} == {"Cash", "UPI"}
        garments = db.session.execute(db.select(GarmentType).order_by(GarmentType.sort_order)).scalars().all()
        assert [g.name for g in garments] == ["Pant", "Shirt", "Jeans", "Safari", "Suit", "Lalachi",
                                              "West Coat", "Sherwani"]
        assert all(g.default_rate_paise is None for g in garments)  # rates are never invented
        assert db.session.execute(db.select(AuditEvent).filter_by(action="setup.complete")).scalar_one()
    # logged in straight away; setup page now closed
    assert client.get("/").status_code == 200
    assert client.get("/setup").status_code == 302


@pytest.mark.parametrize("field,value,message", [
    ("bill_number_start", "", b"first bill number"),
    ("bill_number_start", "47a", b"first bill number"),
    ("bill_number_start", "0", b"1 or more"),
    ("confirm", "different", b"do not match"),
    ("password", "short", b"at least 8"),
    ("username", "Bad Name!", b"Username must be"),
    ("shop.name", "", b"Shop name is required"),
])
def test_setup_validation_saves_nothing(client, app, field, value, message):
    form = setup_form(**{field: value})
    if field == "password":
        form["confirm"] = value
    resp = client.post("/setup", data=form)
    assert resp.status_code == 400 and message in resp.data
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(User.id))).scalar() == 0
        assert numbering.peek_next(numbering.BILL) is None


def test_login_logout(setup_done):
    c = setup_done.test_client()
    assert c.get("/").status_code == 302
    assert login(c).status_code == 302
    assert b"Dashboard" in c.get("/").data
    assert c.post("/logout").status_code == 302
    assert c.get("/").status_code == 302


def test_wrong_password_and_unknown_user_same_message(setup_done):
    c = setup_done.test_client()
    r1 = c.post("/login", data={"username": "owner", "password": "wrong-password"})
    r2 = c.post("/login", data={"username": "nobody", "password": "wrong-password"})
    assert r1.status_code == r2.status_code == 401
    assert b"Wrong username or password." in r1.data and b"Wrong username or password." in r2.data


def test_lockout_after_repeated_failures(setup_done):
    c = setup_done.test_client()
    for _ in range(5):
        c.post("/login", data={"username": "owner", "password": "wrong-password"})
    resp = login(c)  # correct password, but locked
    assert resp.status_code == 401 and b"Too many failed attempts" in resp.data
    with setup_done.app_context():
        user = db.session.execute(db.select(User).filter_by(username="owner")).scalar_one()
        user.locked_until = user.locked_until - timedelta(minutes=16)
        db.session.commit()
    assert login(c).status_code == 302


def test_deactivated_user_cannot_log_in(owner_client, setup_done):
    with setup_done.app_context():
        staff_id = db.session.execute(db.select(User.id).filter_by(username="staff1")).scalar_one()
    owner_client.post("/settings/users", data={"action": "toggle", "user_id": staff_id})
    resp = login(setup_done.test_client(), STAFF)
    assert resp.status_code == 401 and b"switched off" in resp.data


def test_open_redirect_blocked(setup_done):
    c = setup_done.test_client()
    resp = c.post("/login?next=//evil.example.com/x",
                  data={"username": OWNER["username"], "password": OWNER["password"]})
    assert resp.headers["Location"] == "/"


def test_idle_timeout_logs_out(owner_client):
    with owner_client.session_transaction() as s:
        s["last_seen"] = s["last_seen"] - 481 * 60
    resp = owner_client.get("/")
    assert resp.status_code == 302 and "/login" in resp.headers["Location"]


def test_all_menu_sections_require_login_and_open_for_staff(setup_done, staff_client):
    anon = setup_done.test_client()
    with setup_done.test_request_context():
        from flask import url_for
        urls = [url_for(endpoint) for endpoint, *_ in NAV]
    assert len(urls) == 14
    for url in urls:
        assert anon.get(url).status_code == 302
        expected = 403 if url.startswith(("/settings", "/reports")) else 200  # owner-only money totals
        assert staff_client.get(url).status_code == expected, url


def test_no_separate_festival_or_scan_menu():
    labels = [str(label).lower() for _, label, *_ in NAV]
    assert not any("festival" in label or "marriage" in label or "scan" in label for label in labels)


def test_security_headers(owner_client):
    resp = owner_client.get("/")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["Cache-Control"] == "no-store"


def test_csrf_enforced_when_enabled(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch, config=Config)
    c = app.test_client()
    resp = c.post("/setup", data=setup_form())  # no CSRF token
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(User.id))).scalar() == 0
        db.engine.dispose()


def test_session_cookie_flags(setup_done):
    c = setup_done.test_client()
    resp = login(c)
    cookie = resp.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_cli_reset_password(setup_done):
    runner = setup_done.test_cli_runner()
    result = runner.invoke(args=["tms", "reset-password", "owner"], input="new-pass-456\nnew-pass-456\n")
    assert result.exit_code == 0, result.output
    c = setup_done.test_client()
    assert c.post("/login", data={"username": "owner", "password": "new-pass-456"}).status_code == 302


def test_create_app_uses_instance_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TMS_INSTANCE_PATH", str(tmp_path / "inst"))
    app = create_app()
    assert app.config["SQLALCHEMY_DATABASE_URI"].endswith(str(tmp_path / "inst" / "tms.db"))
    assert (tmp_path / "inst" / "secret_key").exists()
