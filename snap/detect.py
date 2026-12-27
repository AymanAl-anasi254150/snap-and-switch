"""Find a business card in a photo and straighten it.

No single threshold works for every table and card colour, so several simple
segmentations each propose outlines and the most card-like outline wins. The
sides are then refitted as straight lines, which gives true corners even when
the card's corners are rounded.
"""

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

WORK_SIDE = 900  # px; detection runs on a small copy, warping on the full photo
CARD_RATIO = 85 / 55
OUT_LONG, OUT_SHORT = 1700, 1100  # 20 px per mm, about 508 dpi at print size
MIN_AREA, MAX_AREA = 0.06, 0.96  # share of the photo the card may cover
MIN_SCORE = 0.55


@dataclass
class Detection:
    corners: np.ndarray  # 4 x 2, clockwise from top-left, as fractions of the photo
    score: float


def find_card(img: Image.Image) -> Detection | None:
    """Return the card's corners, or None when nothing looks like a card."""
    rgb = np.asarray(img)
    h, w = rgb.shape[:2]
    scale = min(1.0, WORK_SIDE / max(h, w))
    small = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]

    best: tuple[float, np.ndarray] | None = None
    for mask in _masks(small):
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:6]:
            hull = cv2.convexHull(contour)
            if not MIN_AREA < cv2.contourArea(hull) / (sh * sw) < MAX_AREA:
                continue
            quad = _fit_quad(hull)
            if quad is None:
                continue
            score = _score(quad, hull, sw, sh)
            if best is None or score > best[0]:
                best = (score, quad)

    if best is None or best[0] < MIN_SCORE:
        return None
    return Detection(corners=_order(best[1]) / [sw, sh], score=round(float(best[0]), 3))


def straighten(img: Image.Image, corners: np.ndarray) -> Image.Image:
    """Warp the card to a flat rectangle, landscape or portrait as photographed."""
    src = np.asarray(corners, dtype=np.float32) * np.float32([img.width, img.height])
    width, height = _side_lengths(src)
    out_w, out_h = (OUT_LONG, OUT_SHORT) if width >= height else (OUT_SHORT, OUT_LONG)
    dst = np.float32([[0, 0], [out_w, 0], [out_w, out_h], [0, out_h]])
    matrix = cv2.getPerspectiveTransform(src.astype(np.float32), dst)
    flat = cv2.warpPerspective(
        np.asarray(img), matrix, (out_w, out_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return Image.fromarray(flat)


def _masks(rgb: np.ndarray):
    """Yield black-and-white guesses of where the card is."""
    lab = cv2.cvtColor(cv2.GaussianBlur(rgb, (5, 5), 0), cv2.COLOR_RGB2LAB)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))

    # Distance from the table's colour, sampled along the photo's border.
    m = max(4, min(rgb.shape[:2]) // 40)
    border = np.concatenate([a.reshape(-1, 3) for a in (lab[:m], lab[-m:], lab[:, :m], lab[:, -m:])])
    dist = np.linalg.norm(lab.astype(np.float32) - np.median(border, axis=0), axis=2)
    channels = [np.clip(dist * 2, 0, 255).astype(np.uint8), lab[..., 0], lab[..., 1], lab[..., 2]]
    for channel in channels:
        _, mask = cv2.threshold(channel, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        for m_ in (mask, cv2.bitwise_not(mask)):
            opened = cv2.morphologyEx(m_, cv2.MORPH_OPEN, kernel)
            yield cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel)

    # Outlines, for a card nearly the same colour as the table.
    for low, high in ((15, 45), (40, 120)):
        edges = cv2.Canny(lab[..., 0], low, high)
        yield cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)


def _fit_quad(hull: np.ndarray) -> np.ndarray | None:
    perimeter = cv2.arcLength(hull, True)
    for eps in (0.02, 0.03, 0.045, 0.06, 0.08):
        approx = cv2.approxPolyDP(hull, eps * perimeter, True)
        if len(approx) == 4:
            return _refit_sides(approx.reshape(4, 2).astype(np.float32), hull)
        if len(approx) < 4:
            return None
    return None


def _refit_sides(quad: np.ndarray, hull: np.ndarray) -> np.ndarray:
    """Fit a line to the middle of each side and intersect neighbours."""
    outline = _densify(hull.reshape(-1, 2).astype(np.float32))
    lines = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        length = float(np.linalg.norm(b - a))
        if length < 10:
            return quad
        d = (b - a) / length
        rel = outline - a
        along = rel @ d
        across = np.abs(rel[:, 0] * d[1] - rel[:, 1] * d[0])
        near = outline[(along > 0.15 * length) & (along < 0.85 * length) & (across < 0.05 * length)]
        if len(near) < 8:
            return quad
        vx, vy, x0, y0 = cv2.fitLine(near, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        lines.append((np.array([x0, y0]), np.array([vx, vy])))
    corners = []
    for i in range(4):
        (p, u), (q, v) = lines[i - 1], lines[i]
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) < 0.2:  # neighbouring sides nearly parallel: not a card
            return quad
        t = ((q - p)[0] * v[1] - (q - p)[1] * v[0]) / det
        corners.append(p + t * u)
    refined = np.float32(corners)
    moved = np.linalg.norm(refined - quad, axis=1).max()
    return refined if moved < 0.15 * cv2.arcLength(quad, True) / 4 else quad


def _densify(points: np.ndarray) -> np.ndarray:
    out = []
    for a, b in zip(points, np.roll(points, -1, axis=0)):
        n = max(1, int(np.linalg.norm(b - a)))
        out.append(a + (b - a) * np.linspace(0, 1, n, endpoint=False)[:, None])
    return np.concatenate(out).astype(np.float32)


def _score(quad: np.ndarray, hull: np.ndarray, w: int, h: int) -> float:
    """0 to 1: how much this outline looks like a whole business card."""
    if not cv2.isContourConvex(quad.astype(np.int32).reshape(-1, 1, 2)):
        return 0.0
    if (quad < -3).any() or (quad[:, 0] > w + 3).any() or (quad[:, 1] > h + 3).any():
        return 0.0
    area = cv2.contourArea(quad)
    if area <= 0:
        return 0.0
    fill = min(cv2.contourArea(hull) / area, area / max(cv2.contourArea(hull), 1))
    a, b = _side_lengths(_order(quad))
    ratio = max(a, b) / max(min(a, b), 1)
    shape = max(0.0, 1 - abs(np.log(ratio / CARD_RATIO)) / 0.45)
    size = min(1.0, area / (w * h) / 0.2)
    on_edge = ((quad < 3) | (quad > np.array([w, h]) - 4)).any(axis=1).sum()
    return max(0.0, fill**4 * (0.6 * shape + 0.4 * size) - 0.15 * on_edge) if shape > 0 else 0.0


def _order(quad: np.ndarray) -> np.ndarray:
    """Clockwise, starting at the corner nearest the photo's top-left."""
    centre = quad.mean(axis=0)
    quad = quad[np.argsort(np.arctan2(quad[:, 1] - centre[1], quad[:, 0] - centre[0]))]
    return np.roll(quad, -int(np.argmin(quad.sum(axis=1))), axis=0)


def _side_lengths(q: np.ndarray) -> tuple[float, float]:
    n = np.linalg.norm
    return float(n(q[1] - q[0]) + n(q[2] - q[3])) / 2, float(n(q[3] - q[0]) + n(q[2] - q[1])) / 2
