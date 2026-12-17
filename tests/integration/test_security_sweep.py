"""Sweep every route: login required, CSRF on every POST, owner-only pages refuse staff, headers."""

import re

import pytest

from tms.config import TestConfig

from ..conftest import login, make_app, setup_form

OPEN = {"auth.login", "setup.wizard", "static", "public.bill", "public.manifest", "public.shop", "public.shop_manifest", "public.service_worker", "public.get_app", "public.apk"}  # customer page: secret link


def routes(app):
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        url = re.sub(r"<(?:[^:>]+:)?[^>]+>", "1", rule.rule)
        yield rule, url


def test_every_page_needs_login(setup_done):
    c = setup_done.test_client()
    for rule, url in routes(setup_done):
        if rule.endpoint in OPEN:
            continue
        for method in {"GET", "POST"} & rule.methods:
            r = c.open(url, method=method)
            assert r.status_code == 302 and "/login" in r.headers["Location"], (method, url, r.status_code)


def test_owner_only_pages_refuse_staff(setup_done, staff_client):
    owner_only = {ep for ep, fn in setup_done.view_functions.items() if getattr(fn, "owner_only", False)}
    for must in ("bills.cancel", "bills.reverse_payment", "settings.backup_restore", "settings.users"):
        assert must in owner_only, must
    for rule, url in routes(setup_done):
        if rule.endpoint in owner_only:
            method = "POST" if "POST" in rule.methods else "GET"
            assert staff_client.open(url, method=method).status_code == 403, url


class CsrfConfig(TestConfig):
    WTF_CSRF_ENABLED = True


@pytest.fixture
def csrf_app(tmp_path, monkeypatch):
    from tms.extensions import db
    from tms.services import setup

    app = make_app(tmp_path, monkeypatch, CsrfConfig)
    with app.app_context():
        setup.run_setup(setup_form())
        db.session.commit()
    yield app
    with app.app_context():
        db.engine.dispose()


def refused_for_csrf(c, response) -> bool:
    """A missing token is refused with a friendly 'form expired' message and nothing is done."""
    with c.session_transaction() as s:
        flashes = s.pop("_flashes", [])
    return response.status_code == 302 and any("form expired" in m for _, m in flashes)


def test_every_post_needs_csrf_token(csrf_app):
    c = csrf_app.test_client()
    assert refused_for_csrf(c, login(c))  # even the login form
    with c.session_transaction() as s:
        assert "_user_id" not in s
    with c.session_transaction() as s:
        s["_user_id"] = "1"
        s["_fresh"] = True
    for rule, url in routes(csrf_app):
        if "POST" in rule.methods:
            assert refused_for_csrf(c, c.post(url, data={"x": "1"})), url


def test_security_headers_and_cookie_flags(owner_client, setup_done):
    r = owner_client.get("/")
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
    assert setup_done.config["SESSION_COOKIE_HTTPONLY"] and setup_done.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_server_binds_to_this_computer_by_default():
    src = open("run.py", encoding="utf-8").read()
    assert 'host = "127.0.0.1"' in src and '"0.0.0.0"' in src.split("if lan:")[1]
