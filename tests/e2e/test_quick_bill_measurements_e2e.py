"""Full bill in the browser: quick bill → measurements for each dress → slips with the bill number."""

from playwright.sync_api import Page, expect

from ..integration.test_customer_page import fake_apk
from .test_phase2_customers_e2e import login

SHOTS = "test-results"


def test_measurements_on_bill_and_slips(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.locator(".sidebar").get_by_role("link", name="New Bill").click()
    page.check("#mode-paper")
    page.fill("#paper_no", "52001")
    page.fill("#full_name", "Test Measure")
    page.fill("#phone", "9000000089")
    page.get_by_label("Pant", exact=True).fill("2")
    page.get_by_label("Shirt", exact=True).fill("1")
    page.get_by_role("button", name="Save bill").click()
    expect(page.get_by_test_id("bill-no")).to_have_text("52001")

    page.get_by_test_id("dress-Pant").get_by_role("link", name="Add measurements").click()
    page.fill("#seq_pant", "38 - 36¼ - (27)")
    page.fill("#design_notes", "Two pleats")
    page.screenshot(path=f"{SHOTS}/bill-measure.png", full_page=True)
    page.get_by_role("button", name="Save measurements on this bill").click()
    expect(page.locator(".alert-success")).to_contain_text("Pant measurements saved on bill 52001")
    pant = page.get_by_test_id("dress-Pant")
    expect(pant).to_contain_text("36¼")
    expect(pant.locator(".circled")).to_have_text("27")
    expect(pant.get_by_role("link", name="Change measurements")).to_be_visible()

    page.get_by_test_id("dress-Shirt").get_by_role("link", name="Add measurements").click()
    page.fill("#seq_shirt", "43, 18½, 15½")
    page.uncheck("#update_profile")
    page.get_by_role("button", name="Save measurements on this bill").click()
    expect(page.get_by_test_id("dress-Shirt")).to_contain_text("18½")
    page.screenshot(path=f"{SHOTS}/bill-with-measurements.png", full_page=True)

    page.get_by_role("link", name="Print Pant / Shirt slips").click()
    slips = page.get_by_test_id("bill-slips")
    expect(slips.locator(".serial")).to_have_text(["52001", "52001"])
    expect(slips).to_contain_text("36¼")
    expect(slips).to_contain_text("Two pleats")
    page.screenshot(path=f"{SHOTS}/bill-slips.png", full_page=True)


def test_payments_and_reports_pages(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.locator(".sidebar").get_by_role("link", name="Payments").click()
    expect(page.get_by_role("heading", name="Payments", exact=True)).to_be_visible()
    expect(page.get_by_test_id("payments-total")).to_contain_text("₹")
    page.screenshot(path=f"{SHOTS}/payments.png", full_page=True)
    page.locator(".sidebar").get_by_role("link", name="Reports").click()
    expect(page.get_by_test_id("report-figures")).to_contain_text("Bills")
    page.screenshot(path=f"{SHOTS}/reports.png", full_page=True)


def test_customer_qr_page_on_phone(page: Page, live_server, browser):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.goto(f"{live_server}/settings/group/customers")
    page.get_by_label("Public address for the customer QR").fill("https://test-shop.example.ts.net")
    page.get_by_role("button", name="Save").click()
    page.locator(".sidebar").get_by_role("link", name="New Bill").click()
    page.check("#mode-paper")
    page.fill("#paper_no", "53001")
    page.fill("#full_name", "Test Qr Customer")
    page.fill("#phone", "9000000091")
    page.get_by_label("Pant", exact=True).fill("1")
    page.get_by_label("Amount for Pant").fill("650")
    page.fill("#advance", "250")
    page.get_by_role("button", name="Save bill").click()
    expect(page.get_by_test_id("customer-qr").locator("svg")).to_be_visible()
    link = page.locator("#customer-link a[target=_blank]").first.inner_text()
    assert link.startswith("https://test-shop.example.ts.net/c/")
    page.screenshot(path=f"{SHOTS}/bill-customer-qr.png", full_page=True)
    page.goto(page.url.split("#")[0] + "/print")
    expect(page.get_by_test_id("bill-qr")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/bill-print-qr.png", full_page=True)

    phone = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    cp = phone.new_page()
    cp.goto(live_server + link.removeprefix("https://test-shop.example.ts.net"))
    expect(cp.get_by_test_id("cu-bill-no")).to_have_text("53001")
    expect(cp.get_by_test_id("cu-status")).to_contain_text("Order received")
    expect(cp.get_by_test_id("cu-balance")).to_have_text("₹400.00")
    expect(cp.get_by_role("link", name="Log out")).to_have_count(0)
    cp.screenshot(path=f"{SHOTS}/customer-page-phone.png", full_page=True)

    # Counter card: scan → type mobile + bill number → the same page.
    page.goto(f"{live_server}/settings/shop-qr-card")
    expect(page.get_by_test_id("shop-qr-card").locator("svg")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/shop-qr-card.png", full_page=True)
    cp.goto(f"{live_server}/s")
    cp.fill("#phone", "90000 00091")
    cp.fill("#bill_no", "53001")
    cp.screenshot(path=f"{SHOTS}/shop-qr-lookup-phone.png", full_page=True)
    cp.get_by_role("button", name="Show my order").click()
    expect(cp.get_by_test_id("cu-bill-no")).to_have_text("53001")
    cp.goto(f"{live_server}/s")
    cp.fill("#phone", "9000000091")
    cp.fill("#bill_no", "99999")
    cp.get_by_role("button", name="Show my order").click()
    expect(cp.get_by_test_id("cu-error")).to_contain_text("No order found")
    phone.close()

    # Android app file: owner uploads it; an Android phone scanning the card downloads it.
    page.goto(f"{live_server}/settings/customer-app")
    page.set_input_files("#apk", files=[{"name": "markandeya.apk", "mimeType": "application/vnd.android.package-archive",
                                         "buffer": fake_apk()}])
    page.get_by_role("button", name="Save app file").click()
    expect(page.locator(".alert-success")).to_contain_text("App file saved")
    android = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, device_scale_factor=2,
                                  user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Mobile Safari/537.36",
                                  accept_downloads=True)
    ap = android.new_page()
    with ap.expect_download() as dl:
        ap.goto(f"{live_server}/get", wait_until="commit")
    assert dl.value.suggested_filename == "markandeya-tailors.apk"
    expect(ap.get_by_test_id("download-apk")).to_be_visible()
    ap.screenshot(path=f"{SHOTS}/get-app-android.png", full_page=True)
    android.close()
