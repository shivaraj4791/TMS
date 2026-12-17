"""Printed bill and backup in the browser."""

from playwright.sync_api import Page, expect

from .test_phase2_customers_e2e import login

SHOTS = "test-results"


def test_print_bill_and_backup(page: Page, live_server):
    page.set_viewport_size({"width": 1366, "height": 900})
    login(page, live_server)
    page.goto(f"{live_server}/bills/new")
    page.fill("#full_name", "Test Print")
    page.fill("#phone", "9000000088")
    page.get_by_label("Shirt", exact=True).fill("2")
    page.get_by_label("Amount for Shirt").fill("700")
    page.get_by_label("Pant", exact=True).fill("1")
    page.get_by_label("Amount for Pant").fill("450")
    page.fill("#advance", "500")
    page.get_by_role("button", name="Save bill").click()
    page.get_by_role("link", name="Print bill").click()
    bill = page.get_by_test_id("cash-bill")
    expect(bill).to_contain_text("CASH BILL")
    expect(bill).to_contain_text("Test Print")
    expect(page.get_by_test_id("print-balance")).to_have_text("650")
    bill.screenshot(path=f"{SHOTS}/printed-bill.png")
    page.emulate_media(media="print")
    page.pdf(path=f"{SHOTS}/printed-bill.pdf", format="A5", print_background=True)
    page.emulate_media(media="screen")

    page.goto(f"{live_server}/settings/backup")
    page.get_by_role("button", name="Make a backup now").click()
    expect(page.locator(".alert-success")).to_contain_text("Backup saved")
    expect(page.get_by_test_id("backup-row").first).to_be_visible()
    row = page.get_by_test_id("backup-row").first
    row.get_by_placeholder("Type RESTORE").fill("RESTORE")
    row.get_by_role("button", name="Restore").click()
    expect(page.locator(".alert-success")).to_contain_text("Restored")
    page.screenshot(path=f"{SHOTS}/backup.png", full_page=True)
    page.goto(f"{live_server}/bills/?q=Test Print")
    expect(page.get_by_role("link", name="Test Print").or_(page.get_by_text("Test Print").first)).to_be_visible()
