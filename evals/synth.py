"""Draw a card from its description, then take an imperfect photo of it."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

from evals.cards import Card, T
from snap.fonts import find_face

PX_MM = 30


@lru_cache(maxsize=256)
def _font(name: str, weight: int, italic: bool, px: int):
    if name.endswith(".ttf"):
        path = str(next((Path(__file__).parent / "fonts").rglob(name)))
    else:
        path = str(find_face(name, weight, italic).path)
    return ImageFont.truetype(path, px, layout_engine=ImageFont.Layout.BASIC)


def draw_card(card: Card) -> tuple[Image.Image, list[tuple[float, float, float, float]]]:
    """Return the flat artwork and each line's ink box in mm."""
    w, h = card.size_mm
    img = Image.new("RGB", (round(w * PX_MM), round(h * PX_MM)), card.paper)
    pen = ImageDraw.Draw(img)
    for kind, colour, *box in card.shapes:
        xy = [v * PX_MM for v in box]
        (pen.ellipse if kind == "circle" else pen.rectangle)(xy, fill=colour)
    return img, [_draw_line(img, line) for line in card.lines]


def _draw_line(img: Image.Image, line: T) -> tuple[float, float, float, float]:
    px = round(line.pt * 25.4 / 72 * PX_MM)
    font = _font(line.font, line.weight, line.italic, px)
    gap = line.spacing * px
    length = font.getlength(line.text) + gap * (len(line.text) - 1)
    x = line.x * PX_MM - {"left": 0, "center": length / 2, "right": length}[line.align]
    y = line.y * PX_MM
    layer = Image.new("L", img.size)
    pen = ImageDraw.Draw(layer)
    if gap:
        for i, char in enumerate(line.text):
            pen.text((x + font.getlength(line.text[:i]) + i * gap, y), char, font=font, fill=255, anchor="ls")
    else:
        pen.text((x, y), line.text, font=font, fill=255, anchor="ls")
    img.paste(ImageColor.getrgb(line.colour), mask=layer)
    return tuple(v / PX_MM for v in layer.getbbox())


def take_photo(
    art: Image.Image, table: tuple[int, int, int], seed: int, hard: bool = False
) -> tuple[Image.Image, np.ndarray]:
    """Lay the card on a table and photograph it by hand, in room light. Also return its true corners."""
    rng = np.random.default_rng(seed)
    w, h = (2000, 1500) if art.width >= art.height else (1500, 2000)
    share = rng.uniform(0.52, 0.72)
    cw = w * share
    ch = cw * art.height / art.width
    corners = np.float32([[-cw, -ch], [cw, -ch], [cw, ch], [-cw, ch]]) / 2
    angle = np.deg2rad(rng.uniform(-9, 9))
    turn = np.float32([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
    corners = corners @ turn + [w / 2 + rng.uniform(-60, 60), h / 2 + rng.uniform(-50, 50)]
    corners += rng.uniform(-0.03, 0.03, (4, 2)) * cw  # camera not held level

    src = np.float32([[0, 0], [art.width, 0], [art.width, art.height], [0, art.height]])
    m = cv2.getPerspectiveTransform(src, np.float32(corners))
    small = cv2.GaussianBlur(np.asarray(art), (0, 0), 1.0)
    laid = cv2.warpPerspective(small, m, (w, h), flags=cv2.INTER_AREA).astype(np.float32)
    alpha = cv2.warpPerspective(np.full(art.size[::-1], 255, np.uint8), m, (w, h)).astype(np.float32)[..., None] / 255
    grain = cv2.GaussianBlur(rng.normal(0, 70, (h, w)).astype(np.float32), (0, 0), 7)[..., None]
    shadow = cv2.GaussianBlur(np.roll(alpha[..., 0], (9, 7), (0, 1)), (0, 0), 12)[..., None]
    photo = (np.float32(table) + grain) * (1 - 0.35 * shadow) * (1 - alpha) + laid * alpha

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    direction = rng.uniform(0, 2 * np.pi)
    ramp = (np.cos(direction) * (xx / w - 0.5) + np.sin(direction) * (yy / h - 0.5))[..., None]
    light = 0.86 + ramp * (0.42 if hard else 0.24)
    warm = np.float32([1.0, rng.uniform(0.96, 1.0), rng.uniform(0.90, 1.0)])
    photo = photo * light * warm
    photo = cv2.GaussianBlur(photo, (0, 0), 1.7 if hard else 0.9)
    photo += rng.normal(0, 7 if hard else 3.5, photo.shape)
    image = Image.fromarray(np.clip(photo, 0, 255).astype(np.uint8))
    return _jpeg(image, 72 if hard else 88), corners


def _jpeg(img: Image.Image, quality: int) -> Image.Image:
    ok, data = cv2.imencode(".jpg", np.asarray(img)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality])
    assert ok
    return Image.fromarray(cv2.imdecode(data, cv2.IMREAD_COLOR)[..., ::-1].copy())
