---
name: bill-measurement-ocr
description: How camera capture, image processing and OCR of cash bills and handwritten measurement sheets must work in TMS. Use when touching tms/services/ocr, the New Bill camera UI, historical import or OCR evaluation.
---

# Bill and measurement OCR

Read `docs/ocr-evaluation-plan.md` and `docs/workflows.md` §3–4 first.

## Non-negotiable rules
1. Never invent a measurement. Unreadable → empty + highlighted.
2. Never silently replace an unclear value; show it as a suggestion with its confidence.
3. Never mix Shirt and Pant values. Routing uses the target hint (Shirt/Pant camera) or the detected section; if unsure, ask the user.
4. Show the original image beside extracted fields; highlight uncertain fields; allow edits.
5. Nothing reaches business tables until the user confirms. OCR writes only to `ocr_extractions`.
6. Always preserve the original photo; crops/rotations/enhancements are separate derived files.
7. Everything runs locally and free. No paid API. Engines are optional dependencies; the app works without them (photo attach + manual entry).

## Pipeline (`tms/services/ocr/`)
| Step | Module |
|---|---|
| Validate file (type allow-list, size, magic bytes, decodes) | `image_preprocessor.py` |
| Orientation, boundary detection, perspective correction, contrast/denoise | `image_preprocessor.py` |
| Document type: cash bill / measurement sheet / unknown | `document_classifier.py` |
| Text detection + recognition | `paddle_engine.py`, `trocr_engine.py`, `printed_text_engine.py` (Tesseract) |
| Template-guided field extraction (label → value region) | `extraction_service.py` |
| Value parsing and validation | `validation_service.py` |

All engines implement `OcrEngine` in `interfaces.py`; tests use a `FakeOcrEngine` with scripted output.

## How the paper slips look (see docs/reference-documents.md)
- PANT and SHIRT boxes side by side, each with the red serial = bill number.
- Values are **unlabelled ordered sequences**: Pant separated by `-`, Shirt by `,`. Position = meaning; map by template position, never by guessing.
- Only a circled number **beside a garment name** (e.g. "Lalachi (1)") is suggested as quantity. Circled numbers **inside measurement entries** are preserved as the value with a `circled` marker (or a note) until verified. Letter suffixes (`15½c`) are kept in `marker`.
- Safari/Suit/Lalachi are written on the Shirt/Pant slips with a garment note beside the serial; route by that note plus the garment's configured slip sections.
- Struck-through/overwritten values → uncertain. Telugu/English notes and drawings → notes + original photo, not parsed as measurements.
- The example values on the reference photo are illustrations only: never use them as fixtures or defaults.

## Values
- Accept integers, decimals and fractions: `15`, `15.5`, `15 1/2`, `15½`, `15-1/2`. Normalize to a decimal **string**; keep the original text.
- Unit from the template/settings; never assume silently.
- Validation flags out-of-range values (ranges configurable per field), not auto-corrects them.

## Extraction result shape (stored in `fields_json`)
```json
{"field_key": "...", "section": "shirt|pant|bill", "value_text": "15½",
 "value_decimal": "15.5", "raw_text": "15½", "confidence": 0.62,
 "uncertain": true, "bbox": [x, y, w, h]}
```

## Historical bill import
Keep the printed bill number and date; never consume a new number; check duplicates by number, image SHA-256 and customer+date+total; ask for manual matching of bill ↔ sheet ↔ customer when unclear; save with `is_historical = 1`.

## Model choice
Decided only from measured results on the real reference documents (`docs/ocr-evaluation-results.md`). Do not assume a free handwriting model reads the proprietor's handwriting well. Evaluation data stays in git-ignored `ocr_eval/data/`.

## Tests
Use synthetic images (rendered text/handwriting fonts) with fake values; never real customer sheets in the repo. Required: upload/validate/save/preview, recognize via fake engine, Shirt/Pant routing, no save without confirmation, import preserves number/date, duplicate import detected.
