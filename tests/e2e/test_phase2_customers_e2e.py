"""Phase 2 browser flow: register → duplicate warning → measurements via quick entry → profile → rename."""

import re

from playwright.sync_api import Page, expect

OWNER_PASS = "owner-pass-123"
SHOTS = "test-results"


def login(page: Page, live_server):
    page.goto(f"{live_server}/login")
    if page.url.endswith("/setup"):
        page.fill("#display_name", "Test Owner")
        page.fill("#username", "owner")
        page.fill("#password", OWNER_PASS)
        page.fill("#confirm", OWNER_PASS)
        page.fill("#bill_number_start", "47328")
        page.click("text=Finish setup")
        return
    page.fill("#username", "owner")
    page.fill("#password", OWNER_PASS)
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()


def test_register_customer_and_duplicate_warning(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.locator(".sidebar").get_by_role("link", name="Customers").click()
    page.get_by_role("link", name="Register customer").click()
    page.fill("#full_name", "Test Ravi")
    page.fill("#phone", "90000 00001")
    page.get_by_role("button", name="Save customer").click()
    expect(page.get_by_role("heading", name="Test Ravi")).to_be_visible()
    expect(page.locator(".alert-success")).to_contain_text("C0000")

    page.goto(f"{live_server}/customers/new")
    page.fill("#full_name", "Test Brother")
    page.fill("#phone", "9000000001")
    page.get_by_role("button", name="Save customer").click()
    expect(page.get_by_test_id("duplicate-warning")).to_contain_text("Test Ravi")
    page.check("#confirm_duplicate")
    page.get_by_role("button", name="Save customer").click()
    expect(page.get_by_role("heading", name="Test Brother")).to_be_visible()


def test_search_and_add_measurements(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.goto(f"{live_server}/customers/")
    page.fill("#q", "ravi")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="Test Ravi").click()
    page.get_by_role("link", name="Pant", exact=True).click()
    page.fill("#seq_pant", "38 - 36¼ - 41½ - (27)")
    page.fill("#design_notes", "Test two pleats")
    page.get_by_role("button", name="Save measurements").click()
    block = page.get_by_test_id("latest-Pant")
    expect(block).to_contain_text("36¼")
    expect(block.locator(".circled")).to_have_text("27")
    page.get_by_role("link", name="Shirt", exact=True).click()
    page.fill("#seq_shirt", "43, 18½, 24½, 17, 15½c")
    page.get_by_role("button", name="Save measurements").click()
    expect(page.get_by_test_id("latest-Shirt")).to_contain_text("18½")
    page.screenshot(path=f"{SHOTS}/customer-profile.png", full_page=True)

    page.get_by_test_id("latest-Pant").get_by_role("link", name="Update").click()
    expect(page.locator("#pant_2")).to_have_value("36¼")
    page.fill("#pant_2", "37")
    page.get_by_role("button", name="Save measurements").click()
    page.get_by_test_id("latest-Pant").get_by_role("link", name=re.compile("History")).click()
    expect(page.get_by_test_id("version-1")).to_contain_text("36¼")
    expect(page.get_by_test_id("version-2")).to_contain_text("37")


def test_rename_slip_position(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.goto(f"{live_server}/settings/measurement-slips")
    row = page.get_by_test_id("field-pant_1")
    row.locator("input[name=label]").fill("Test Length")
    row.get_by_role("button", name="Save").click()
    expect(page.locator(".alert-success")).to_have_text("Saved.")
    page.goto(f"{live_server}/customers/?q=ravi")
    page.get_by_role("link", name="Test Ravi").click()
    page.get_by_role("link", name="Pant", exact=True).click()
    expect(page.get_by_label("Test Length")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/measurement-form.png", full_page=True)


def test_mobile_customer_search(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    login(page, live_server)
    page.locator(".mobile-bar").get_by_role("link", name="Customers").click()
    page.fill("#q", "9000000001")
    page.get_by_role("button", name="Search").click()
    expect(page.get_by_role("link", name="Test Ravi")).to_be_visible()
    expect(page.get_by_role("link", name="Test Brother")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/mobile-search.png", full_page=True)
