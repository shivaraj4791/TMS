"""Shared fixtures. Fake data only — never real customer details."""

import pytest
from flask_migrate import upgrade

from tms import create_app
from tms.config import MIGRATIONS_DIR, TestConfig
from tms.extensions import db

OWNER = {"username": "owner", "password": "owner-pass-123", "display_name": "Test Owner"}
STAFF = {"username": "staff1", "password": "staff-pass-123", "display_name": "Test Staff"}


def make_app(tmp_path, monkeypatch, config=TestConfig):
    monkeypatch.setenv("TMS_INSTANCE_PATH", str(tmp_path / "instance"))
    app = create_app(config)
    with app.app_context():
        upgrade(directory=str(MIGRATIONS_DIR))
    return app


@pytest.fixture
def app(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def setup_form(**overrides):
    form = {
        "display_name": OWNER["display_name"], "username": OWNER["username"],
        "password": OWNER["password"], "confirm": OWNER["password"],
        "shop.name": "MARKANDEYA TAILORS", "shop.proprietor": "Markandeya", "shop.brand": "Slimfit",
        "shop.phone_1": "7093044897", "shop.phone_2": "7013918953",
        "shop.address": "#3-16-189/24/A5/1, Akshara Colony, Peddammagadda, Hanamkonda.",
        "bill_number_start": "47328",
    }
    form.update(overrides)
    return form


@pytest.fixture
def setup_done(app):
    """Shop set up through the service, owner + one staff login."""
    from tms.services import setup, users
    with app.app_context():
        setup.run_setup(setup_form())
        users.create_user(STAFF["username"], STAFF["display_name"], STAFF["password"], "staff")
        db.session.commit()
    return app


def login(client, who=OWNER):
    return client.post("/login", data={"username": who["username"], "password": who["password"]})


@pytest.fixture
def owner_client(setup_done):
    c = setup_done.test_client()
    assert login(c).status_code == 302
    return c


@pytest.fixture
def staff_client(setup_done):
    c = setup_done.test_client()
    assert login(c, STAFF).status_code == 302
    return c
