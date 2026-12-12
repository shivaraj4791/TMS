"""Phase 1 browser flow: setup → login → 14 sections → settings → mobile menu.

Tests run in order against one live server (setup can only happen once).
"""

import re

from playwright.sync_api import Page, expect

OWNER_PASS = "owner-pass-123"
SECTIONS = ["Dashboard", "Customers", "Measurements", "New Bill", "Search Bills", "Orders",
            "Ready for Delivery", "Payments", "Inventory", "Staff", "Expenses", "Reports",
            "Reminders", "Settings & Backup"]
SHOTS = "test-results"


def test_1_setup_wizard(page: Page, live_server):
    page.goto(live_server)
    expect(page).to_have_url(re.compile(r"/setup$"))
    expect(page.locator("#shop\\.name")).to_have_value("MARKANDEYA TAILORS")
    page.fill("#display_name", "Test Owner")
    page.fill("#username", "owner")
    page.fill("#password", OWNER_PASS)
    page.fill("#confirm", OWNER_PASS)
    page.fill("#bill_number_start", "47328")
    page.screenshot(path=f"{SHOTS}/setup.png", full_page=True)
    page.click("text=Finish setup")
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
    expect(page.get_by_test_id("next-bill")).to_have_text("47328")


def login(page: Page, live_server):
    page.goto(f"{live_server}/login")
    page.fill("#username", "owner")
    page.fill("#password", OWNER_PASS)
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()


def test_2_login_and_all_sections(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(f"{live_server}/login")
    page.fill("#username", "owner")
    page.fill("#password", "wrong-password")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("alert")).to_contain_text("Wrong username or password.")
    login(page, live_server)
    page.screenshot(path=f"{SHOTS}/dashboard.png", full_page=True)
    nav = page.locator(".sidebar nav")
    for name in SECTIONS:
        nav.get_by_role("link", name=re.compile(rf"^{re.escape(name)}")).click()
        expect(page.locator("h1.page-title")).to_have_text(name if name not in ("Dashboard",) else "Dashboard")


def test_3_settings_saved_through_browser(page: Page, live_server):
    login(page, live_server)
    page.goto(f"{live_server}/settings/group/shop")
    page.fill("#shop\\.phone_2", "7000000002")
    page.get_by_role("button", name="Save changes").click()
    expect(page.locator(".alert-success")).to_have_text("Settings saved.")
    expect(page.locator("#shop\\.phone_2")).to_have_value("7000000002")

    page.goto(f"{live_server}/settings/lists/garments")
    row = page.locator("form[data-testid]").filter(has=page.locator("input[value='Shirt']"))
    row.locator("input[name=rate]").fill("350")
    row.get_by_role("button", name="Save").click()
    expect(page.locator(".alert-success")).to_have_text("Saved.")
    page.screenshot(path=f"{SHOTS}/garments.png", full_page=True)

    page.goto(f"{live_server}/settings/bill-number")
    page.fill("#next_value", "47300")  # lower is allowed only while nothing has been issued
    page.get_by_role("button", name="Save bill number").click()
    expect(page.locator(".alert-success")).to_contain_text("47300")


def test_4_mobile_menu(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    login(page, live_server)
    bar = page.locator(".mobile-bar")
    expect(bar).to_be_visible()
    expect(bar.get_by_role("link")).to_have_count(5)
    expect(page.locator(".sidebar")).not_to_be_visible()
    page.screenshot(path=f"{SHOTS}/mobile-dashboard.png", full_page=True)
    page.get_by_role("button", name="Menu").click()
    expect(page.locator(".sidebar").get_by_role("link", name=re.compile("^Expenses"))).to_be_visible()
    page.screenshot(path=f"{SHOTS}/mobile-menu.png")


def test_5_logout(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 768})
    login(page, live_server)
    page.locator(".topbar").get_by_role("button", name="Log out").click()
    expect(page.get_by_role("button", name="Log in")).to_be_visible()
    page.goto(f"{live_server}/settings/")
    expect(page).to_have_url(re.compile(r"/login"))
