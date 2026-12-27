"""Detection tests on generated photos with known corners.

They check the geometry. Real photos are the real test and are added later.
"""

import cv2
import numpy as np
import pytest
from PIL import Image

from snap.detect import find_card, straighten

SCENES = {
    "white card, dark table": ((250, 250, 248), (70, 55, 45), 0),
    "dark card, light table": ((25, 32, 60), (215, 205, 190), 0),
    "white card, light table": ((250, 250, 248), (200, 196, 190), 0),
    "rounded corners": ((245, 240, 225), (90, 100, 95), 45),
    "red card, wood": ((190, 30, 40), (150, 110, 75), 0),
}
QUADS = {
    "straight": [[400, 300], [1600, 300], [1600, 1076], [400, 1076]],
    "tilted": [[420, 420], [1560, 220], [1690, 960], [540, 1170]],
    "perspective": [[560, 330], [1480, 350], [1680, 1090], [350, 1060]],
    "portrait": [[700, 120], [1300, 130], [1310, 1060], [690, 1050]],
}


def make_photo(card_rgb, table_rgb, radius, quad, seed=0):
    portrait = quad is QUADS["portrait"]
    cw, ch = (550, 850) if portrait else (850, 550)
    ink = (20, 20, 20) if sum(card_rgb) > 380 else (240, 240, 240)
    card = np.full((ch, cw, 3), card_rgb, np.uint8)
    cv2.circle(card, (110, 110), 55, (0, 120, 190), -1)
    cv2.putText(card, "Jansen", (60, 300), cv2.FONT_HERSHEY_SIMPLEX, 2, ink, 5)
    cv2.putText(card, "010 123 45 67", (60, 400), cv2.FONT_HERSHEY_SIMPLEX, 1.3, ink, 3)
    alpha = np.zeros((ch, cw), np.uint8)
    cv2.rectangle(alpha, (radius, 0), (cw - 1 - radius, ch - 1), 255, -1)
    cv2.rectangle(alpha, (0, radius), (cw - 1, ch - 1 - radius), 255, -1)
    for x in (radius, cw - 1 - radius):
        for y in (radius, ch - 1 - radius):
            cv2.circle(alpha, (x, y), radius, 255, -1)

    w, h = 2000, 1400
    rng = np.random.default_rng(seed)
    table = np.full((h, w, 3), table_rgb, np.float32)
    table += cv2.GaussianBlur(rng.normal(0, 60, (h, w, 1)).astype(np.float32), (0, 0), 6)[..., None]
    m = cv2.getPerspectiveTransform(np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]]), np.float32(quad))
    a = cv2.warpPerspective(alpha, m, (w, h))[..., None] / 255.0
    photo = table * (1 - a) + cv2.warpPerspective(card, m, (w, h)) * a
    photo *= np.linspace(1.05, 0.72, w)[None, :, None]  # uneven light
    photo += rng.normal(0, 4, photo.shape)
    return Image.fromarray(np.clip(photo, 0, 255).astype(np.uint8))


@pytest.mark.parametrize("quad", QUADS)
@pytest.mark.parametrize("scene", SCENES)
def test_corners_are_found(scene, quad):
    img = make_photo(*SCENES[scene], QUADS[quad])
    found = find_card(img)
    assert found is not None
    error = np.linalg.norm(found.corners * [img.width, img.height] - QUADS[quad], axis=1).max()
    assert error < 16, f"worst corner is {error:.0f} px off"


def test_straightened_card_has_the_logo_in_place():
    img = make_photo(*SCENES["white card, dark table"], QUADS["perspective"])
    flat = straighten(img, find_card(img).corners)
    assert flat.size == (1700, 1100)
    r, g, b = flat.getpixel((220, 220))  # logo centre, at twice the source card's scale
    assert b > r + 60


def test_portrait_card_stays_portrait():
    img = make_photo(*SCENES["white card, dark table"], QUADS["portrait"])
    assert straighten(img, find_card(img).corners).size == (1100, 1700)


def test_empty_table_has_no_card():
    rng = np.random.default_rng(1)
    noise = np.clip(rng.normal(120, 6, (1000, 1500, 3)), 0, 255).astype(np.uint8)
    assert find_card(Image.fromarray(noise)) is None
