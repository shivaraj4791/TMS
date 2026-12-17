# MARKANDEYA TAILORS — Tailoring Management System

Local-first shop management app for MARKANDEYA TAILORS (Slimfit): customers,
measurements with immutable per-bill snapshots, billing, orders, payments,
camera/OCR assisted entry, WhatsApp click-to-chat notifications, backup and restore.

**Status:** setup, login, dashboard, Settings, customers, measurements, quick bills, payments,
orders and Ready for Delivery with one-tap Call and WhatsApp. Full bill with measurements and the
printed bill come next.

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python run.py                 # open http://127.0.0.1:5000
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
| [docs/ocr-evaluation-plan.md](docs/ocr-evaluation-plan.md) | How OCR models are compared on the real documents |
| [docs/reference-documents.md](docs/reference-documents.md) | Status of the original bill and measurement sheet |
| [CLAUDE.md](CLAUDE.md) | Rules for developing this project |

Stack: Python, Flask, SQLAlchemy, SQLite, Flask-Migrate, Jinja, Bootstrap 5,
vanilla JS, OpenCV, PaddleOCR / TrOCR / Tesseract (optional), ReportLab, Pytest, Playwright.
All free and open source; runs offline on a Windows or Linux PC.
