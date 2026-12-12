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
- `bill.number_start` — set at initial setup to (last paper bill number + 1); e.g. 47328 only if 47327 is confirmed as the last paper bill.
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
2. Circled numbers and letter suffixes are kept as `marker` values on the field; only a circled number beside a garment name is suggested as quantity (owner decision, §4).
3. Entry screen offers a **quick sequence entry box** (type `38-36¼-41½…` exactly as on paper) that is split into the ordered fields, plus the normal per-field form. Both produce the same stored values.
4. Free-text notes (English/Telugu) and **drawings** are kept as text notes plus the original photo; OCR will not try to interpret drawings.
5. Lalachi, Safari, Suit etc. appear to be written on the Shirt/Pant slips with a garment note; whether each needs its own position list is an owner question.
6. Struck-through values: OCR must flag the whole field as uncertain.

## 4. Owner decisions (2026-12-12, supersedes the 2026-12-11 reading)

1. **The red number is the common order/bill reference.** A cash bill and its Shirt and Pant measurement slips must share the same number. In the app the bill number is printed on the digital bill and on every printable slip of that bill, and import links slips to bills by it.
2. **Circled numbers are not automatically quantities.** Only a circled number written **beside a garment name** (e.g. "Lalachi (1)") is suggested as that garment's quantity. Circled numbers **inside a measurement entry** are preserved exactly (value + `circled` marker, or as a note) until the owner verifies their meaning. Interpretation is a configurable setting, never hardcoded.
3. **Safari, Suit, Lalachi and other garments work inside the Shirt and Pant measurement workflow**, each as its own garment type with its own quantity and instructions. Which slip section(s) a garment uses (Shirt, Pant or both) is configured per garment type.
4. **Measurement meanings are not confirmed.** Fields use editable generic labels (Pant 1, Pant 2 …, Shirt 1, Shirt 2 …); the owner can rename them and change how many positions each slip has in Settings.
5. **The first digital bill number is set during initial setup.** 47327 is only the number on the example page, not a confirmed last number. If the owner confirms 47327 as the last paper bill, the setting is 47328. The sequence must never start at or below a number already used.

General rule: any uncertain business rule becomes a setting instead of a hardcoded assumption.

## 5. Still open

1. Meaning of each position on the PANT and SHIRT slips.
2. Meaning of circled numbers inside measurement entries, and of the `c` suffix.
3. Last paper bill number (entered at initial setup).
4. An English version of the 30-day note, if wanted.

## (Original questions)

1. What does each position mean on the PANT slip, and on the SHIRT slip (in order)?
2. What do the **circled numbers** mean (the circled value in the Pant line, the circled count beside the garment, the circled number at the bottom)?
3. What does the `c` suffix after a Shirt value mean?
4. Do Safari, Suit, Lalachi, West Coat, Sherwani and Jeans use the same Shirt/Pant positions, or different ones?
5. Highest paper bill number currently in use (to set the first digital number).
6. An English version of the 30-day note, if wanted on the digital bill.
