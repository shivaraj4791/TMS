# Implementation plan

Status: **Phase 0 complete when the owner approves the architecture.** No feature
code is written before that review. Each phase ends with: tests green → docs
updated → `git diff` reviewed → commit (author `shivaraj4791`) → push → short report.
A phase never starts while the previous phase has failing critical tests.

## Phase 0 — Project setup (this commit)
Repository inspected (empty), reference documents checked (missing), architecture,
database design, workflows, CLAUDE.md, four skills, this plan, OCR evaluation plan, `.gitignore`.

## Phase 1 — Foundation  ✅ done 2026-12-12
Delivered: app factory, SQLite pragmas + `BEGIN IMMEDIATE` helper, migration `0001`, one-time setup wizard (owner, shop details, first bill number, default lists, no rates), login with lockout and idle timeout, owner/staff roles, CSRF, security headers, 14-section navigation (unbuilt sections say which phase builds them), dashboard (real next bill number and setup checklist only), Settings (shop, bill wording/numbering, measurement rules, security, system, lists, logins). 76 tests (71 pytest + 5 Playwright).

Planned scope:
- `create_app()`, config (dev/test/prod), waitress `run.py` (127.0.0.1 default; `--lan` flag).
- SQLAlchemy models for users, shop_settings, sequences, configurable lists, audit_events; first migration; SQLite pragmas; first-run setup wizard (owner account, shop details, first bill number; seeds occasions/categories/payment methods/garment names — **no rates, no fake customers**).
- Auth: login/logout, hashing, lockout, session timeout, CSRF, role decorator.
- Base layout: blue/white theme tokens, 14-section navigation, mobile bottom bar, vendored Bootstrap.
- Dashboard shell showing only real counts (zero on an empty DB, no sample data).
- Settings: shop identity, timings, holiday, bill number start/format, units, upload limit.
- Tests: app factory, login/CSRF, settings round-trip, sequence concurrency, pragmas on.

## Phase 2 — Customers and measurements  ✅ done 2026-12-16
Delivered: customer register/edit/switch-off, customer IDs (C00001, prefix in Settings), mobile normalization with duplicate warning and explicit confirmation, search by name/mobile/ID (bill number joins in Phase 3), customer profile page; slip positions Pant 1…8 and Shirt 1…16 renamable/extendable in Settings; per-garment measurement versions with quick sequence entry (`38 - 36¼ - (27)`), conflict detection between box and quick line, circled values kept as circled, history page, printable slips; immutable snapshots with SQLite triggers; dashboard customer counts. 153 tests (144 pytest + 9 Playwright).

Planned scope:
- Customer register/edit/deactivate, customer code, duplicate mobile warning, search (name, phone, ID, bill no).
- Measurement templates (seeded from the reference sheet after review), profiles with versions, history view, previous retrieval, printable sheet.
- Snapshot service + immutability triggers.
- Tests: register, duplicate number, search by name/phone, add Shirt/Pant, retrieve previous, update latest, snapshots never change.

## Phase 3 — Billing
**Quick bill part ✅ done 2026-12-17** (owner asked for it first): bill with next number or the red paper-book number, name, mobile (existing customer reused or chosen), dresses per garment, optional amounts (rate from Settings when empty), discount, advance with method, occasion, delivery date; one-transaction save creating customer if needed, items, order and advance; additional payments, owner corrections by reversal, owner cancellation (number never reused); bill search by number/name/mobile/ID; bill page. Orders: Received → In progress → Ready → Delivered with history, filters (active, overdue, ready, delivered, all), Ready for Delivery page, one-tap Call (`tel:`) and WhatsApp with a message from Settings, opened/informed recorded, one message per order. Delivered never marks paid. DB triggers protect payments, history, bills and orders. 185 tests (174 pytest + 11 Playwright).
**Printed bill and backup ✅ done 2026-12-17:** A5 printed cash bill matching the paper original (all printed garments, quantities, Rs/Ps columns, Total/Advance/Balance, timings, delivery date, Telugu note); backup zip (SQLite online backup + uploads + manifest with counts and SHA-256), download, daily automatic backup with pruning, owner-only restore with typed confirmation, verification (hashes, integrity check, counts, schema) and a safety backup first. 196 tests (184 pytest + 12 Playwright).
**Measurements for each dress ✅ done 2026-12-17:** on the bill page each dress gets Add/Change measurements (quick line or boxes, prefilled from the customer's saved measurements) or one-tap Use saved measurements. The bill keeps its own locked snapshot; a tick also saves the values as a new version of the customer's measurements. Changing is allowed until delivery (old snapshot kept, change audited); blocked on cancelled bills. Printable PANT/SHIRT slips carry the bill number as the red serial. 203 tests (190 pytest + 13 Playwright).
**Finalisation ✅ 2026-12-17:** Payments page (by date and method, corrections subtract) and owner-only Reports (bills, billed, collected, cancelled, outstanding, by occasion and garment) from real records; security sweep test over every route (login, CSRF, owner-only, headers, localhost binding); Windows guide with `start.bat` / `start-lan.bat` and browser auto-open. Remaining menu sections show "Later". 213 tests (199 pytest + 14 Playwright).
**Customer QR ✅ 2026-12-17 (owner request):** secret 192-bit link per bill (migration 0004, backfilled), no-login customer page (status steps, delivery date, money, Call/WhatsApp shop; English + Telugu; Add to Home screen manifest), QR on the printed bill and bill page, Send link on WhatsApp, owner can renew the link, setting to switch off and public address setting. Internet exposure only through a customer-only app copy on 127.0.0.1:5050 (`TMS_PUBLIC_ONLY`), guide for free Tailscale Funnel. Also fixed: on/off switches in Settings never saved "on".
**Shop QR card ✅ 2026-12-17:** printable counter card (A5) with one QR → `/s` page where the customer types mobile + bill number (5 wrong tries per mobile per 30 min), then sees the bill and their other open orders; installable to the home screen.
**Customer Android app ✅ 2026-12-17:** `android/` WebView app (opens `/s`, remembers last order, Call/WhatsApp outside, offline screen), signed release build script (key kept outside the repo); owner uploads the APK in Settings (extension, size, ZIP signature, manifest + dex checks; stored in `instance/`); `/get` downloads it on Android with warning instructions, other phones go to `/s`; `/app.apk` served only when enabled. Also: Install-app button + service worker; duplicate flash messages fixed on five pages.
Still to do in Phase 3: full bill with measurements per garment.

- **Quick bill** (owner request 2026-12-17): bill number, name, mobile, dress count; measurements optional (paper slip or slip photo). See `workflows.md` §11.
- New Bill screen (layout per `workflows.md`), garment rows, rates from Settings, per-piece measurements, occasion.
- Atomic save: number + bill + items + units + snapshots + order + advance.
- Payments (advance, additional, reversal by owner), outstanding balance, cancellation (number kept).
- Printable bill (HTML print CSS matching the original) + PDF (ReportLab).
- Bill search page with full detail.
- Tests: create bill, unique number, multiple garments, calculations, advance, partial payments, outstanding, cancelled number not reused; Playwright New Bill happy path.

## Phase 4 — Order management
- Ready → one-tap **Call** (`tel:`) and **WhatsApp** buttons for the customer (free; automatic calls only with an optional paid provider later).
- Order list with filters (pending, active, ready, delivered, overdue), garment-unit status, staff assignment, status history, Ready for Delivery page, Deliver dialog.
- Tests: change status, unit ready, overall ready, partial ready, delivered (payments unchanged).

## Phase 5 — Camera and AI
- ~~Bulk upload of old book pages~~ — dropped by the owner 2026-12-17.
- Run the OCR evaluation (`ocr-evaluation-plan.md`) on the real reference images first; record results in `docs/ocr-evaluation-results.md`; pick configuration.
- Upload pipeline (validation, protected storage, SHA‑256), camera UI inside New Bill (heading, Shirt, Pant, other garments), crop/rotate/enhance/remove.
- `services/ocr/` modules, background processing, review screen with confidence, confirm-before-apply, historical import mode with duplicate detection and manual matching.
- Tests: upload/validate/save/preview, recognition on fixture images (synthetic, no real customers), routing Shirt vs Pant, nothing saved without confirmation, import keeps original number and date.

## Phase 6 — Notifications
- Message templates (EN/TE), event keys, WhatsApp URL builder, status ladder, reminders list (delivery due, pending payments, birthdays).
- Tests: correct URL/encoding, duplicate prevention, status recording.

## Phase 7 — Business features
- Inventory, staff, expenses, reports & charts (real data only, date filters), loyalty (visit/bill counts), Telugu translations.

## Phase 8 — Final testing and delivery
- Security review (auth, CSRF, uploads, path traversal, access control), full Playwright run (desktop + mobile viewport), backup/restore round-trip with attachments, docs, Windows setup guide (Python install, venv, `run.bat`, desktop shortcut, daily backup), optional LAN setup guide.

## Mandatory test matrix (owner's list → phase)

| Area | Tests | Phase |
|---|---|---|
| Customers | register, duplicate number, search by name, search by phone | 2 |
| Billing | create, unique number, multiple garments, calculations, advance, partial payments, outstanding | 3 |
| Measurements | add Shirt, add Pant, retrieve previous, update latest, snapshots unchanged | 2–3 |
| Camera/OCR | capture/upload, validate, save attachment, preview, recognize, route to garment, require verification | 5 |
| Bill search | by number, original bill image, digital bill, correct measurements, measurement photos | 3, 5 |
| Orders | change status, unit ready, overall ready, partial ready, delivered | 4 |
| Notifications | WhatsApp URL, duplicate prevention, action records | 6 |
| Data | backup DB, backup photos, restore DB, verify records + attachments | 8 (backup service built in 3) |
