"""Quick bill in the browser: save → mark ready → Call / WhatsApp → informed → delivered."""

from playwright.sync_api import Page, expect

from .test_phase2_customers_e2e import login

SHOTS = "test-results"


def test_quick_bill_to_ready_and_inform(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.locator(".sidebar").get_by_role("link", name="New Bill").click()
    page.check("#mode-paper")
    page.fill("#paper_no", "51001")
    page.fill("#full_name", "Test Quick")
    page.fill("#phone", "9000000077")
    page.get_by_label("Shirt", exact=True).fill("2")
    page.get_by_label("Amount for Shirt").fill("700")
    page.get_by_label("Pant", exact=True).fill("1")
    page.get_by_label("Amount for Pant").fill("400")
    page.fill("#advance", "500")
    page.screenshot(path=f"{SHOTS}/quick-bill.png", full_page=True)
    page.get_by_role("button", name="Save bill").click()
    expect(page.get_by_test_id("bill-no")).to_have_text("51001")
    expect(page.get_by_test_id("balance")).to_have_text("₹600.00")

    page.get_by_role("button", name="Mark ready").click()
    expect(page.locator(".alert-success")).to_contain_text("ready")
    call = page.get_by_role("link", name="Call")
    expect(call).to_have_attribute("href", "tel:+919000000077")
    wa = page.get_by_role("link", name="WhatsApp")
    expect(wa).to_have_attribute("href", __import__("re").compile(r"^https://wa\.me/919000000077\?text=.*51001"))
    page.screenshot(path=f"{SHOTS}/bill-ready.png", full_page=True)
    page.get_by_role("button", name="Mark as informed").click()
    expect(page.locator(".inform-status")).to_have_text("Customer informed (confirmed by shop)")

    page.goto(f"{live_server}/orders/ready")
    expect(page.get_by_test_id("ready-51001")).to_contain_text("Balance ₹600.00")
    page.on("dialog", lambda d: d.accept())  # balance still unpaid: confirm delivery
    page.get_by_test_id("ready-51001").get_by_role("button", name="Delivered").click()
    expect(page.get_by_test_id("ready-51001")).to_have_count(0)

    page.goto(f"{live_server}/bills/?q=51001")
    expect(page.get_by_test_id("balance")).to_have_text("₹600.00")  # delivered is not paid
    page.get_by_role("button", name="Add").click()
    expect(page.get_by_test_id("balance")).to_have_text("₹0.00")


def test_mobile_quick_bill(page: Page, live_server):
    page.set_viewport_size({"width": 390, "height": 844})
    login(page, live_server)
    page.locator(".mobile-bar").get_by_role("link", name="New Bill").click()
    page.fill("#full_name", "Test Mobile")
    page.fill("#phone", "9000000078")
    page.get_by_label("Safari", exact=True).fill("1")
    page.screenshot(path=f"{SHOTS}/mobile-quick-bill.png", full_page=True)
    page.get_by_role("button", name="Save bill").click()
    expect(page.locator(".alert-success")).to_contain_text("saved")
