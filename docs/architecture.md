# Architecture — MARKANDEYA TAILORS (TMS)

Status: **Phase 0 draft, awaiting owner review.** Nothing here is implemented yet.

## 1. Goals that shape the design

1. Correct billing and measurement records over everything else.
2. One shop, one computer, works offline. Phones on the same Wi‑Fi are optional.
3. Simple for a traditional tailor: few screens, large targets, New Bill is the hub.
4. Free and open-source only. No paid API, hosting or database is required.
5. AI/OCR is an assistant, never an authority: a human confirms every value.

## 2. Shape of the system

A single **local-first Flask monolith** with server-rendered Jinja pages, a thin
layer of vanilla JavaScript, and SQLite. No React, no microservices, no cloud.

```
Browser (desktop / phone on shop Wi‑Fi)
   │  HTML forms + small JS (camera, live totals, row add/remove)
   ▼
Flask app (waitress WSGI server, 127.0.0.1 by default)
   ├── blueprints/      HTTP only: parse form → call service → render
   ├── services/        all business rules (billing, measurements, orders,
   │                    payments, notifications, backup, numbering)
   ├── services/ocr/    replaceable OCR pipeline (optional heavy deps)
   ├── models/          SQLAlchemy 2.0 models
   └── templates/ static/
   ▼
SQLite (instance/tms.db, WAL mode, foreign_keys=ON)
Protected files (instance/uploads/…) — served only through an authenticated route
Backups (instance/backups/…zip) — DB snapshot + uploads + manifest
```

### Layers and rules

| Layer | Responsibility | Must not |
|---|---|---|
| Blueprint (route) | Auth check, CSRF, form parsing/validation, redirect/render | Contain business rules or raw SQL |
| Service | Business rules, transactions, invariants, audit records | Import Flask `request`/`session` |
| Model | Tables, constraints, relationships | Hold workflow logic |
| OCR service | Image → *suggested* structured fields + confidence | Write to business tables |
| Integrations | WhatsApp link builder, future SMS/email/cloud backup | Be required for core operations |

Services are plain Python callable from tests without HTTP. Each write
operation runs in one database transaction (`with db.session.begin():`).

### Replaceable interfaces

Defined as small Python `Protocol` classes so implementations can be swapped
from settings without touching callers:

- `OcrEngine` — `recognize(image, hints) -> list[TextRegion]` (PaddleOCR, TrOCR, Tesseract, or a fake for tests).
- `DocumentClassifier` — cash bill vs measurement sheet vs unknown.
- `NotificationChannel` — `prepare()`, `open_url()`; first implementation is WhatsApp click‑to‑chat. A paid provider could be added later, never required.
- `BackupTarget` — local folder first; USB drive / other folder later.
- `PdfRenderer` — browser print (HTML + print CSS) first; ReportLab for downloadable PDFs.

## 3. Technology choices

| Concern | Choice | Why |
|---|---|---|
| Language/runtime | Python 3.11+ | Matches OCR stack; Windows friendly |
| Web | Flask 3, Jinja, Flask-Login, Flask-WTF (CSRF) | Small, well known |
| DB | SQLite + SQLAlchemy 2.0 + Flask-Migrate (Alembic) | Single file, zero admin, migrations |
| Server | waitress | Pure Python, works on Windows, no compiler |
| UI | Bootstrap 5 (vendored, no CDN), Bootstrap Icons, vanilla JS | Works offline |
| i18n | Flask-Babel (English, Telugu) | Phase 7; strings wrapped from Phase 1 |
| PDF/print | HTML print stylesheet; ReportLab for PDF files | Free, offline |
| Images | Pillow, OpenCV (headless) | Validation, preprocessing |
| OCR | PaddleOCR (detection + recognition), TrOCR optional, Tesseract for printed text | Chosen after evaluation (see `ocr-evaluation-plan.md`) |
| Tests | Pytest, Playwright (Python) | Mandatory test list in `implementation-plan.md` |

Exact versions are pinned in `requirements*.txt` in Phase 1 (core) and Phase 5
(OCR) after checking current releases. OCR dependencies live in a separate
`requirements-ocr.txt`, so the shop app installs and runs without them; the
camera then still saves photos and the owner types values manually.

## 4. Proposed repository layout

```
TMS/
├── CLAUDE.md
├── README.md
├── requirements.txt            core runtime
├── requirements-ocr.txt        optional OCR stack
├── requirements-dev.txt        pytest, playwright, ruff
├── run.py                      starts waitress (local or LAN mode)
├── tms/
│   ├── __init__.py             create_app()
│   ├── config.py
│   ├── extensions.py           db, migrate, login, csrf, babel
│   ├── models/                 one module per area
│   ├── services/
│   │   ├── numbering.py        bill / customer number sequences
│   │   ├── money.py            paise helpers, formatting
│   │   ├── billing.py  payments.py  orders.py  measurements.py
│   │   ├── customers.py  notifications.py  backup.py  audit.py
│   │   ├── files.py            protected upload storage
│   │   └── ocr/
│   │       ├── image_preprocessor.py  document_classifier.py
│   │       ├── paddle_engine.py  trocr_engine.py  printed_text_engine.py
│   │       ├── extraction_service.py  validation_service.py
│   │       └── interfaces.py
│   ├── blueprints/             auth, dashboard, customers, measurements,
│   │                           bills, orders, payments, inventory, staff,
│   │                           expenses, reports, reminders, settings, files
│   ├── templates/  static/ (css, js, vendor/bootstrap, img)
│   └── translations/
├── migrations/
├── tests/  (unit/, integration/, e2e/, fixtures/ — fake data only)
├── ocr_eval/                   evaluation scripts (data/ is git-ignored)
├── references/                 owner's originals, git-ignored
└── docs/
```

## 5. Navigation (14 sections)

Dashboard · Customers · Measurements · **New Bill** · Search Bills / Bill History ·
Order Management · Ready for Delivery · Payments · Inventory · Staff Management ·
Expenses · Reports & Analytics · Reminders & Notifications · Settings & Backup.

- No separate "Festival & Marriage" menu: the **occasion** is a field on each bill.
- No separate "Scan Bill" menu: camera icons live **inside New Bill** (heading, and beside each garment's measurement block). Historical bill import starts from the New Bill heading camera → "Scan existing cash bill", which switches the form into *import mode* (see `workflows.md`).
- Phones get a bottom bar with the five most used items (Dashboard, Customers, New Bill, Orders, Search) and a menu for the rest.

## 6. Key design decisions

| # | Decision | Reason |
|---|---|---|
| D1 | Money stored as **integer paise** (`INTEGER`), computed with `int`/`Decimal` only | No floating point in finance |
| D2 | Bill numbers from a **sequence table** incremented inside `BEGIN IMMEDIATE` transaction; never reused; cancelled bills keep their number | Sequential and gap-safe under concurrency |
| D3 | New-bill numbering **starts from a configurable number** (Settings) set above the highest paper bill number; imported historical bills keep their own number and are flagged `is_historical` | Old and new numbers never collide; a collision on import is a duplicate warning |
| D4 | **Two measurement record types**: versioned customer profile (latest + history) and **immutable snapshot** per billed garment; snapshot *copies* values | Updating a customer never changes an old bill |
| D5 | Immutability enforced twice: service layer never updates snapshots/payments, and SQLite `BEFORE UPDATE/DELETE` triggers abort | Defence in depth |
| D6 | Payments are **append-only**; corrections are reversal entries with reason and audit | No silent deletion |
| D7 | Financial and historical rows use **soft cancellation**; FKs use `ON DELETE RESTRICT` | No cascading loss of history |
| D8 | Every bill item is expanded into **garment units** (one per piece) for status; a unit can carry its own snapshot when its measurements differ | Per-piece readiness and per-piece measurements |
| D9 | Measurement values stored as the **text as written** plus a normalized decimal string and unit | Keeps "15½" exactly; avoids float |
| D10 | OCR results stored in `ocr_extractions` as **suggestions**; business rows are written only by the confirm action | Human verification before save |
| D11 | Uploaded files saved under random UUID names outside `static/`, metadata + SHA‑256 in SQLite | Path-traversal safe, duplicate detection |
| D12 | Notifications have a unique **event key**; status ladder Prepared → WhatsApp opened → Manually confirmed sent → Provider confirmed | Prevents duplicates; honest reporting |
| D13 | Binds to `127.0.0.1` by default; LAN mode is an explicit setting/flag with a warning | Not exposed publicly by default |
| D14 | Mobile capture uses `<input type="file" accept="image/*" capture="environment">` as the primary path; `getUserMedia` live preview only on secure contexts | `getUserMedia` needs HTTPS on LAN; the file input works over plain HTTP |
| D16 | Measurement templates are **ordered position lists** (the paper slips are unlabelled sequences); owner names positions in Settings; quick sequence entry `38-36¼-41½` splits into fields | Matches how the proprietor writes |
| D17 | Bill number is also the measurement-slip number (same serial on paper); import links bill ↔ slips by number first | Mirrors the paper book |
| D18 | First-run **setup wizard** creates the owner, confirms shop details and asks for the first digital bill number; the bill number can later only move above numbers already used | Owner decision 2026-12-12: start number configurable at setup |
| D15 | Shop identity, timings, holiday, rates, occasions, categories, payment methods, units, bill-number start, templates all live in the database and are editable in Settings | Nothing business-specific hardcoded |

## 7. Security model (summary; details in CLAUDE.md)

- Users: `owner` (everything incl. settings, backup/restore, corrections) and `staff` (billing, orders, measurements; no settings/restore/corrections). Configurable later.
- Password hashing via Werkzeug (scrypt), login rate limiting, session cookie `HttpOnly`, `SameSite=Lax`, idle timeout, secret key generated on first run into `instance/`.
- CSRF on every POST (Flask-WTF), server-side validation for all input.
- Uploads: allow-list of types (JPEG, PNG, WebP, HEIC if decodable, PDF), size limit from settings, magic-byte + Pillow decode check, EXIF stripped from derived copies (original kept), UUID filenames, served only via `/files/<id>` after auth.
- No customer data in logs, tests or the Git repository.

## 8. Open questions for the owner (recorded as settings, not invented)

1. Reference images received; findings in `reference-documents.md`. Open: the meaning of each measurement position, circled numbers and the `c` suffix on the slips.
2. Highest paper bill number in use (sets the first digital bill number).
3. Bill number format (plain number, or prefix such as a year).
4. Garment rates — entered by the owner in Settings; no defaults are invented.
5. Measurement unit(s) used (inches assumed only as a *setting default*, editable).
6. Whether staff should log in individually or share the shop login.
7. Whether customers' birthdays should be collected (needed for birthday greetings).
