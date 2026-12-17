"""Customer QR page: no login, secret link, only safe fields, renewable, customer-only server copy."""

import functools
import io
import re
import zipfile

import pytest

from tms import create_app
from tms.extensions import db
from tms.models import Bill
from tms.services import billing, customer_page, orders, settings
from tms.services.database import immediate_transaction

from .test_quick_bill import gid, make_bill, mid

BASE = "https://test-shop.example.ts.net"


def bill_with_measurements():
    b = make_bill(**{f"qty_{gid('Pant')}": "1", f"amount_{gid('Pant')}": "600", "advance": "200",
                     "method_id": str(mid("Cash")), "phone": "9000000055"})
    with immediate_transaction():
        billing.measure_item(b, b.items[0], {"pant_1": "39¾", "notes": "Secret test note"}, 1, update_profile=True)
    return b


def test_every_bill_gets_unguessable_token(setup_done):
    with setup_done.app_context():
        a, b = make_bill(**{f"qty_{gid('Pant')}": "1"}), make_bill(**{f"qty_{gid('Pant')}": "1"})
        assert a.customer_token != b.customer_token
        assert customer_page.TOKEN_RE.fullmatch(a.customer_token)


def test_page_shows_status_and_money_but_never_private_details(setup_done):
    with setup_done.app_context():
        b = bill_with_measurements()
        token, no = b.customer_token, b.bill_no
    anon = setup_done.test_client()
    r = anon.get(f"/c/{token}")
    page = r.get_data(as_text=True)
    assert r.status_code == 200 and no in page and "Order received" in page and "₹400.00" in page
    assert "39¾" not in page and "Secret test note" not in page and "9000000055" not in page
    assert "00055" not in page and "/login" not in page
    assert r.headers["Cache-Control"] == "no-store" and "noindex" in r.headers["X-Robots-Tag"]
    assert r.headers["Referrer-Policy"] == "no-referrer"
    m = anon.get(f"/c/{token}/app.webmanifest")
    assert m.status_code == 200 and m.json["start_url"] == f"/c/{token}"


def test_ready_and_cancelled_states(setup_done):
    with setup_done.app_context():
        b = bill_with_measurements()
        with immediate_transaction():
            orders.change_status(b.order, "ready", 1)
        token = b.customer_token
        c = make_bill(**{f"qty_{gid('Shirt')}": "1"})
        with immediate_transaction():
            billing.cancel_bill(c, "Test", 1)
        ctoken = c.customer_token
    anon = setup_done.test_client()
    assert "Ready - please collect" in anon.get(f"/c/{token}").get_data(as_text=True)
    page = anon.get(f"/c/{ctoken}").get_data(as_text=True)
    assert "Cancelled" in page and "Balance" not in page


def test_bad_tokens_renewal_and_switch_off(setup_done, owner_client, staff_client):
    with setup_done.app_context():
        b = make_bill(**{f"qty_{gid('Pant')}": "1"})
        bill_id, old = b.id, b.customer_token
    anon = setup_done.test_client()
    for bad in ("x", "a" * 32, old[:-1] + ("A" if old[-1] != "A" else "B")):
        r = anon.get(f"/c/{bad}")
        assert r.status_code == 404 and "does not work" in r.get_data(as_text=True)
    assert staff_client.post(f"/bills/{bill_id}/customer-link/renew").status_code == 403
    assert owner_client.post(f"/bills/{bill_id}/customer-link/renew").status_code == 302
    with setup_done.app_context():
        new = db.session.get(Bill, bill_id).customer_token
    assert new != old and anon.get(f"/c/{old}").status_code == 404 and anon.get(f"/c/{new}").status_code == 200
    with setup_done.app_context():
        settings.update_many({"customer_page.enabled": False}, 1)
        db.session.commit()
    assert anon.get(f"/c/{new}").status_code == 404


def test_qr_only_when_public_address_set(setup_done, owner_client):
    with setup_done.app_context():
        b = make_bill(**{f"qty_{gid('Pant')}": "1"})
        bill_id, token = b.id, b.customer_token
        assert customer_page.url_for_bill(b) is None
    assert b"Customer QR is off" in owner_client.get(f"/bills/{bill_id}").data
    assert b'data-testid="bill-qr"' not in owner_client.get(f"/bills/{bill_id}/print").data
    r = owner_client.post("/settings/group/customers", data={"customer_page.base_url": "javascript:alert(1)",
                                                               "customers.code_prefix": "C", "customer_page.enabled": "1"})
    with setup_done.app_context():
        assert settings.get("customer_page.base_url") == ""
        settings.update_many({"customer_page.base_url": BASE + "/"}, 1)
        db.session.commit()
        assert customer_page.url_for_bill(db.session.get(Bill, bill_id)) == f"{BASE}/c/{token}"
    page = owner_client.get(f"/bills/{bill_id}").get_data(as_text=True)
    assert f"{BASE}/c/{token}" in page and "<svg" in page and "Send link on WhatsApp" in page
    assert b'data-testid="bill-qr"' in owner_client.get(f"/bills/{bill_id}/print").data
    assert r.status_code in (200, 400)


def test_public_only_copy_has_nothing_but_the_customer_page(setup_done, monkeypatch):
    with setup_done.app_context():
        token = make_bill(**{f"qty_{gid('Pant')}": "1"}).customer_token
    public = create_app(overrides={"TMS_PUBLIC_ONLY": True, "SQLALCHEMY_DATABASE_URI": setup_done.config["SQLALCHEMY_DATABASE_URI"]})
    endpoints = {r.endpoint for r in public.url_map.iter_rules()}
    assert endpoints == {"static", "public.bill", "public.manifest", "public.shop", "public.shop_manifest", "public.service_worker", "public.get_app", "public.apk"}
    c = public.test_client()
    assert c.get(f"/c/{token}").status_code == 200
    for url in ("/", "/login", "/settings/", "/bills/", "/customers/", "/settings/backup", "/setup"):
        assert c.get(url).status_code == 404, url
    assert c.post("/login", data={"username": "owner"}).status_code in (404, 405)
    assert "script-src 'self'" in c.get(f"/c/{token}").headers["Content-Security-Policy"]
    with public.app_context():
        db.engine.dispose()


def test_qr_svg_encodes_url():
    svg = customer_page.qr_svg(f"{BASE}/c/abc")
    assert svg.startswith("<svg") and re.search(r"<path", svg)


# ---------- shop QR card ----------


@pytest.fixture(autouse=True)
def _fresh_limits():
    customer_page.PHONE_LIMIT.reset()
    customer_page.CLIENT_LIMIT.reset()
    yield


def test_shop_lookup_mobile_and_bill_number(setup_done):
    with setup_done.app_context():
        a = make_bill(**{f"qty_{gid('Pant')}": "1", "phone": "9000000061"})
        b = make_bill(**{f"qty_{gid('Shirt')}": "1", "phone": "9000000061"})
        other = make_bill(**{f"qty_{gid('Shirt')}": "1", "phone": "9000000062", "full_name": "Test Other"})
        a_no, a_tok, b_no, b_tok, other_no = a.bill_no, a.customer_token, b.bill_no, b.customer_token, other.bill_no
    anon = setup_done.test_client()
    assert anon.get("/s").status_code == 200
    r = anon.post("/s", data={"phone": "+91 90000 00061", "bill_no": a_no})
    assert r.status_code == 303 and r.headers["Location"].endswith(f"/c/{a_tok}")
    page = anon.get(f"/c/{a_tok}").get_data(as_text=True)
    assert "Your other orders" in page and b_no in page and b_tok in page and other_no not in page
    # Someone else's bill number with my mobile: same message as any mismatch, no hint.
    r = anon.post("/s", data={"phone": "9000000061", "bill_no": other_no})
    assert r.status_code == 400 and "No order found" in r.get_data(as_text=True)
    assert anon.post("/s", data={"phone": "123", "bill_no": a_no}).status_code == 400


def test_shop_lookup_stops_guessing(setup_done):
    with setup_done.app_context():
        no = make_bill(**{f"qty_{gid('Pant')}": "1", "phone": "9000000063"}).bill_no
    anon = setup_done.test_client()
    for guess in range(5):
        assert anon.post("/s", data={"phone": "9000000063", "bill_no": str(90000 + guess)}).status_code == 400
    r = anon.post("/s", data={"phone": "9000000063", "bill_no": no})  # even the right one waits now
    assert r.status_code == 429 and "Too many" in r.get_data(as_text=True)


def test_shop_card_page(setup_done, owner_client, staff_client):
    assert b"needs the public address" in owner_client.get("/settings/shop-qr-card").data
    assert staff_client.get("/settings/shop-qr-card").status_code == 403
    with setup_done.app_context():
        settings.update_many({"customer_page.base_url": BASE}, 1)
        db.session.commit()
    page = owner_client.get("/settings/shop-qr-card").get_data(as_text=True)
    assert 'data-testid="shop-qr-card"' in page and f"{BASE}/get" in page and "<svg" in page
    with setup_done.app_context():
        settings.update_many({"customer_page.enabled": False}, 1)
        db.session.commit()
    assert setup_done.test_client().get("/s").status_code == 404


def test_install_support_files(setup_done):
    anon = setup_done.test_client()
    sw = anon.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["Service-Worker-Allowed"] == "/" and "javascript" in sw.mimetype
    assert b"caches.open" not in sw.data and b"cache.put" not in sw.data  # never stores order details on the phone
    m = anon.get("/s/app.webmanifest").json
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes and m["display"] == "standalone" and m["start_url"] == "/s"
    assert b'id="install-app"' in anon.get("/s").data


# ---------- Android app file ----------




ANDROID = {"User-Agent": "Mozilla/5.0 (Linux; Android 14; Test) Mobile"}
IPHONE = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile"}


@functools.cache
def fake_apk() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("AndroidManifest.xml", b"\x03\x00test")
        z.writestr("classes.dex", b"dex\n035\x00test")
        z.writestr("META-INF/CERT.RSA", b"test")
    return buf.getvalue()


def upload(client, data, name="markandeya.apk"):
    return client.post("/settings/customer-app", data={"apk": (io.BytesIO(data), name)},
                       content_type="multipart/form-data", follow_redirects=True)


def test_apk_upload_checks_and_download(setup_done, owner_client, staff_client):
    anon = setup_done.test_client()
    with setup_done.app_context():
        settings.update_many({"customer_page.base_url": BASE}, 1)
        db.session.commit()
    # Before an app file exists: every phone goes to the order page.
    assert anon.get("/get", headers=ANDROID).headers["Location"].endswith("/s")
    assert anon.get("/app.apk").status_code == 404
    assert staff_client.get("/settings/customer-app").status_code == 403
    for data, name in ((b"hello", "x.apk"), (fake_apk(), "x.zip"), (b"PK\x03\x04broken", "x.apk"),
                       (b"\x89PNG\r\n\x1a\n" + b"0" * 50, "x.apk")):
        assert b"app file" in upload(owner_client, data, name).data.lower()
        assert anon.get("/app.apk").status_code == 404
    r = upload(owner_client, fake_apk())
    assert b"App file saved" in r.data and b'data-testid="app-info"' in r.data
    page = anon.get("/get", headers=ANDROID)
    assert page.status_code == 200 and b"/app.apk" in page.data and b"Install anyway" in page.data
    assert anon.get("/get", headers=IPHONE).headers["Location"].endswith("/s")
    apk = anon.get("/app.apk")
    assert apk.status_code == 200 and apk.mimetype == "application/vnd.android.package-archive"
    assert apk.data == fake_apk() and "markandeya-tailors.apk" in apk.headers["Content-Disposition"]
    assert b"Scan to get our app" in owner_client.get("/settings/shop-qr-card").data
    owner_client.post("/settings/customer-app", data={"action": "remove"})
    assert anon.get("/app.apk").status_code == 404
