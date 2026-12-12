---
name: tailor-business-rules
description: Business rules for MARKANDEYA TAILORS billing, measurements, orders, payments, occasions and notifications. Use before changing any of these behaviours or their data.
---

# Tailor business rules

Source of truth for *what the shop needs*. If code disagrees with this file, the code is wrong (or ask the owner and update this file).

## Shop identity
- Shop details (name, proprietor, brand "Slimfit", phones, address, timings 10 AM–8 PM, Sunday holiday) are **settings**, editable in Settings & Backup. Never hardcode them in templates.
- Unknown details (rates, bill number start, units, staff roles) are settings left empty until the owner fills them. Never invent values.

## Printed bill (from the original)
Header: Prop : Markandeya · CASH BILL · phones · M/Slimfit badge · MARKANDEYA TAILORS · address. Fields: No. (red), Date, Sree (name), tagline "We make a latest fashions", printed garment list, AMOUNT (Rs | Ps), Total, Advance, Balance. Footer: timings, Sunday holiday, Delivery Date … 8-00 pm, Telugu 30-day note, Thank you!, Signature. All texts come from settings.

## Customers
- Fields: customer code (unique, generated), full name, mobile (TEXT), address, registration date, category, notes, optional birthday.
- Category (New, Regular, configurable others) is permanent on the customer. **Occasion is per bill** and is never stored as a category.
- Duplicate mobile numbers are detected and shown as a warning with the existing customer(s); the owner decides (families can share a phone).
- Search by name, phone, customer code, bill number.
- Customers are deactivated, never deleted once they have bills.

## Bills
- New Bill is the central screen. A bill has: number, date, customer, name/phone as on bill, occasion, expected delivery date, garments, measurements, stitching instructions, subtotal, discount, final, advance, balance.
- Occasions: Regular / No special occasion, Sankranti, Ugadi, Eid, Dussehra, Diwali, Christmas, Marriage, Other, plus custom ones (table).
- Garments: Pant, Shirt, Jeans, Safari, Suit, Lalachi, West Coat, Sherwani, custom. Each line: qty, rate (default from Settings, editable), amount = qty × rate, measurements, design instructions, notes.
- Multiple garments per bill; per-piece measurements when pieces differ.
- Money in integer paise. final = subtotal − discount; discount ≤ subtotal; outstanding = final − net payments.
- Bill numbers come from a DB sequence in a transaction; never reused; cancelled bills keep their number and stay visible as Cancelled.
- Save is atomic: bill + items + garment units + snapshots + order + advance payment + audit.

## Historical import
- Old paper bills keep their original number and date, are flagged historical, never consume a new number, never appear as a new active order by accident.
- Detect duplicates (same number, same image hash, same customer+date+total). Ask for manual matching when the bill–sheet–customer link is unclear.

## Measurements
- Templates per garment (Shirt, Pant, Jeans, Safari, Suit, Lalachi, West Coat, Sherwani) with custom fields; field lists come from the owner's measurement sheet. Keep the separate PANT and SHIRT sheet concept.
- Two record types: **customer profile** (versioned; latest + history) and **immutable snapshot** per billed garment (copied values). Updating a profile never changes any bill.
- Paper slips are unlabelled ordered sequences; templates are ordered positions the owner names. Bill number = slip number (the red serial identifies the customer's order). Only a circled number beside a garment name is a quantity; circled numbers inside measurements are preserved until verified. Safari/Suit/Lalachi etc. are separate garment types (own qty and instructions) inside the Shirt/Pant workflow. Position labels are generic (Pant 1, Shirt 1…) and renamed in Settings. First digital bill number is set at initial setup.
- Values keep the text as written (e.g. 15½) plus a normalized decimal string and unit.

## Orders
- Every saved bill has exactly one order. Statuses: Received, In Progress, Ready, Delivered, Cancelled (+ derived Partially ready).
- Each garment unit has its own status and optional assigned staff. All units ready → order may be Ready.
- Delivered does **not** mark payment complete.
- Filters: pending, active, ready, delivered, overdue.

## Payments
- Methods: Cash, UPI, configurable others. Advance, partial and additional payments.
- Append-only. Corrections = reversal with reason (owner only) + new entry + audit. Never delete.

## Notifications
- Free WhatsApp click-to-chat (`https://wa.me/<digits>?text=<urlencoded>`) using the customer's saved number.
- Kinds: bill saved, order confirmation, ready, partial ready, delivery reminder, pending payment, birthday.
- One notification per event key (no duplicates). Status ladder: Prepared → WhatsApp opened → Manually confirmed sent → Provider confirmed. Never report "opened" as delivered.
- No paid SMS/calls/APIs required.

## Reports
- Only real database data. Empty shop shows zeros, never sample numbers. Festival/marriage figures come from bill occasions.
