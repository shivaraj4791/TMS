"""Full bill in the browser: quick bill → measurements for each dress → slips with the bill number."""

from playwright.sync_api import Page, expect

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
