# Snap & Switch

Photograph a business card from any printer and get a clean, print-ready file you can update and order again.

A prototype built for an application to HelloPrint's AI Residency. Not affiliated with HelloPrint.

## Why

Reordering cards from a new printer usually means finding the original design files. Most people don't have them: the printer or designer who made the card does. Snap & Switch starts from what everyone does have, the card itself.

## How it works

```
photo ─▶ find and straighten the card ─▶ read it (vision model) ─▶ CardSpec
                                                                      │
          order link ◀─ price ◀─ print check ◀─ print-ready PDF ◀─────┘
```

- **CardSpec** (`snap/spec.py`) is the single source of truth: every text line with its role, position, size, colour and font style, plus the logo and background. Edits change the spec, never the PDF.
- **Two ways in**: the website, and a Claude connector (MCP) so a customer can reorder from inside a chat.
- **Print rules** (`snap/products.py`): 85 × 55 mm trim, bleed, safe zone, CMYK, 300 dpi minimum.

## Progress

| Day | Stage | Status |
| --- | --- | --- |
| 1 | Upload page, API, tests | Done |
| 2 | Find and straighten the card in the photo | Done, tested on generated photos; real cards next |
| 3 | Read the card with a vision model | |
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
- **Pillow** for photo handling. **OpenCV** to find and straighten the card. Coming: a **Gemini** vision model to read it, **vtracer** for logos, **ReportLab** for the PDF.
- **Archivo** typeface, self-hosted (SIL Open Font License).

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app:app --reload   # http://127.0.0.1:8000
pytest
```

## Notes

- Prices shown will come from a mock of HelloPrint's Connect API (same endpoints and fields as the public reference) until a partner key is available.
- Test cards are from businesses, not private people, because the demo is public.
- Built by Ayman Al-anasi with Claude as coding partner.
