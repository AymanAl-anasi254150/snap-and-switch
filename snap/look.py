"""Measure how a line of text looks: font, size, weight, colour and spacing.

A network that reads text says nothing reliable about fonts. So we go the other
way round: draw the same words in every font we have, compare each drawing with
the photo and keep the best fit. The font that wins is one we can really print,
and its scale gives the size.
"""

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from snap.fonts import Face, faces

DRAW_PX = 80  # em size for candidate drawings
FIT_HEIGHT = 32  # px; photo and drawing are compared at this ink height
NATURAL = 0.035  # up to this much wider or narrower (log scale) counts as normal spacing
MAX_FAMILIES = 3  # few cards mix more fonts than this
ITALIC_COST = 0.025  # italic is rare on cards, so it has to fit clearly better than upright
SHORTLIST = 28  # fonts per line that get a second, closer look
DEFAULT_BLUR = 2.0  # card pixels, 20 of them per mm
BLURS = (0.8, 1.4, 2.0, 2.7, 3.5, 4.5)


@dataclass
class Ink:
    """The letters of one line, cut out of the photo."""

    text: str
    box: tuple[int, int, int, int]  # tight around the letters, in card pixels
    cover: np.ndarray  # 0 (paper) to 1 (ink), tight crop
    pixels: np.ndarray  # the same crop in colour
    paper: np.ndarray  # RGB around the letters
    colour: np.ndarray  # RGB of the letters


@dataclass
class Look:
    face: Face
    em_px: float  # font size in card pixels
    baseline_px: float
    spacing_em: float
    colour: np.ndarray
    fit: float  # 0 to 1


def cut_ink(card: np.ndarray, text: str, box: tuple[float, float, float, float]) -> Ink | None:
    """Separate letters from paper inside a text box."""
    h, w = card.shape[:2]
    x0, y0 = max(0, int(box[0])), max(0, int(box[1]))
    x1, y1 = min(w, int(np.ceil(box[2]))), min(h, int(np.ceil(box[3])))
    if x1 - x0 < 4 or y1 - y0 < 6:
        return None
    crop = cv2.GaussianBlur(card[y0:y1, x0:x1], (3, 3), 0).astype(np.float32)
    paper = np.median(crop.reshape(-1, 3), axis=0)
    diff = crop - paper
    strength = np.linalg.norm(diff, axis=2)
    top = np.percentile(strength, 98)
    if top < 18:  # nothing stands out from the paper
        return None
    towards = diff[strength > 0.8 * top].mean(axis=0)
    cover = np.clip(diff @ towards / float(towards @ towards), 0, 1)

    mask = _drop_strays((cover > 0.5).astype(np.uint8))
    ys, xs = np.nonzero(mask)
    if len(ys) < 12:
        return None
    t, b, l, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    return Ink(
        text=text,
        box=(x0 + int(l), y0 + int(t), x0 + int(r), y0 + int(b)),
        cover=cover[t:b, l:r],
        pixels=crop[t:b, l:r],
        paper=paper,
        colour=paper + towards,
    )


def _drop_strays(mask: np.ndarray) -> np.ndarray:
    """Remove specks, and bits of the lines above and below that stick into the box."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    height = mask.shape[0]
    for i in range(1, count):
        _, y, _, h, area = stats[i]
        at_edge = y == 0 or y + h == height
        if area < 5 or (at_edge and h < 0.3 * height):
            mask[labels == i] = 0
    return mask


def match_fonts(inks: list[Ink]) -> list[Look]:
    """Pick a font for every line, preferring few fonts for the whole card.

    May also correct `ink.text`, when the photo shows a space the reader missed.
    """
    if not inks:
        return []
    rough = [_rank(ink, faces(), DEFAULT_BLUR) for ink in inks]
    blur = _estimate_blur(inks, rough)
    common = [face for face, _ in Counter(c.face for ranked in rough for c in ranked[:3]).most_common(5)]
    options = []
    for ink, ranked in zip(inks, rough):
        shortlist = [c.face for c in ranked[:SHORTLIST]]
        if shortlist and _restore_spaces(ink, list(dict.fromkeys(shortlist[:3] + common)), blur):
            shortlist = [c.face for c in _rank(ink, faces(), blur)[:SHORTLIST]]
        options.append(_options(ink, shortlist, blur))

    families = _pick_families(inks, options)
    looks: list[Look | None] = [
        max((look for face, look in opts.items() if face.family in families), key=lambda c: c.fit, default=None)
        or max(opts.values(), key=lambda c: c.fit, default=None)
        for opts in options
    ]
    _agree_on_weight(looks, options)
    return [
        replace(look, colour=_ink_colour(ink, look, blur)) if look else _fallback(ink)
        for ink, look in zip(inks, looks)
    ]


def _pick_families(inks: list[Ink], options: list[dict[Face, Look]]) -> list[str]:
    best = [
        {name: max(look.fit for face, look in opts.items() if face.family == name) for name in {f.family for f in opts}}
        for opts in options
    ]
    # Digits look alike in many fonts, so lines with more letters have more say.
    letters = [min(sum(c.isalpha() for c in ink.text), 20) for ink in inks]
    weights = [(2 + n) ** 0.5 for n in letters]
    fit = lambda line, chosen: max((line[f] for f in chosen if f in line), default=0.0)  # noqa: E731

    chosen: list[str] = []
    names = sorted({name for line in best for name in line})
    while names and len(chosen) < MAX_FAMILIES:
        extra = max(names, key=lambda f: sum(w * fit(line, [*chosen, f]) for w, line in zip(weights, best)))
        # A second font must clearly improve at least one line, not just nudge several.
        gains = [(fit(line, [extra]) - fit(line, chosen)) * min(1, n / 7) for line, n in zip(best, letters)]
        if chosen and max(gains) < 0.05:
            break
        chosen.append(extra)
        names.remove(extra)
    return chosen


def _agree_on_weight(looks: list[Look | None], options: list[dict[Face, Look]]) -> None:
    """Light and regular, or upright and italic, can be hard to tell apart in one line.

    So lines of one size decide together, and a line only differs with good reason.
    """
    for i, look in enumerate(looks):
        if look is None:
            continue
        group = [
            j for j, other in enumerate(looks)
            if other and other.face.family == look.face.family and abs(np.log(other.em_px / look.em_px)) < 0.09
        ]
        votes = {
            face: sum(options[j][face].fit for j in group)
            for face in options[i] if face.family == look.face.family and all(face in options[j] for j in group)
        }
        if not votes:
            continue
        favourite = max(votes, key=votes.get)
        if look.fit - options[i][favourite].fit < 0.012:
            looks[i] = options[i][favourite]


@dataclass
class _Candidate:
    fit: float
    face: Face
    print: "_Print"
    stretch: float


@dataclass
class _Print:
    """A drawing after the same blur as the photo, cut out the same way."""

    cover: np.ndarray
    above: float  # reach above and below the baseline, in drawing pixels
    below: float


def _rank(ink: Ink, options: tuple[Face, ...] | list[Face], blur: float) -> list[_Candidate]:
    """Compare a line with each font at its normal letter spacing, best first."""
    height, width = ink.cover.shape
    photo = _to_fit_height(ink.cover)
    ranked = []
    for face in options:
        if not _has_letters(face, ink.text):
            continue
        shot = _photographed(face, ink.text, 0.0, blur, height)
        stretch = float(np.log((width / height) / (shot.cover.shape[1] / shot.cover.shape[0])))
        fit = _similarity(photo, shot.cover) - max(0.0, abs(stretch) - NATURAL) * 1.2 - ITALIC_COST * face.italic
        ranked.append(_Candidate(fit, face, shot, stretch))
    return sorted(ranked, key=lambda c: -c.fit)


def _options(ink: Ink, shortlist: list[Face], blur: float) -> dict[Face, Look]:
    """How each font on the shortlist would have to be set to give this line."""
    height, width = ink.cover.shape
    photo = _to_fit_height(ink.cover)
    looks = {}
    for rank, c in enumerate(_rank(ink, shortlist, blur)):
        natural = abs(c.stretch) <= NATURAL
        shape, fit, spacing, shot = c.print.cover.shape, c.fit, 0.0, c.print
        # Width is the longer measure, so it gives the more precise size when the spacing is normal.
        em = DRAW_PX * (width / shape[1] if natural else height / shape[0])
        if not natural and rank < 12 and len(ink.text) > 2:
            tracked = _tracked(ink, photo, c.face, shape, blur)
            if tracked and tracked[0] > fit:
                fit, spacing, shot = tracked
                em = DRAW_PX * height / shot.cover.shape[0]
        looks[c.face] = Look(c.face, em, ink.box[3] - shot.below * em / DRAW_PX, spacing, ink.colour, max(0.0, fit))
    return looks


def _tracked(ink: Ink, photo: np.ndarray, face: Face, shape: tuple[int, int], blur: float):
    """Try the same font with extra or less space between the letters."""
    height, width = ink.cover.shape
    extra = (width * shape[0] / height - shape[1]) / (len(ink.text) - 1)
    if not -0.05 * DRAW_PX <= extra <= 0.5 * DRAW_PX:
        return None
    shot = _photographed(face, ink.text, round(extra, 1), blur, height)
    # Spaced capitals are a normal design choice, spaced lowercase hardly ever is.
    penalty = (0.015 if ink.text.isupper() else 0.05) + ITALIC_COST * face.italic
    return _similarity(photo, shot.cover) - penalty, extra / DRAW_PX, shot


def _estimate_blur(inks: list[Ink], rough: list[list[_Candidate]]) -> float:
    """How soft the photo is: the blur at which our drawings look most like it.

    Without this, small text looks bolder and lighter than it was printed.
    """
    scores = {}
    for blur in BLURS:
        scores[blur] = np.mean([
            max(_similarity(_to_fit_height(ink.cover), _photographed(c.face, ink.text, 0.0, blur, ink.cover.shape[0]).cover)
                for c in ranked[:4])
            for ink, ranked in zip(inks, rough) if ranked
        ] or [0])
    return max(BLURS, key=lambda b: scores[b])


def _restore_spaces(ink: Ink, probes: list[Face], blur: float) -> bool:
    """Add spaces the reader missed, where the photo has a gap and the text doesn't."""
    height, width = ink.cover.shape
    em = height / 0.9
    empty = np.concatenate([[False], ink.cover.max(axis=0) < 0.3, [False]])
    edges = np.flatnonzero(np.diff(empty.astype(int)))
    gaps = [(a + b) / 2 / width for a, b in zip(edges[::2], edges[1::2]) if b - a > 0.13 * em]
    missing = len(gaps) - ink.text.count(" ")
    # A gap at every other letter means the text was set with wide spacing.
    if not 0 < missing <= min(8, 0.7 * (len(ink.text) - 1)):
        return False

    font, original = _font(probes[0]), ink.text
    fit = lambda text: max((c.fit for c in _rank(replace(ink, text=text), probes, blur)), default=0.0)  # noqa: E731
    text = original
    best = (fit(original) + 0.03, original)  # only change what was read for a clear improvement
    for _ in range(missing):
        full = font.getlength(text)
        starts = np.array([font.getlength(text[:i]) / full for i in range(len(text))])
        places = set()
        for gap in gaps:
            nearest = int(np.argmin(np.abs(starts - gap)))
            places.update(i for i in (nearest - 1, nearest, nearest + 1) if 0 < i < len(text))
        options = [text[:i] + " " + text[i:] for i in sorted(places) if text[i] != " " and text[i - 1] != " "]
        if not options:
            break
        # The fit only jumps once every space is in, so keep going and remember the best.
        fits = [fit(option) for option in options]
        text = options[int(np.argmax(fits))]
        best = max(best, (max(fits), text))
    ink.text = best[1]
    return ink.text != original


def _to_fit_height(cover: np.ndarray) -> np.ndarray:
    height, width = cover.shape
    return cv2.resize(cover, (max(8, round(width * FIT_HEIGHT / height)), FIT_HEIGHT), interpolation=cv2.INTER_AREA)


def _similarity(photo: np.ndarray, drawing: np.ndarray) -> float:
    small = cv2.resize(drawing, (photo.shape[1], photo.shape[0]), interpolation=cv2.INTER_AREA)
    a, b = photo - photo.mean(), small - small.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))


def _photographed(face: Face, text: str, extra: float, blur: float, height: int) -> _Print:
    """Draw text as it would look in the photo. `blur` is in card pixels, `height` the ink height there."""
    drawing, above, _ = _draw(face, text, extra)
    sigma = blur * drawing.shape[0] / height
    pad = int(3 * sigma) + 2
    soft = cv2.GaussianBlur(cv2.copyMakeBorder(drawing, pad, pad, pad, pad, cv2.BORDER_CONSTANT), (0, 0), sigma)
    some = soft[::3, ::3]  # a sample is plenty to know how dark the darkest parts are
    solid = soft > 0.5 * np.percentile(some[some > 0.05], 98)
    rows, cols = np.flatnonzero(solid.any(axis=1)), np.flatnonzero(solid.any(axis=0))
    t, b, l, r = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    baseline = above + pad
    return _Print(soft[t:b, l:r], baseline - t, b - baseline)


@lru_cache(maxsize=128)
def _font(face: Face) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(face.path), DRAW_PX, layout_engine=ImageFont.Layout.BASIC)


@lru_cache(maxsize=8192)
def _has_letter(face: Face, char: str) -> bool:
    font = _font(face)
    missing, mask = font.getmask("\uffff"), font.getmask(char)
    return mask.size != missing.size or bytes(mask) != bytes(missing)


def _has_letters(face: Face, text: str) -> bool:
    return all(_has_letter(face, c) for c in set(text) if ord(c) > 126)


@lru_cache(maxsize=2048)
def _draw(face: Face, text: str, extra: float = 0.0) -> tuple[np.ndarray, float, float]:
    """Draw text; return the ink map and how far it reaches above and below the baseline."""
    font = _font(face)
    if not extra:
        l, t, r, b = font.getbbox(text, anchor="ls")
        img = Image.new("L", (max(1, r - l), max(1, b - t)))
        ImageDraw.Draw(img).text((-l, -t), text, font=font, fill=255, anchor="ls")
    else:
        pad = DRAW_PX
        img = Image.new("L", (int(font.getlength(text) + abs(extra) * len(text)) + 2 * pad, 3 * DRAW_PX))
        pen = ImageDraw.Draw(img)
        for i, char in enumerate(text):
            if not char.isspace():
                pen.text((pad + font.getlength(text[:i]) + i * extra, 2 * DRAW_PX), char, font=font, fill=255, anchor="ls")
        l, t, r, b = img.getbbox() or (0, 0, 1, 1)
        img = img.crop((l, t, r, b))
        t, b = t - 2 * DRAW_PX, b - 2 * DRAW_PX
    return np.asarray(img, dtype=np.float32) / 255, float(-t), float(b)


def _ink_colour(ink: Ink, look: Look, blur: float) -> np.ndarray:
    """The colour that explains the photo best, given where the ink is and how soft the photo is.

    Reading it straight from the pixels would give a washed-out colour: in small
    text no pixel is all ink.
    """
    shot = _photographed(look.face, ink.text, round(look.spacing_em * DRAW_PX, 1), blur, ink.cover.shape[0])
    cover = cv2.resize(shot.cover, ink.cover.shape[::-1], interpolation=cv2.INTER_AREA)[..., None]
    fitted = ink.paper + (cover * (ink.pixels - ink.paper)).sum(axis=(0, 1)) / float((cover**2).sum() + 1e-6)
    return np.clip(fitted, 0, 255)


def _fallback(ink: Ink) -> Look:
    """No font has all these letters: keep the size right and use a neutral font."""
    height = ink.box[3] - ink.box[1]
    return Look(faces()[0], height / 0.95, ink.box[3] - 0.2 * height, 0.0, ink.colour, 0.0)
