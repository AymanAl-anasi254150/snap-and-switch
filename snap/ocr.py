"""Read the text on a straightened card.

The reader is PP-OCR, a pair of small neural networks run through RapidOCR.
It runs inside our own server: no API key, no daily quota, and the photo is
never sent to another company.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

MIN_SCORE = 0.5  # below this the "text" is usually a logo or an icon
GOOD_SCORE = 0.85  # an upright card averages well above this


@dataclass
class RawLine:
    text: str
    score: float
    box: tuple[float, float, float, float]  # left, top, right, bottom in pixels


@lru_cache(maxsize=1)
def _engine():
    # Imported on first use so the home page doesn't wait for it.
    from rapidocr import RapidOCR

    engine = RapidOCR(
        params={
            "Global.log_level": "error",
            "Global.use_cls": False,  # we turn the whole card instead of single lines
            "Global.max_side_len": 2000,
            "Det.limit_type": "max",
            "Det.limit_side_len": 1088,  # finding text works on a smaller copy, reading does not
        }
    )
    _latin_only(engine._load_rec_model())
    return engine


def _latin_only(recogniser) -> None:
    """Stop the network from answering with letters our cards don't use.

    It knows 18,000 characters, most of them Chinese. Given an icon or a rare
    letter it may pick one of those, so we let it choose from Latin script only.
    """
    characters = recogniser.postprocess_op.character
    latin = np.array([i == 0 or _is_latin(c) for i, c in enumerate(characters)])  # 0 is "no letter here"
    session = recogniser.session

    def infer_argmax(batch: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        scores = np.where(latin, session(batch), 0)
        return scores.argmax(axis=-1), scores.max(axis=-1)

    session.infer_argmax = infer_argmax


def _is_latin(char: str) -> bool:
    if len(char) != 1:
        return False
    code = ord(char)
    return 0x20 <= code <= 0x7E or 0xC0 <= code <= 0x17F or char in "€£§©®™°•·–—‘’“”«»½¼²³&"


def read_lines(card: Image.Image) -> tuple[Image.Image, list[RawLine]]:
    """Return the card the right way up, and its text lines."""
    lines = _run(card)
    best = (_quality(lines), card, lines)
    if best[0] >= GOOD_SCORE and not _sideways(lines):
        return card, lines

    # Hard to read as it is: the photo may be sideways or upside down.
    turns = (90, 270, 180) if _sideways(lines) else (180, 90, 270)
    for degrees in turns:
        turned = card.rotate(degrees, expand=True)
        lines = _run(turned)
        quality = 0.0 if _sideways(lines) else _quality(lines)
        if quality > best[0] or _sideways(best[2]):
            best = (quality, turned, lines)
        if quality >= GOOD_SCORE:
            break
    return best[1], best[2]


def _run(card: Image.Image) -> list[RawLine]:
    result = _engine()(np.asarray(card)[..., ::-1].copy())
    if result.boxes is None:
        return []
    lines = []
    for quad, text, score in zip(result.boxes, result.txts, result.scores):
        text = " ".join(text.split())
        if text and score >= MIN_SCORE:
            (x0, y0), (x1, y1) = np.min(quad, axis=0), np.max(quad, axis=0)
            lines.append(RawLine(text, float(score), (float(x0), float(y0), float(x1), float(y1))))
    return lines


def _quality(lines: list[RawLine]) -> float:
    letters = sum(len(line.text) for line in lines)
    return sum(line.score * len(line.text) for line in lines) / letters if letters else 0.0


def _sideways(lines: list[RawLine]) -> bool:
    """True when most lines are taller than they are wide."""
    long = [line for line in lines if len(line.text) > 3]
    tall = [ln for ln in long if (ln.box[3] - ln.box[1]) > 1.5 * (ln.box[2] - ln.box[0])]
    return len(tall) > len(long) / 2
