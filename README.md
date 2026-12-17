# MARKANDEYA TAILORS — Tailoring Management System

Local-first shop management app for MARKANDEYA TAILORS (Slimfit): customers,
measurements with immutable per-bill snapshots, billing, orders, payments,
camera/OCR assisted entry, WhatsApp click-to-chat notifications, backup and restore.

## What it does today

- **New Bill (quick bill):** next bill number or the red paper-book number, customer name and mobile, dresses per garment, amounts, discount, advance, occasion and delivery date. One save creates the customer, bill, order and advance together.
- **Measurements for each dress:** typed as on the paper slip or copied from the customer's saved measurements. Each bill keeps a locked copy; the customer's measurements are versioned.
- **Printing:** the A5 cash bill and the PANT / SHIRT slips, both with the red bill number.
- **Orders:** Received → In progress → Ready → Delivered, overdue list, Ready for Delivery with one-tap **Call**, **SMS** and **WhatsApp** from the shop phone (free, no gateway).
- **Payments:** advances, part payments, owner corrections (never deleted), payments list by date and method.
- **Reports (owner):** bills, billed, collected, cancelled, balance to collect, by occasion and by garment, for any dates.
- **Customer QR (no login):** a printable counter card (like a UPI card) and a QR on every printed bill; opens that bill's status, delivery date and balance on the customer's phone, in English and Telugu. Customer-only copy of the app for the internet; see [docs/customer-qr.md](docs/customer-qr.md).
- **Customers, Search Bills, Dashboard** with real figures only.
- **Settings & Backup:** shop details, bill numbering, garments and rates, occasions, payment methods, slip labels, messages, users, daily automatic backup, download and verified restore.
- **Security:** logins with lockout and idle logout, owner-only pages, CSRF on every form, strict browser headers, this computer only unless LAN is switched on.

Not built yet (shown as "Later" in the menu): Inventory, Staff, Expenses, Reminders, camera/OCR reading of slips, per-dress ready status.

**Shop computer setup (Windows):** see [docs/windows-setup.md](docs/windows-setup.md). Double-click `start.bat`.

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py                 # opens http://127.0.0.1:5000
# or just double-click start.bat (Windows) / ./start.sh (Linux)
```

The first visit opens a one-time setup: owner login, shop details and the **first
digital bill number** (the number after the last red number in the paper bill book).
Data lives in `instance/` (database, secret key) and is never committed.

- Phones on the shop Wi-Fi: `python run.py --lan` (asks for confirmation; off by default).
- Forgotten owner password: `flask --app tms tms reset-password <username>`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q tests/unit tests/integration
pytest -q tests/e2e --browser chromium     # needs a Playwright Chromium
```

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | System shape, layers, technology, decisions, open questions |
| [docs/database-design.md](docs/database-design.md) | Tables, constraints, immutability, integrity checks |
| [docs/workflows.md](docs/workflows.md) | New Bill, camera, historical import, orders, payments, notifications, backup |
| [docs/implementation-plan.md](docs/implementation-plan.md) | Phases 1–8 and the mandatory test matrix |
| [docs/windows-setup.md](docs/windows-setup.md) | Installing and running on the shop's Windows PC, backups, updates |
| [docs/ocr-evaluation-plan.md](docs/ocr-evaluation-plan.md) | How OCR models are compared on the real documents |
| [docs/reference-documents.md](docs/reference-documents.md) | Status of the original bill and measurement sheet |
| [CLAUDE.md](CLAUDE.md) | Rules for developing this project |

Stack: Python, Flask, SQLAlchemy, SQLite, Flask-Migrate, Jinja, Bootstrap 5,
vanilla JS, OpenCV, PaddleOCR / TrOCR / Tesseract (optional), ReportLab, Pytest, Playwright.
All free and open source; runs offline on a Windows or Linux PC.
