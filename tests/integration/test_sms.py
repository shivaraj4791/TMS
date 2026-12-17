"""Automatic SMS through the shop phone, tested against a pretend phone on localhost."""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tms.extensions import db
from tms.models import AuditEvent, Notification, Order, ShopSetting
from tms.services import settings

from .test_quick_bill import gid, make_bill


class FakePhone:
    def __init__(self, status=202):
        self.requests, self.status = [], status
        phone = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                phone.requests.append({"path": self.path, "auth": self.headers["Authorization"],
                                       "json": json.loads(body)})
                self.send_response(phone.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"id": "msg-1", "state": "Pending"}).encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def phone():
    p = FakePhone()
    yield p
    p.close()


def switch_on(app, url, password="test-secret"):
    with app.app_context():
        settings.update_many({"sms.enabled": "1", "sms.gateway_url": url, "sms.username": "sms",
                              "sms.password": password}, 1)
        db.session.commit()


def ready_bill(app, client):
    with app.app_context():
        bill = make_bill(full_name="Test Sms", **{f"qty_{gid('Shirt')}": "2", f"amount_{gid('Shirt')}": "800"})
        db.session.commit()
        order_id = db.session.execute(db.select(Order.id).filter_by(bill_id=bill.id)).scalar_one()
    return client.post(f"/orders/{order_id}/status", data={"status": "ready"}), order_id


def test_ready_sends_sms_once_from_shop_phone(owner_client, setup_done, phone):
    switch_on(setup_done, phone.url)
    resp, order_id = ready_bill(setup_done, owner_client)
    assert len(phone.requests) == 1
    req = phone.requests[0]
    assert req["path"] == "/message"
    assert req["json"]["phoneNumbers"] == ["+919000000001"]
    assert "Test Sms" in req["json"]["textMessage"]["text"] and "47328" in req["json"]["textMessage"]["text"]
    assert base64.b64decode(req["auth"].split()[1]).decode() == "sms:test-secret"
    with setup_done.app_context():
        note = db.session.execute(db.select(Notification)).scalar_one()
        assert note.sms_status == "sent_to_phone" and note.sms_gateway_id == "msg-1"
        assert note.status == "opened"  # handed to the phone, never reported as delivered
        # back to stitching and ready again: no second SMS
        o = db.session.get(Order, order_id)
        from tms.services import orders
        orders.change_status(o, "in_progress", 1)
        db.session.commit()
    owner_client.post(f"/orders/{order_id}/status", data={"status": "ready"})
    assert len(phone.requests) == 1
    page = owner_client.get(f"/bills/{order_id}").get_data(as_text=True)
    assert "SMS handed to the shop phone" in page


def test_sms_off_by_default_sends_nothing(owner_client, setup_done, phone):
    ready_bill(setup_done, owner_client)
    assert phone.requests == []


def test_phone_unreachable_is_reported_and_can_resend(owner_client, setup_done, phone):
    switch_on(setup_done, "http://127.0.0.1:9")  # nothing listens here
    resp, _ = ready_bill(setup_done, owner_client)
    page = owner_client.get(resp.headers["Location"].split("#")[0]).get_data(as_text=True)
    assert "Could not reach the shop phone" in page and "Send SMS again" in page
    with setup_done.app_context():
        note = db.session.execute(db.select(Notification)).scalar_one()
        assert note.sms_status == "failed"
        nid = note.id
    switch_on(setup_done, phone.url)
    owner_client.post(f"/orders/notifications/{nid}/sms")
    assert len(phone.requests) == 1
    with setup_done.app_context():
        assert db.session.get(Notification, nid).sms_status == "sent_to_phone"


def test_wrong_password_message(owner_client, setup_done):
    p = FakePhone(status=401)
    try:
        switch_on(setup_done, p.url)
        ready_bill(setup_done, owner_client)
        with setup_done.app_context():
            assert "username or password" in db.session.execute(db.select(Notification)).scalar_one().sms_error
    finally:
        p.close()


def test_password_kept_when_left_empty_and_never_logged(owner_client, setup_done, phone):
    switch_on(setup_done, phone.url, password="first-secret")
    form = {"sms.enabled": "1", "sms.gateway_url": phone.url, "sms.username": "sms", "sms.password": ""}
    assert owner_client.post("/settings/group/sms", data=form).status_code == 302
    with setup_done.app_context():
        assert settings.get("sms.password") == "first-secret"
        logged = " ".join(e.details_json or "" for e in db.session.execute(db.select(AuditEvent)).scalars())
        assert "first-secret" not in logged
    page = owner_client.get("/settings/group/sms").get_data(as_text=True)
    assert "first-secret" not in page and 'placeholder="Saved"' in page


def test_bad_phone_address_rejected(owner_client, setup_done):
    form = {"sms.enabled": "1", "sms.gateway_url": "javascript:alert(1)", "sms.username": "", "sms.password": ""}
    resp = owner_client.post("/settings/group/sms", data=form)
    assert resp.status_code == 400 and b"must look like" in resp.data
    with setup_done.app_context():
        assert db.session.execute(db.select(ShopSetting).filter_by(key="sms.gateway_url")).scalar() is None


def test_test_sms_button(owner_client, staff_client, setup_done, phone):
    switch_on(setup_done, phone.url)
    assert staff_client.post("/settings/sms-test", data={"phone": "9000000005"}).status_code == 403
    owner_client.post("/settings/sms-test", data={"phone": "9000000005"})
    assert phone.requests[0]["json"]["phoneNumbers"] == ["+919000000005"]
