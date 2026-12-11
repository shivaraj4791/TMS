# CLAUDE.md — MARKANDEYA TAILORS (TMS)

Real business app for one tailoring shop. Correctness of bills and measurements
beats everything. Read `docs/architecture.md`, `docs/database-design.md`,
`docs/workflows.md` and `docs/implementation-plan.md` before changing behaviour.
Project skills: `.claude/skills/` (business rules, OCR, Flask/SQLite, testing).

## Architecture rules
- Local-first Flask monolith: Flask + Jinja + Bootstrap 5 (vendored) + vanilla JS + SQLite via SQLAlchemy 2.0 + Flask-Migrate. Served by waitress.
- No React, microservices, cloud services, CDNs or paid APIs. Core shop operations must work offline.
- Blueprints handle HTTP only; **all business rules live in `tms/services/`**; services never import `flask.request`/`session`.
- OCR lives in `tms/services/ocr/` behind interfaces; its dependencies are optional (`requirements-ocr.txt`). The app must run without them.
- Integrations (WhatsApp, backups, PDF) go through replaceable interfaces.
- Do not add a dependency without a clear need; prefer the standard library.
- Menu: 14 sections only. No "Festival & Marriage" menu (occasion is a New Bill field). No "Scan Bill" menu (camera icons live inside New Bill).

## Business rules (summary — full list in `.claude/skills/tailor-business-rules/`)
- Never hardcode shop details, garment rates, occasions, categories, units or payment methods: they are settings/tables.
- Unknown business details become configurable settings; never invent them.
- Money is integer paise. Never use float for money.
- Bill numbers: sequential from a DB sequence inside a transaction; never reused, including cancelled bills. Imported historical bills keep their original number and date.
- Saving a bill atomically creates its order, garment units, measurement snapshots and advance payment.
- Customer latest measurement profile (versioned) and per-garment **immutable snapshots** are different records; updating a profile never changes an old bill.
- Payments are append-only; corrections are reversals with reason + audit.
- Delivered ≠ paid. Opening WhatsApp ≠ message delivered.
- OCR output is a suggestion; nothing is saved without human confirmation; never invent or silently replace a value; never mix Shirt and Pant values.
- Dashboards and reports show only real database data; never sample numbers.

## Coding standards
- Python 3.11+, type hints on service functions, `ruff` for lint/format.
- Small functions; services return domain objects or raise `ServiceError` subclasses with user-friendly messages.
- Wrap user-visible strings for translation (`_()`), English + Telugu.
- Templates extend `base.html`; reuse macros in `templates/_macros/`.
- Write code into files directly; don't paste whole files into chat.

## Database conventions
- See `docs/database-design.md`. Plural snake_case tables, `id` PK, `created_at`/`updated_at`.
- `PRAGMA foreign_keys=ON`, WAL, busy_timeout on every connection.
- FKs `ON DELETE RESTRICT`; soft-cancel financial/historical rows; deactivate instead of delete.
- Phone numbers as TEXT (`phone_raw` + `phone_e164`). Measurements as `value_text` + `value_decimal` (string) + `unit`.
- Every schema change is an Alembic migration (`render_as_batch=True`). Never edit an applied migration.
- Immutability triggers on `measurement_snapshots`, `snapshot_values`, `payments`.

## Testing
- `pytest` for unit/integration (`tests/unit`, `tests/integration`), Playwright for browser (`tests/e2e`).
- Run: `pytest -q` ; browser: `pytest tests/e2e --browser chromium`.
- Test DB is a temp SQLite file per test session; uploads go to a temp dir.
- Fixtures use obviously fake data (e.g. "Test Customer", `+910000000001`). **Never real customer details.**
- A feature is not done until its tests pass. Do not claim something works without running it.
- Mandatory test matrix: `docs/implementation-plan.md`.

## GitHub workflow
- Repository: https://github.com/shivaraj4791/TMS (single source of truth; no other repos or nested projects).
- Commits must be authored and committed as **shivaraj4791** (`118106495+shivaraj4791@users.noreply.github.com`). Do not add `Co-Authored-By` or other AI attribution trailers to commits.
- One commit (or a few) per verified phase, clear messages (`phase-N: …`).
- Never force-push, rewrite remote history, or run destructive git commands without the owner's permission. Verify pushes succeeded (`git ls-remote`).
- Never commit: `.env`, secrets, `*.db`, `instance/`, uploads, backups, real bills/measurement photos (`references/` is git-ignored), OCR datasets.

## Security requirements
- Bind to 127.0.0.1 by default; LAN access only via explicit setting/flag with a warning. Never expose publicly by default.
- Werkzeug password hashing, login lockout, secure session cookies, idle timeout, secret key generated into `instance/`.
- CSRF on all POSTs (Flask-WTF); validate every input server-side.
- Uploads: type allow-list, size limit, magic-byte + Pillow decode check, UUID filenames, stored outside `static/`, served via authenticated route with `send_file` on a resolved path inside the uploads root (path traversal check).
- Role checks: owner-only for settings, restore, payment reversal, bill cancellation.
- No customer data in logs. PDFs generated from escaped data only.
- Backups include DB + uploads + manifest with hashes; restore is verified before swap.
