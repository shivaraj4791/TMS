# Reference documents — status

Checked on 2026-12-11: the repository was empty and **no reference images were present**
(no `references/` folder, no image files anywhere in the repository).

Until the two originals are supplied, no bill or measurement-sheet field has been
invented. Everything below is a checklist to fill in from the real documents.

## To capture from the original cash bill

- [ ] Exact header text, brand mark ("Slimfit"), phone numbers, address, timings, holiday line
- [ ] Bill number position and format (numeric only? prefix? book/serial?)
- [ ] Date, customer name, phone, delivery date positions
- [ ] Item table columns (particulars, qty, rate, amount …) and number of rows
- [ ] Totals area (total, advance, balance) and any terms/footer text
- [ ] Colours: sample the blue(s) for the CSS theme tokens
- [ ] Paper size (for print layout)

## To capture from the measurement sheet

- [ ] PANT section: field labels in order, units, how fractions are written
- [ ] SHIRT section: field labels in order
- [ ] Any design/notes area, customer/bill number linkage on the sheet
- [ ] Whether other garments (Safari, Suit, Sherwani, …) reuse Shirt/Pant fields or have their own sheet
- [ ] Handwriting traits that matter for OCR (½ written as a glyph? digits crossed? ink colour?)

After review, these become: `measurement_template_fields` seed data, the print
templates, the OCR field aliases, and the theme colours. Place the files as
described in `references/README.md` (they stay out of Git because the repository is public).
