# Workflows

Status: **Phase 0 draft, awaiting owner review.**

## 1. Central workflow

```
Customer search → New Bill → Occasion → Garments → Camera / manual measurements
→ Calculate → Save → Track stitching → Mark ready → Notify → Deliver
```

## 2. New Bill (the hub)

Layout target (desktop, 1366×768): two columns, no long scroll for a 2–3 garment bill.

- **Header strip:** "New Bill" + 📷 camera icon · auto bill number (shown as *next number*, confirmed only on save) · bill date · occasion selector · expected delivery date.
- **Customer panel (left):** one search box (name / phone / customer ID / bill no). Selecting a customer shows category, outstanding balance, last bills, last occasion, and *"Use previous measurements"* per garment. "New customer" opens inline fields (name, mobile, address, category) with live duplicate-mobile warning.
- **Garments (centre):** rows of garment type · qty · rate (pre-filled from Settings, editable) · amount (read-only). Each row expands to its measurement block with a 📷 icon, a quick sequence box (type the values as written on the slip, e.g. `38-36¼-41½`, split into ordered fields), "Previous measurements" button, design instructions, notes, and "pieces differ" toggle that splits measurements per piece.
- **Totals (right, sticky):** subtotal · discount · final · advance + method · balance. Totals are previewed in JS and **recomputed authoritatively on the server** at save.
- **Save** → one transaction: number from sequence, bill, items, garment units, measurement snapshots, profile update (if owner ticks "update customer's latest measurements"), order (status Received), advance payment, audit event. Then show the saved bill with Print and "Send on WhatsApp" (bill saved / order confirmation).

Validation blocks save if: no customer, no garment, rate missing, discount > subtotal, advance > final, delivery date before bill date (warning only), or an unconfirmed OCR suggestion is still pending in the form.

## 3. Camera (inside New Bill)

| Icon | Options | Effect |
|---|---|---|
| Beside "New Bill" | Scan existing cash bill · Scan handwritten measurement sheet · Upload a photo | Bill scan → *import mode* (§4). Sheet scan → classifier splits Shirt/Pant sections and fills matching garment rows |
| Beside Shirt block | Take/upload photo | OCR with `target_hint=shirt`; only Shirt fields are filled |
| Beside Pant block | Take/upload photo | `target_hint=pant`; only Pant fields |
| Beside other garments | Take/upload photo | That garment's template |

Capture flow: rear camera via file input (`capture="environment"`), or file upload on desktop → preview thumbnails (multiple) → retake / crop / rotate / enhance / remove → upload (original kept) → processing indicator → **review screen**: original image beside extracted fields, uncertain fields highlighted with confidence, every value editable, "Not readable" option per field → **Confirm** copies values into the form (still unsaved) → the bill Save writes them.

Rules: never invent a value; empty or unclear stays empty and highlighted; Shirt values never go to Pant fields; if the classifier is unsure which garment a section is, the owner chooses.

If OCR is not installed or fails, the photo is still attached and the owner types values while looking at it.

## 4. Historical bill import

Triggered by "Scan existing cash bill". The form switches to **Import old bill** mode (clearly coloured banner) so it cannot be confused with a new order.

1. OCR suggests bill number, date, customer name, garments, qty, rates, amounts, subtotal, advance, balance, delivery date.
2. Owner verifies. Bill number and date are **kept as written**; no new number is consumed.
3. Duplicate checks: same `bill_no` already imported, same image SHA‑256, or same customer + date + total → stop and show the existing record.
4. Customer matching: by phone, then name; if unclear the owner picks or creates.
5. Linking a measurement sheet: matched first by the **same serial number** (paper slips and bill share it), then customer + date; if unclear the owner matches manually or leaves it unlinked.
6. Saved with `is_historical = 1`. An order is created with status chosen by the owner (default *Delivered*), so it never appears in the active queue by accident. Snapshots are created from the linked sheet if confirmed.

## 5. Orders and readiness

- Statuses: Received → In Progress → Ready → Delivered; Cancelled from any non-delivered state. Order shows *Partially ready* when some units are ready.
- Each garment unit has its own status and optional assigned staff.
- "Mark ready" on all units → order Ready → notification prepared (`ready`). Some units → `partial_ready` message listing ready garments.
- "Deliver" requires confirmation; shows outstanding balance prominently; **does not** mark payment complete. Option to record a payment in the same dialog (a separate payment row).
- Filters: pending (Received), active (Received + In Progress), ready, delivered, overdue (due date passed and not delivered).

## 6. Payments

Advance at bill save, additional payments any time, method from configurable list. Corrections by owner only: reversal with reason + audit, then a new entry. Payment history shown on bill, order and customer profile.

## 7. Notifications (WhatsApp click-to-chat)

1. Event occurs (bill saved, ready, partial ready, reminder due, payment pending, birthday).
2. Service builds message from a template (English/Telugu) and an `event_key`; if a notification with that key exists, it is reused, never duplicated.
3. UI shows "Send on WhatsApp" → opens `https://wa.me/<digits>?text=<urlencoded>` and records `opened`.
4. Owner may tap "Mark as sent" → `confirmed_sent`. Opening WhatsApp is never reported as delivered.

## 8. Bill search

Search by bill number, customer name, phone, customer ID. Result page for a bill shows **everything**: digital bill, original cash-bill photo, customer, garments with **exact snapshot measurements** per piece, stitching instructions, original measurement photos, payments, outstanding, order + garment status, notification history.

## 9. Backup and restore

- Backup: SQLite online backup API → consistent copy, plus all uploads, plus `manifest.json` (counts, SHA‑256 of every file, app + schema version) → one zip in the backup folder. Manual button + optional daily automatic backup on first start of the day.
- Restore (owner only): verify manifest and hashes → take a safety backup of current data → restore into a staging folder → open and integrity-check (`PRAGMA integrity_check`, row counts, files present) → swap in → audit event. Tested end-to-end in CI with fake data.

## 10. ~~Bulk upload of old book pages~~ — dropped by the owner on 2026-12-17

_Not planned. Kept below only as a record of the idea._

Goal: least possible typing. The owner uploads **all pages at once** (many photos in one go, from phone or computer).

1. **One upload screen, many files.** Select or drag dozens of photos at once; each is saved untouched (original kept) and queued. Upload never waits for OCR.
2. **Background processing**, page by page: straighten, find the red serial number, detect whether the page holds the cash bill, the PANT slip, the SHIRT slip, or both halves.
3. **Automatic grouping by red number.** Bill + PANT slip + SHIRT slip with the same number become one record automatically. Pages whose number cannot be read go to a short "match these" list.
4. **Review queue, not data entry.** Clearly read values are pre-filled; only unclear values are highlighted. The owner confirms a whole record with one tap, or fixes just the highlighted boxes. Nothing is saved without that confirmation.
5. **Duplicates skipped automatically** (same photo, or same red number already imported) and listed, never imported twice.
6. **Progress shown** as counts: uploaded, read, waiting for review, imported, needs matching.

Historical import rules from §4 still apply (original number and date kept; never a new active order by accident).

## 11. Quick bill (owner request, 2026-12-17)

For busy times, a bill can be saved with only: **red bill number, customer name, mobile number, number of dresses per garment** (and amount/advance if known). Measurements are **optional** — they stay on the paper slip, and a photo of the slip can be attached in one tap. The order is created as usual.

When the clothes are finished, the owner taps **Ready**. The app then shows two one-tap buttons for that customer:
- **Call** — opens the phone dialler with the customer's number (`tel:` link, free).
- **WhatsApp** — opens WhatsApp with a "your clothes are ready" message filled in (free).
- **SMS** — opens the phone's own SMS app with the same message filled in, sent from the phone's SIM (free, `sms:` link).

A fully automatic phone call (the app dialling and speaking by itself) needs a paid calling service, which the project rules exclude as mandatory. It can be added later behind the notification interface if the owner chooses a provider; until then, calling is one tap.

## 12. Measurements for each dress on a bill (2026-12-17)
- Bill page → Measurements → for each dress: **Add measurements** (type the quick line as written on the slip, or fill the boxes; the customer's saved measurements are filled in first) or **Use saved measurements**.
- The bill stores its own locked copy (snapshot). It never changes when the customer's measurements change later.
- "Also save these as the customer's latest measurements" (ticked by default) creates a new version of the customer's measurements; untick it for a one-off.
- Measurements can be changed until the order is delivered. The earlier copy is kept and the change is in the audit log. Cancelled bills cannot be measured.
- **Print Pant / Shirt slips** prints both slips with the bill number as the red serial, as on the paper slips.
