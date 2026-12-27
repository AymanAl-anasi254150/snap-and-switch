# Snap & Switch

Photograph a business card from any printer and get a clean, print-ready file you can update and order again.

A prototype built for an application to HelloPrint's AI Residency. Not affiliated with HelloPrint.

## Why

Reordering cards from a new printer usually means finding the original design files. Most people don't have them: the printer or designer who made the card does. Snap & Switch starts from what everyone does have, the card itself.

## How it works

```
photo ─▶ find and straighten the card ─▶ read text, fonts and colours ─▶ CardSpec
                                                                            │
                order link ◀─ price ◀─ print check ◀─ print-ready PDF ◀─────┘
```

- **Find the card** (`snap/detect.py`): several simple segmentations propose outlines, the most card-like one wins, and each side is then moved onto the sharpest straight edge in the full-size photo.
- **Read the text** (`snap/ocr.py`): PP-OCR, two small neural networks that run inside our own function. No API key, no quota, and the photo is never passed on.
- **Match the fonts** (`snap/look.py`): draw each line in every font we can print, blur the drawing as much as the photo is blurred, and keep the best fit. That gives font, weight, size and true ink colour in one go.
- **Label the lines** (`snap/roles.py`): patterns for contact details, and cross-references for the rest. `j.devries@korenaar.nl` says who the person is and what the company is called.
- **CardSpec** (`snap/spec.py`) is the single source of truth. Edits change the spec, never the PDF.
- **Two ways in**: the website, and a Claude connector (MCP) so a customer can reorder from inside a chat.
- **Print rules** (`snap/products.py`): 85 × 55 mm trim, bleed, safe zone, CMYK, 300 dpi minimum.

## How well it reads

Measured with `python -m evals.run --seeds 5`: eight invented cards, each "photographed" ten times by a simulation with tilt, blur, noise, shadows and uneven light. Seven of the eight use fonts the matcher knows, so **real cards will score lower**. Those are measured next.

| | Normal photos | Bad photos |
| --- | --- | --- |
| Letters right | 99.8% | 99.8% |
| Lines without a mistake | 98% | 98% |
| Right label (name, phone…) | 100% | 100% |
| Bold or not | 99.6% | 98% |
| Position error, median | 0.05 mm | 0.08 mm |
| Size error, median | 0.7% | 1.0% |

Known gap: the reader turns the Turkish "ı" into "i".

## Progress

| Day | Stage | Status |
| --- | --- | --- |
| 1 | Upload page, API, tests | Done |
| 2 | Find and straighten the card in the photo | Done, tested on generated photos |
| 3 | Read the card: text, labels, fonts, sizes and colours | Done, tested on generated photos |
| 4 | Render a print-ready PDF | |
| 5 | Logo to vector | |
| 6 | "What changed?" edits | |
| 7 | Print check and price | |
| 8 | Claude connector (MCP) | |
| 9 | Card preview and PDF link in the chat | |
| 10 | Measure accuracy on real cards | |
| 11 | Fix the worst failures | |
| 12 | Polish | |

## Stack

Everything runs on free tiers.

- **FastAPI** on **Vercel**: the website, the API and (later) the MCP endpoint in one Python function.
- **RapidOCR** with the PP-OCR models on **ONNX Runtime** to read text; **OpenCV** to find, straighten and measure; **Pillow** to draw. Coming: **vtracer** for logos, **ReportLab** for the PDF.
- 24 free font families to match and print with (`snap/fontfiles/`, licence in each folder).
- **Archivo** typeface, self-hosted (SIL Open Font License).

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app:app --reload   # http://127.0.0.1:8000
pytest
python -m evals.run -v     # score the reader, line by line
```

## Notes

- Prices shown will come from a mock of HelloPrint's Connect API (same endpoints and fields as the public reference) until a partner key is available.
- Test cards are from businesses, not private people, because the demo is public.
- Built by Ayman Al-anasi with Claude as coding partner.
