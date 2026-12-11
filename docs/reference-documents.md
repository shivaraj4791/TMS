# Reference documents — findings

Received 2026-12-11 from the owner: one **blank cash bill** page and one **filled
measurement slip** page. The owner confirmed that shop name, address and phone
numbers are real and correct, and that the **measurement values are examples only**
(they must not be used as data, fixtures or defaults).

The images are kept outside Git (`references/` is git-ignored; the repository is public).

## 1. Paper bill book structure

Each page of the carbon bill book has **two parts sharing one pre-printed red serial number**:

```
┌──────────── PANT slip ─────────┐┊┌──────────── SHIRT slip ────────┐   top half
│ PANT:  47327 (red serial)       │┊│ SHIRT: 47327 (red serial)       │   (kept by shop)
│ ~7 ruled lines (handwritten)    │┊│ ~7 ruled lines (handwritten)    │
│ Date: ……                        │┊│ Date: ……                        │
└─────────────────────────────────┘┊└─────────────────────────────────┘
- - - - - - - - perforation - - - - - - - - - - - - - - - - - - - - - - -
┌──────────────────────── CASH BILL (customer copy) ───────────────────┐   bottom half
```

Design consequence: **the measurement slips and the cash bill are linked by the same
serial number.** Historical import matches a measurement sheet to its bill by this number
first; manual matching is only needed when the number is unreadable or missing.

## 2. Cash bill — printed fields (exact text)

| Area | Printed content |
|---|---|
| Top left | `Prop : Markandeya` |
| Top centre | `CASH BILL` (rounded box) |
| Top right | `Ph : 7093044897, 7013918953` |
| Logo | Circular badge with script "M", ribbon "Slimfit" |
| Title | `MARKANDEYA` (large serif) / `TAILORS` (boxed) |
| Address | `# 3-16-189/24/A5/1, Akshara Colony, Peddammagadda, Hanamkonda.` |
| Number | `No.` + red pre-printed 5-digit serial (example page: 47327) |
| Date | `Date……` (right) |
| Customer | `Sree……` (customer name; **no phone field on paper**) |
| Tagline | `We make a latest fashions` |
| Items | Pre-printed garment list, right-aligned: Pant, Shirt, Jeans, Safari, Suit, Lalachi, West Coat, Sherwani |
| Amount | `AMOUNT` column split into two sub-columns (rupees · paise) |
| Totals | `Total`, `Advance`, `Balance` |
| Footer 1 | `Shop Timings : 10.00 AM to 8.00 PM  SUNDAY HOLIDAY - Delivery Date……8-00 pm` |
| Footer 2 (Telugu) | `నోట్: 30 రోజుల లోపు డెలివరీ తీసుకోనిచో బట్టలకు మా బాధ్యత ఉండదు.` (Note: if delivery is not taken within 30 days, we are not responsible for the clothes.) |
| Bottom | `Thank you !` (left), `Signature` (right) |

The paper bill has **no quantity or rate columns** — one amount per garment line.
The digital bill adds quantity and rate (the owner asked for them) while the printed
digital bill keeps the original look; quantity is shown beside the garment name.

### New settings this adds (all editable)
- `bill.tagline` = "We make a latest fashions"
- `bill.terms_te` = the Telugu 30-day note above; `bill.terms_en` (owner to provide or leave empty)
- `bill.uncollected_days` = 30 (used for a reminder/overdue-collection flag; no automatic action)
- `shop.delivery_time_default` = "8:00 PM" (printed after the delivery date)
- `shop.logo` = uploaded logo image (owner may supply a clean scan; otherwise a text badge "M · Slimfit")
- `bill.number_start` — paper books are around **47327**, so the first digital number must be set by the owner above the highest paper number in use, to avoid collisions.
- `bill.number_format` — plain 5+ digit number by default, like the paper books.

### Visual identity
- One ink colour: cyan-leaning blue on white; serial numbers in red.
- Sampled from the photo (dim light): ≈ `#2A6890`. Proposed screen/print primary, brighter as printed: `#1F7FC1`, with a dark variant `#17608F` for text and a pale tint `#E8F3FA` for panels; serial red ≈ `#C0392B`. Final values tuned by eye in Phase 1 against the paper.
- Typography: serif display for the shop name (to echo "MARKANDEYA"), clean sans for everything else; Noto Sans Telugu for Telugu.

## 3. Measurement slips — how they are written

Observed on the example page (values are examples only):

- **PANT slip:** values written as a **dash-separated sequence without labels**, over two lines, e.g. `a - b¼ - c½ - (d)` / `e½ - f½ - g½`. One value is circled.
- **SHIRT slip:** a **comma-separated sequence without labels**, about 14–15 values over three lines; one value has a letter suffix (`…½c`); one value is struck through and rewritten.
- Garment-type note written next to the serial on the Shirt slip (e.g. "(lalchi)") with a circled count.
- Free-text design notes in **English and Telugu**: e.g. "shirt colar …", "shirt cups …" (cuffs), "pocket" with a small drawing, and notes in the margin ("for both … this", "(same model)").
- A circled number near the bottom of both slips (meaning unknown).
- Fractions are handwritten stacked (¼, ½, ¾); digits sometimes overwrite each other.

### Design consequences
1. **Measurements are positional.** The order of values on the slip is the meaning. Templates are therefore **ordered field lists**; the owner names each position in Settings (e.g. position 1 = …). Until named, fields display as "Pant 1, Pant 2 …" — no names are invented.
2. Circled numbers are piece counts (owner answer, §4) and go to quantity; other markers such as a letter suffix (`c`) are kept in a `marker` field so they are not lost.
3. Entry screen offers a **quick sequence entry box** (type `38-36¼-41½…` exactly as on paper) that is split into the ordered fields, plus the normal per-field form. Both produce the same stored values.
4. Free-text notes (English/Telugu) and **drawings** are kept as text notes plus the original photo; OCR will not try to interpret drawings.
5. Lalachi, Safari, Suit etc. appear to be written on the Shirt/Pant slips with a garment note; whether each needs its own position list is an owner question.
6. Struck-through values: OCR must flag the whole field as uncertain.

## 4. Owner answers (2026-12-11)

- **Circled numbers = number of pieces** (how many shirts / pants). In the app they map to the garment **quantity**; OCR suggests the circled number as quantity and it is confirmed like any other value.
- **Safari, Suit, Lalachi (and similar) are written on the same SHIRT / PANT slips**, with the garment name noted beside the serial (e.g. "(lalchi)"). So these garments reuse the Shirt slip positions (upper garment) and/or Pant slip positions (lower garment); each garment type is configured in Settings with which slip section(s) it uses.
- **The red serial number identifies the customer's order** on both the slips and the bill. The digital bill number plays the same role and is printed on the digital bill and the printable measurement slips.

## 5. Still open

1. Meaning of each position on the PANT slip and the SHIRT slip (until named, shown as "Pant 1…", "Shirt 1…").
2. Meaning of the `c` suffix after a Shirt value.
3. Highest paper bill number currently in use (to set `bill.number_start`).
4. An English version of the 30-day note, if wanted.

## (Original questions)

1. What does each position mean on the PANT slip, and on the SHIRT slip (in order)?
2. What do the **circled numbers** mean (the circled value in the Pant line, the circled count beside the garment, the circled number at the bottom)?
3. What does the `c` suffix after a Shirt value mean?
4. Do Safari, Suit, Lalachi, West Coat, Sherwani and Jeans use the same Shirt/Pant positions, or different ones?
5. Highest paper bill number currently in use (to set the first digital number).
6. An English version of the 30-day note, if wanted on the digital bill.
