# Database design — SQLite

Status: **Phase 0 draft, awaiting owner review.**

## Conventions

- Table names: plural `snake_case`. Primary key `id INTEGER PRIMARY KEY`.
- Every table has `created_at` and `updated_at` (UTC, ISO‑8601 text via SQLAlchemy `DateTime`), and `created_by_user_id` where a person acts.
- `PRAGMA foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000` on every connection.
- Foreign keys default to **`ON DELETE RESTRICT`**. No cascade deletes on bills, payments, measurements, attachments or orders.
- Money: `*_paise INTEGER NOT NULL CHECK (>= 0)` (adjustments use a signed `amount_paise` with a `kind`).
- Phone numbers: `TEXT`. Store `phone_raw` (as typed) and `phone_e164` (normalized, e.g. `+917000000000`) used for uniqueness checks and WhatsApp.
- Measurement values: `value_text TEXT` (as written, e.g. `15½`, `15 1/2`, `15.5`) + `value_decimal TEXT` (normalized decimal string, e.g. `15.5`, never float) + `unit TEXT`.
- Soft cancellation: `status`, `cancelled_at`, `cancelled_by_user_id`, `cancel_reason`.
- Configurable lists (categories, occasions, garments, payment methods, units) are tables with `is_active` instead of deletion.
- All schema changes go through Flask-Migrate (Alembic) migrations; `render_as_batch=True` for SQLite.

## Entity overview

```
users ─┐
staff ─┤ (staff.user_id optional)
       │
customer_categories ── customers ──┬── customer_measurement_profiles ── profile_values
                                   │          (versioned per garment type)
occasions ─────────────┐           │
                       ▼           ▼
bill_number_sequences  bills ──┬── bill_items ── garment_units ──┐
                               │        │             │          │
                               │        └── measurement_snapshots ── snapshot_values
                               │                 (immutable copies)
                               ├── payments (append-only) ── payment_methods
                               ├── orders ── order_status_history (order + unit level)
                               ├── document_attachments ── ocr_extractions
                               └── notifications

garment_types ── measurement_templates ── measurement_template_fields
inventory_items ── inventory_transactions
expenses, shop_settings, audit_events
```

## Tables

### Identity and configuration

**users** — `username UNIQUE`, `password_hash`, `role` (`owner`|`staff`), `is_active`, `last_login_at`, `failed_login_count`, `locked_until`.

**shop_settings** — key/value: `key TEXT UNIQUE`, `value_json TEXT`, `updated_by_user_id`. Keys are declared in code with type + default (shop name, proprietor, brand, phones, address, timings, weekly holiday, currency format, bill number start/format, upload size limit, measurement unit default, LAN mode, language). Initial values for shop identity come from the owner's message; all editable.

**customer_categories** — `name UNIQUE`, `is_system` (New, Regular), `is_active`, `sort_order`.

**occasions** — `name UNIQUE`, `name_te`, `is_system`, `is_active`, `sort_order`. Seed: Regular / No special occasion, Sankranti, Ugadi, Eid, Dussehra, Diwali, Christmas, Marriage, Other. Custom occasions added here.

**payment_methods** — `name UNIQUE`, `is_active`. Seed: Cash, UPI. Others configurable.

**garment_types** — `code UNIQUE`, `name`, `name_te`, `default_rate_paise INTEGER NULL` (no invented defaults; NULL until owner sets it), `measurement_template_id`, `slip_sections` (`shirt`, `pant` or both — Safari/Suit/Lalachi are written on the Shirt/Pant slips), `is_active`, `sort_order`. Seed names: Pant, Shirt, Jeans, Safari, Suit, Lalachi, West Coat, Sherwani; "Custom" handled per bill item.

**measurement_templates** — `garment_type_id`, `version`, `is_current`. A template version is never edited after use; changes create a new version.

**measurement_template_fields** — `template_id`, `position` (order on the paper slip), `field_key`, `label` (NULL until the owner names it; shown as "Pant 3"), `label_te`, `marker_kind` (none|circled|suffix), `section` (e.g. `pant`, `shirt` for Safari/Suit which combine both), `sort_order`, `input_kind` (`length`|`text`|`choice`), `is_required`, `ocr_aliases_json`. Paper slips are unlabelled ordered sequences (see `reference-documents.md` §3), so fields are defined by position and named by the owner; none are invented.

### Customers and measurements

> **As built in Phase 2 (supersedes the template/profile notes below where they differ):**
> - `measurement_template_fields` are per **slip section** (`pant`, `shirt`), not per garment: `section`, `position`, `field_key` (`pant_1`…), `label` (NULL → "Pant 1"), `label_te`, `is_active`. Garments choose which slip(s) they use (`garment_types.slip_sections`). No template versions are needed because every saved value copies its label.
> - `customer_measurement_profiles` are per **customer + garment type**, versioned; values carry `section`, so Safari/Suit/Lalachi keep Shirt-slip and Pant-slip values apart.
> - Triggers block UPDATE/DELETE on `profile_values`, `measurement_snapshots`, `snapshot_values`, and on every profile column except `is_latest`; profiles cannot be deleted.
> - Customers: `phone_e164` is indexed, not unique (duplicates are warned and need confirmation).


**customers** — `customer_code UNIQUE` (e.g. `C00001`, from sequence), `full_name`, `phone_raw`, `phone_e164` (indexed, **not** unique: families share numbers; duplicates are *detected and warned*, owner decides), `alt_phone`, `address`, `registered_on DATE`, `category_id`, `birthday DATE NULL`, `notes`, `is_active`.
Indexes: `phone_e164`, `lower(full_name)`, `customer_code`.

**customer_measurement_profiles** — the *latest + history* record (type A).
`customer_id`, `garment_type_id`, `template_id`, `version INTEGER`, `is_latest BOOLEAN`, `measured_on DATE`, `unit`, `design_notes`, `notes`, `source` (`manual`|`ocr`|`from_bill`), `source_attachment_id NULL`.
Unique `(customer_id, garment_type_id, version)`; partial unique index `(customer_id, garment_type_id) WHERE is_latest = 1`.
Updating measurements inserts a **new version** and flips `is_latest` in one transaction — earlier versions remain as history.

**profile_values** — `profile_id`, `field_key`, `position`, `label` (copied), `value_text`, `value_decimal`, `unit`, `marker` (e.g. `circled`, `c`). Unique `(profile_id, field_key)`.

### Bills

**bill_number_sequences** — `name UNIQUE` (`bill`, `customer`), `next_value INTEGER`. Incremented inside `BEGIN IMMEDIATE`; the number is consumed even if the bill is later cancelled.

**bills**
| Column | Notes |
|---|---|
| `bill_no TEXT` | Display number. Unique `(bill_no, is_historical)`; plus a check in the service that a new number never equals a historical one |
| `bill_seq INTEGER NULL` | Numeric sequence value for new bills |
| `is_historical BOOLEAN` | `1` for imported paper bills; they never create a new number |
| `bill_date DATE` | Original date for imported bills |
| `customer_id` | RESTRICT |
| `customer_name_on_bill`, `phone_on_bill` | As printed at the time |
| `occasion_id`, `occasion_note` | Occasion of this bill (separate from customer category) |
| `expected_delivery_date DATE` | |
| `subtotal_paise`, `discount_paise`, `final_paise` | Computed by the service from items; `CHECK final = subtotal - discount`, `discount <= subtotal` |
| `status` | `active` | `cancelled` |
| `cancelled_at`, `cancelled_by_user_id`, `cancel_reason` | Soft cancel |
| `notes`, `stitching_instructions` | |

Outstanding balance is **derived**: `final_paise − Σ(non-reversed payments)`; a cached `paid_paise` column is updated in the same transaction as each payment and verified by tests.

**bill_items** — `bill_id`, `line_no`, `garment_type_id NULL`, `custom_garment_name NULL` (one of the two required), `quantity INTEGER CHECK > 0`, `rate_paise`, `amount_paise` (`CHECK amount = quantity * rate`), `design_instructions`, `notes`, `snapshot_id` (default snapshot for all units).

**garment_units** — one row per piece: `bill_item_id`, `unit_no` (1..qty), `status` (`received`|`in_progress`|`ready`|`delivered`|`cancelled`), `assigned_staff_id NULL`, `snapshot_id NULL` (overrides the item snapshot when this piece's measurements differ), `ready_at`, `delivered_at`.

**measurement_snapshots** — immutable (type B). `customer_id`, `garment_type_id`, `template_id`, `unit`, `measured_on`, `design_notes`, `notes`, `source_profile_id NULL` (provenance only), `source_attachment_id NULL`, `created_at`.
**snapshot_values** — `snapshot_id`, `field_key`, `position`, `label`, `value_text`, `value_decimal`, `unit`, `marker`.
SQLite triggers:
```sql
CREATE TRIGGER snapshot_no_update BEFORE UPDATE ON measurement_snapshots
BEGIN SELECT RAISE(ABORT, 'measurement snapshots are immutable'); END;
-- same for DELETE, and for snapshot_values UPDATE/DELETE
```
A snapshot is written once, in the same transaction as the bill, by **copying** values (from the form, a profile, or a confirmed OCR result).

### Orders

**orders** — `bill_id UNIQUE` (exactly one order per bill, created in the bill transaction), `order_date`, `due_date`, `status` (`received`|`in_progress`|`partially_ready`|`ready`|`delivered`|`cancelled`), `assigned_staff_id NULL`, `delivered_at`.
Overall status rules live in `services/orders.py`: all non-cancelled units ready → order may become `ready`; some ready → `partially_ready`. Delivering never changes payments.

**order_status_history** — `order_id`, `garment_unit_id NULL` (NULL = whole order), `from_status`, `to_status`, `changed_by_user_id`, `note`, `created_at`. Append-only.

### Payments

**payments** — append-only. `bill_id`, `kind` (`advance`|`payment`|`reversal`), `amount_paise CHECK > 0`, `method_id`, `paid_on`, `reference` (UPI ref, optional), `note`, `reverses_payment_id NULL UNIQUE`, `created_by_user_id`.
Corrections: a `reversal` row pointing at the wrong payment, with a reason; then a new correct payment. Triggers block UPDATE/DELETE. Overpayment is blocked by the service unless the owner records it explicitly.

### Documents and OCR

**document_attachments** — `uuid UNIQUE`, `storage_path` (relative, inside uploads root), `original_filename` (display only), `mime_type`, `size_bytes`, `sha256` (indexed; duplicate detection), `width`, `height`, `doc_kind` (`cash_bill`|`measurement_sheet`|`other`), `customer_id NULL`, `bill_id NULL`, `bill_item_id NULL`, `is_removed`, `uploaded_by_user_id`. Derived images (cropped/rotated/enhanced) are separate rows with `derived_from_id`; the original is always kept.

**ocr_extractions** — `attachment_id`, `engine` (`paddle`|`trocr`|`tesseract`|`combined`), `engine_version`, `doc_type_detected`, `doc_type_confidence`, `target_hint` (`shirt`|`pant`|`bill`|…), `status` (`pending`|`needs_review`|`confirmed`|`rejected`|`failed`), `fields_json` (each field: value, raw text, confidence, bbox, `uncertain` flag), `error`, `reviewed_by_user_id`, `confirmed_at`, `applied_to` (`bill:<id>` / `profile:<id>`). Raw OCR output is kept for audit and evaluation.

### Notifications

**notifications** — `event_key UNIQUE` (e.g. `order:42:ready`, `bill:42:saved`, `order:42:reminder:2026-12-20`), `kind` (`bill_saved`|`order_confirmation`|`ready`|`partial_ready`|`delivery_reminder`|`payment_pending`|`birthday`), `customer_id`, `bill_id NULL`, `order_id NULL`, `phone_e164`, `message`, `channel` (`whatsapp_click`), `status` (`prepared`|`opened`|`confirmed_sent`|`provider_delivered`|`cancelled`), `prepared_at`, `opened_at`, `confirmed_sent_at`, `confirmed_by_user_id`.

### Business features (Phase 7)

**staff** — `name`, `phone_raw`, `role_title`, `user_id NULL`, `joined_on`, `is_active`, `notes`.
**inventory_items** — `name`, `kind` (`fabric`|`material`|`accessory`), `unit` (m, pcs…), `reorder_level` (decimal text), `is_active`.
**inventory_transactions** — append-only: `item_id`, `kind` (`in`|`out`|`adjust`), `quantity` (decimal text), `cost_paise NULL`, `bill_id NULL`, `note`, `occurred_on`.
**expenses** — `spent_on`, `category`, `amount_paise`, `method_id`, `note`, soft-cancel columns.

### Audit

**audit_events** — append-only: `user_id`, `action` (e.g. `bill.cancel`, `payment.reverse`, `settings.update`, `backup.restore`), `entity`, `entity_id`, `details_json` (no passwords, no images), `created_at`.

## Integrity checklist (enforced by tests)

1. Bill number sequence never repeats, even after cancellation or a failed save.
2. Bill + items + units + snapshots + order + advance payment save atomically or not at all.
3. Updating a profile creates a new version; every existing snapshot is byte-for-byte unchanged.
4. UPDATE/DELETE on snapshots and payments is rejected by the database.
5. Deleting a customer with bills is rejected (RESTRICT); customers are deactivated instead.
6. `final = subtotal − discount`; `amount = qty × rate`; outstanding = final − net payments.
