"""Snap & Switch web app and API.

Vercel finds `app` here and runs it as one Python function. Locally:
    uvicorn app:app --reload
"""

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from snap import __version__
from snap.detect import find_card, straighten
from snap.images import PhotoError, load_photo, to_data_url
from snap.products import PRODUCTS
from snap.reader import read_card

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
    """Liveness check."""
    return {"status": "ok", "version": __version__}


@app.get("/api/products")
def products() -> list[dict]:
    """Print specs the front end uses to draw trim, bleed and safe-zone guides."""
    return [
        {**p.model_dump(), "file_size_mm": p.file_size_mm}
        for p in PRODUCTS.values()
    ]


@app.post("/api/photo")
def receive_photo(photo: UploadFile = File(...)) -> dict:
    """Find the card in a photo, straighten it and read it.

    `card` is a CardSpec (see snap/spec.py). When no card is found, `card_found`
    is false, `card` is null and the preview is the whole photo. Nothing is stored.
    """
    data = photo.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="This photo is over 4 MB. Try again; the page should shrink it before uploading.",
        )
    try:
        img = load_photo(data)
    except PhotoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    found = find_card(img)
    spec = None
    if found:
        img, spec = read_card(straighten(img, found.corners))
    return {
        "card_found": found is not None,
        "corners": found.corners.round(4).tolist() if found else None,
        "score": found.score if found else None,
        "card": spec.model_dump() if spec else None,
        "preview": to_data_url(img, max_side=1200),
    }


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
