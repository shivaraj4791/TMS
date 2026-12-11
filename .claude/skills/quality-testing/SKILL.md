---
name: quality-testing
description: Testing and verification rules for TMS with Pytest and Playwright, including the mandatory test matrix and fake-data policy. Use before claiming any feature works, before committing a phase, and when writing tests.
---

# Quality and testing

## Rules
- Do not claim a feature works until its tests have run and passed in this session. Report failures with output.
- Fix failing tests before marking a feature or phase complete. Never skip, xfail or delete a test to get green.
- After a failure, re-run only the failing tests while fixing; run the full suite before committing a phase.
- Fixtures use obviously fake data only ("Test Customer", `+910000000001`, synthetic images). Never real customer names, phones, measurements or photos.

## Layout
```
tests/
  conftest.py        app factory with temp SQLite file + temp uploads dir, logged-in clients (owner, staff)
  factories.py       helpers to create customers, bills, payments
  unit/              money, phone, measurement parsing, numbering, WhatsApp URL
  integration/       services + routes against SQLite
  e2e/               Playwright (pytest-playwright), desktop + mobile viewport
  fixtures/images/   synthetic documents only
```

## Commands
- `pytest -q` (unit + integration)
- `pytest tests/e2e --browser chromium` (server started by a fixture on a free localhost port)
- `ruff check . && ruff format --check .`

## Mandatory matrix (must exist and pass by Phase 8)
- Customers: register, duplicate number, search by name, search by phone.
- Billing: create bill, unique number, multiple garments, calculations, advance, partial payments, outstanding; cancelled number not reused; concurrent numbering.
- Measurements: add Shirt, add Pant, retrieve previous, update latest, historical snapshots unchanged (compare before/after), DB rejects snapshot UPDATE/DELETE.
- Camera/OCR: upload, validate (reject bad type/size/corrupt), save attachment, preview, recognize (fake engine + one real-engine smoke test when installed), route Shirt vs Pant, nothing saved without confirmation, import keeps number/date, duplicate import detected.
- Bill search: by number; shows original bill image, digital bill, exact snapshot measurements, measurement photos.
- Orders: change status, unit ready, overall ready, partial ready, delivered leaves payments unchanged.
- Notifications: correct WhatsApp URL/encoding, duplicate event prevented, status ladder recorded.
- Data: backup DB + photos, restore into fresh instance, verify record counts, hashes and attachment availability.
- Security: login required everywhere, CSRF enforced, staff blocked from owner actions, path traversal on `/files` rejected.

## Before each phase commit
1. Full `pytest` + relevant Playwright tests green.
2. `git status` / `git diff --stat`: no DB, uploads, backups, secrets or real images staged.
3. Docs updated. Commit as shivaraj4791, push, verify with `git ls-remote`.
