# MARKANDEYA TAILORS — Tailoring Management System

Local-first shop management app for MARKANDEYA TAILORS (Slimfit): customers,
measurements with immutable per-bill snapshots, billing, orders, payments,
camera/OCR assisted entry, WhatsApp click-to-chat notifications, backup and restore.

**Status: Phase 0 (design) — awaiting architecture review. No application code yet.**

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
