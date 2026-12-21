# Working on Snap & Switch

Prototype: photo of a printed business card → editable, print-ready reorder file. Built in public over 14 days; see the Progress table in README.md and update it when a stage lands.

## Architecture rules

- `snap/spec.py` CardSpec is the single source of truth. Readers (vision model on the website, Claude via MCP) produce a CardSpec; the renderer consumes it. Never edit a PDF directly.
- Print rules live in `snap/products.py`. Bleed and safe margin are provisional (`bleed_confirmed=False`) until checked against HelloPrint's published spec.
- One FastAPI app (`app.py`) serves the page, the API and later `/mcp`. It deploys to Vercel as one Python function.

## Constraints

- Budget is €0: Vercel Hobby, Gemini free tier, free libraries only. Free AI quota is small, so cache results and keep example cards that work without the model.
- Python 3.12 on Vercel (`.python-version`). Keep the bundle well under Vercel's 500 MB Python limit; prefer wheels with no system libraries (`opencv-python-headless`, not `opencv-python`).
- Request bodies over 4.5 MB fail on Vercel; the browser shrinks photos before upload.
- Secrets (`GEMINI_API_KEY`) live in Vercel environment variables, never in the repo.
- Not affiliated with HelloPrint: no HelloPrint logo or branding; prices are labelled as demo prices.

## Conventions

- `pytest` must pass before every push. Add a test with every stage.
- User-facing text: plain, sentence case, says what happens. Errors say what went wrong and how to fix it.
- The page design borrows from a print proof (crop marks, bleed line, CMYK strip). Process colours only where a press would put them.
