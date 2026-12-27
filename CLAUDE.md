# Working on Snap & Switch

Prototype: photo of a printed business card → editable, print-ready reorder file. Built in public over 14 days; see the Progress table in README.md and update it when a stage lands.

## Architecture rules

- `snap/spec.py` CardSpec is the single source of truth. Readers (`snap/reader.py` on the website, Claude via MCP) produce a CardSpec; the renderer consumes it. Never edit a PDF directly.
- Reading runs inside our own function with open models. Keep it that way: no API key, no quota, and photos are not passed on (the page promises this).
- Print rules live in `snap/products.py`. Bleed and safe margin are provisional (`bleed_confirmed=False`) until checked against HelloPrint's published spec.
- One FastAPI app (`app.py`) serves the page, the API and later `/mcp`. It deploys to Vercel as one Python function.

## Constraints

- Budget is €0: Vercel Hobby and free libraries only.
- Don't use the free Gemini API quota in this app: Google's terms allow only paid services for apps offered to users in the EEA, Switzerland and the UK.
- Python 3.12 on Vercel (`.python-version`). The bundle is about 400 MB of Vercel's 500 MB Python limit, so check the size before adding a package; prefer wheels with no system libraries (`opencv-python-headless`, not `opencv-python`).
- Request bodies over 4.5 MB fail on Vercel; the browser shrinks photos before upload.
- Secrets live in Vercel environment variables, never in the repo. There are none yet.
- Not affiliated with HelloPrint: no HelloPrint logo or branding; prices are labelled as demo prices.

## Conventions

- `pytest` must pass before every push. Add a test with every stage.
- After changing detection, reading or matching, run `python -m evals.run --seeds 3` and compare with the table in README.md. Update the table when the numbers change.
- All cards in `evals/` and `tests/` are invented: `.example` domains and phone numbers that cannot exist.
- User-facing text: plain, sentence case, says what happens. Errors say what went wrong and how to fix it.
- The page design borrows from a print proof (crop marks, bleed line, CMYK strip). Process colours only where a press would put them.
