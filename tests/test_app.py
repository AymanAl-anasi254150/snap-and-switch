import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import MAX_UPLOAD_BYTES, app
from evals.cards import CARDS
from evals.synth import draw_card, take_photo
from snap.images import load_photo

client = TestClient(app)


def make_jpeg(size=(1600, 1000), colour=(240, 240, 235), exif_orientation=None) -> bytes:
    img = Image.new("RGB", size, colour)
    buf = io.BytesIO()
    if exif_orientation:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation  # Orientation tag
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def preview_size(response) -> tuple[int, int]:
    data = base64.b64decode(response.json()["preview"].partition("base64,")[2])
    return Image.open(io.BytesIO(data)).size


def upload(data: bytes, name="card.jpg", content_type="image/jpeg"):
    return client.post("/api/photo", files={"photo": (name, data, content_type)})


def test_health_reports_ok():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_home_page_is_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "Snap &amp; Switch" in r.text


def test_static_assets_are_served():
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_products_include_standard_card_with_bleed():
    cards = {p["id"]: p for p in client.get("/api/products").json()}
    card = cards["business-card-85x55"]
    assert card["trim_mm"] == [85.0, 55.0]
    assert card["file_size_mm"] == [91.0, 61.0]


def test_photo_upload_returns_preview():
    r = upload(make_jpeg())
    assert r.status_code == 200
    assert preview_size(r) == (1200, 750)


def test_large_photo_is_scaled_down():
    r = upload(make_jpeg(size=(4000, 3000)))
    assert r.status_code == 200
    assert max(load_photo(make_jpeg(size=(4000, 3000))).size) == 2400


def test_exif_rotation_is_applied():
    # Orientation 6 means "rotate 90° clockwise to display": a landscape
    # sensor image becomes a portrait photo.
    r = upload(make_jpeg(size=(1600, 1000), exif_orientation=6))
    assert r.status_code == 200
    assert preview_size(r) == (750, 1200)


def test_png_with_transparency_is_accepted():
    img = Image.new("RGBA", (1200, 800), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = upload(buf.getvalue(), name="card.png", content_type="image/png")
    assert r.status_code == 200


@pytest.mark.parametrize(
    "data, expected_text",
    [
        (b"", "empty"),
        (b"this is not an image", "isn't a photo"),
    ],
)
def test_unreadable_files_get_a_clear_message(data, expected_text):
    r = upload(data)
    assert r.status_code == 400
    assert expected_text in r.json()["detail"]


def test_tiny_photo_is_refused():
    r = upload(make_jpeg(size=(400, 250)))
    assert r.status_code == 400
    assert "too small" in r.json()["detail"]


def test_oversized_upload_is_refused():
    r = upload(b"\xff" * (MAX_UPLOAD_BYTES + 10))
    assert r.status_code == 413


def test_a_card_is_found_and_read():
    card = next(c for c in CARDS if c.id == "dentist")
    photo, _ = take_photo(draw_card(card)[0], card.table, seed=0)
    buf = io.BytesIO()
    photo.save(buf, format="JPEG", quality=90)
    body = upload(buf.getvalue()).json()
    lines = {line["role"]: line["text"] for line in body["card"]["front"]["lines"]}
    assert lines["email"] == "info@lindehof.example"
    assert lines["phone"] == "070 012 33 44"


def test_card_in_photo_is_found_and_straightened():
    img = Image.new("RGB", (1600, 1200), (60, 70, 80))
    img.paste((250, 250, 250), (300, 300, 1150, 850))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    body = upload(buf.getvalue()).json()
    assert body["card_found"] is True
    assert body["corners"][0] == pytest.approx([300 / 1600, 300 / 1200], abs=0.01)


def test_photo_without_a_card_says_so():
    body = upload(make_jpeg()).json()
    assert body["card_found"] is False
    assert body["corners"] is None
    assert body["card"] is None
