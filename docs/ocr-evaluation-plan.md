# OCR evaluation plan

Goal: choose a free, local OCR configuration based on **measured results on the
proprietor's real documents**, not assumptions. A free handwriting model is not
expected to read this handwriting perfectly; the system is designed so that
wrong readings are flagged and corrected by a person, never silently saved.

## 1. Data (kept local, never committed)

`ocr_eval/data/` (git-ignored):
- The two reference images, plus at least ~20 more measurement sheets and ~20 cash bills photographed in shop conditions (phone camera, normal lighting, some skew/shadow).
- `labels/*.json` — ground truth typed by hand: document type, each field's exact text as written, and the Shirt/Pant section each value belongs to.
- Customer names/phones in labels may be replaced with placeholders; measurement values must be exact.

## 2. Candidates

| Stage | Candidate(s) |
|---|---|
| Preprocessing | OpenCV: orientation (EXIF + text-angle), document contour + perspective warp, CLAHE contrast, denoise, adaptive threshold variants |
| Classification | Rules on printed keywords (e.g. "PANT", "SHIRT", shop header) via Tesseract/Paddle; fallback: ask the user |
| Printed text | Tesseract (eng), PaddleOCR recognition |
| Text detection | PaddleOCR detection model |
| Handwriting (numbers, fractions, short words) | PaddleOCR recognition; TrOCR (handwritten, base and large) on cropped value regions |
| Combined | Template-guided: locate printed labels → crop the value area beside each label → recognize handwriting in that crop only |

Template-guided extraction is expected to matter most, because the measurement
sheet is a fixed printed form: knowing *which label* a value sits beside is what
keeps Shirt and Pant values apart.

## 3. Metrics

Per configuration, on the labelled set:
1. **Document type accuracy.**
2. **Field accuracy** — exact match of normalized measurement value (`15½` = `15 1/2` = `15.5`). No tolerance: a wrong measurement is wrong.
3. **Character error rate** on names and free text.
4. **Routing accuracy** — values assigned to the correct garment section and field.
5. **Flagging quality** — of the wrong values, what share were marked uncertain (target: as close to 100% as possible); and how many correct values were flagged (review burden).
6. **Speed** on the shop's computer (CPU only), and memory use.
7. **Install footprint** on Windows (size, any compile step).

## 4. Procedure

1. Script `ocr_eval/run_eval.py` runs every configuration over the dataset and writes `ocr_eval/results/<date>.json` + a summary table.
2. Tune only preprocessing and confidence thresholds on a *tuning* split; report final numbers on a held-out split.
3. Record the chosen configuration, thresholds and results in `docs/ocr-evaluation-results.md` (numbers only, no customer data).
4. Default threshold rule: a field is auto-filled only above its threshold; below it, the value is shown as a *suggestion* highlighted for review; unreadable → empty + highlighted.

## 5. Decision rules

- Prefer the simplest configuration whose **flagging quality** is highest; accuracy without honest confidence is not acceptable.
- If handwriting accuracy is poor even after tuning, ship OCR for printed bill fields and document classification only, with measurement photos shown beside empty fields for fast manual entry. Revisit later with optional local fine-tuning of TrOCR on labelled sheets from this shop.
- Whatever is chosen stays behind the `OcrEngine` interface and is replaceable.

## 6. Status

Not started: reference images have not been supplied yet (see `reference-documents.md`). Runs in Phase 5.
