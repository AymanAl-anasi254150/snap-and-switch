"""Snap & Switch web app and API.

Vercel finds `app` here and runs it as one Python function. Locally:
    uvicorn app:app --reload
"""

import os
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from snap import __version__
from snap.images import PhotoError, load_photo, to_data_url
from snap.products import PRODUCTS

STATIC_DIR = Path(__file__).parent / "static"

# Vercel rejects request bodies over 4.5 MB. The browser shrinks photos to well
# under this before uploading, so hitting the limit means the shrink step failed.
MAX_UPLOAD_BYTES = 4 * 1024 * 1024

app = FastAPI(
    title="Snap & Switch",
    version=__version__,
    description="Rebuild a printed business card from one photo as a print-ready file.",
)


@app.get("/api/health")
def health() -> dict:
    """Liveness check. Also reports whether the AI key is set, without revealing it."""
    return {
        "status": "ok",
        "version": __version__,
        "ai_key_configured": bool(os.environ.get("GEMINI_API_KEY")),
    }


@app.get("/api/products")
def products() -> list[dict]:
    """Print specs the front end uses to draw trim, bleed and safe-zone guides."""
    return [
        {**p.model_dump(), "file_size_mm": p.file_size_mm}
        for p in PRODUCTS.values()
    ]


@app.post("/api/photo")
async def receive_photo(photo: UploadFile = File(...)) -> dict:
    """Accept a card photo and return a normalised preview.

    Later stages hook in here: find and straighten the card, read it, rebuild it.
    """
    data = await photo.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="This photo is over 4 MB. Try again; the page should shrink it before uploading.",
        )
    try:
        img = load_photo(data)
    except PhotoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "width": img.width,
        "height": img.height,
        "preview": to_data_url(img),
        "status": "received",
    }


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
