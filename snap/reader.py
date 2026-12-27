"""Turn a straightened card into a CardSpec."""

import numpy as np
from PIL import Image

from snap.look import Ink, Look, cut_ink, match_fonts
from snap.ocr import read_lines
from snap.products import BUSINESS_CARD
from snap.roles import Line, classify, tidy
from snap.spec import Box, CardSpec, Side, TextLine, TextStyle

PT_PER_MM = 72 / 25.4


def read_card(card: Image.Image) -> tuple[Image.Image, CardSpec]:
    """Return the card the right way up, and everything we could read from it."""
    card, raw = read_lines(card)
    pixels = np.asarray(card.convert("RGB"))
    height, width = pixels.shape[:2]
    pt_per_px = max(BUSINESS_CARD.trim_mm) / max(width, height) * PT_PER_MM

    found = [(line, cut_ink(pixels, line.text, line.box)) for line in raw]
    found = [(line, ink) for line, ink in found if ink is not None]
    found = [found[i] for i in _reading_order([ink.box for _, ink in found])]
    inks = [ink for _, ink in found]
    looks = match_fonts(inks)
    _even_out_sizes(looks)

    paper = _paper_colour(pixels, [line.box for line in raw])
    light = _light(paper, looks)
    printed_paper = np.clip(paper * light, 0, 255)
    colours = _even_out_colours([
        _printed_colour(look.colour * paper / np.maximum(ink.paper, 1) * light, printed_paper)
        for ink, look in zip(inks, looks)
    ])
    aligns = _alignments([ink.box for ink in inks], width)
    roles = classify([
        Line(ink.text, *ink.box, size=look.em_px) for ink, look in zip(inks, looks)
    ])

    lines = [
        TextLine(
            role=role,
            text=tidy(ink.text, role),
            box=_fraction(ink.box, width, height),
            baseline=round(look.baseline_px / height, 4),
            style=TextStyle(
                family=look.face.generic,
                font=look.face.family,
                weight=look.face.weight,
                italic=look.face.italic,
                size_pt=round(look.em_px * pt_per_px, 1),
                colour=_hex(colour),
                align=align,
                uppercase=ink.text.isupper(),
                letter_spacing_em=round(look.spacing_em, 3),
            ),
            confidence=round(line.score, 3),
        )
        for (line, ink), look, colour, align, role in zip(found, looks, colours, aligns, roles)
    ]
    spec = CardSpec(
        orientation="landscape" if width >= height else "portrait",
        front=Side(background=_hex(printed_paper), lines=lines),
    )
    return card, spec


def _reading_order(boxes: list[tuple[int, int, int, int]]) -> list[int]:
    """Block by block, so two columns side by side don't get mixed up."""
    block = list(range(len(boxes)))

    def root(i: int) -> int:
        while block[i] != i:
            i = block[i]
        return i

    for i, a in enumerate(boxes):
        for j, b in enumerate(boxes[:i]):
            height = min(a[3] - a[1], b[3] - b[1])
            across = max(a[0], b[0]) - min(a[2], b[2])  # negative when they overlap
            down = max(a[1], b[1]) - min(a[3], b[3])
            stacked = across < 0 and down < 1.1 * height
            beside = down < -0.5 * height and across < 2.5 * height
            if stacked or beside:
                block[root(i)] = root(j)

    blocks: dict[int, list[int]] = {}
    for i in range(len(boxes)):
        blocks.setdefault(root(i), []).append(i)
    ordered = []
    for members in sorted(blocks.values(), key=lambda m: (min(boxes[i][1] for i in m), min(boxes[i][0] for i in m))):
        # Lines on one row differ a pixel or two in height, so compare rows by their middle.
        tall = max(boxes[i][3] - boxes[i][1] for i in members)
        members.sort(key=lambda i: (round((boxes[i][1] + boxes[i][3]) / tall), boxes[i][0]))
        ordered += members
    return ordered


def _fraction(box: tuple[int, int, int, int], width: int, height: int) -> Box:
    x0, y0, x1, y1 = box
    return Box(
        x=round(x0 / width, 4), y=round(y0 / height, 4),
        w=round((x1 - x0) / width, 4), h=round((y1 - y0) / height, 4),
    )


def _paper_colour(pixels: np.ndarray, boxes: list) -> np.ndarray:
    """The most common colour outside the text."""
    keep = np.ones(pixels.shape[:2], bool)
    for x0, y0, x1, y1 in boxes:
        keep[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = False
    sample = pixels[keep][::17].astype(np.int32)
    if len(sample) < 50:
        sample = pixels.reshape(-1, 3)[::17].astype(np.int32)
    bins = sample // 16
    keys = bins[:, 0] * 256 + bins[:, 1] * 16 + bins[:, 2]
    common = np.bincount(keys).argmax()
    peak = np.array([common // 256, common // 16 % 16, common % 16]) * 16 + 8
    near = np.abs(sample - peak).max(axis=1) < 24
    return np.median(sample[near], axis=0)


def _light(paper: np.ndarray, looks: list[Look]) -> np.ndarray:
    """How much to brighten each colour channel to undo the light in the room.

    That needs something of known colour. White paper is best, white text on a
    dark card second. Otherwise all we can say is that a light card reflects
    about all the light there is.
    """
    neutral = lambda c: (c.max() - c.min()) / max(c.max(), 1) < 0.12  # noqa: E731
    if paper.max() > 140 and neutral(paper):
        return 255 / paper
    white_text = [k.colour for k in looks if k.colour.min() > 140 and neutral(k.colour)]
    if white_text and paper.max() < 140:
        return 255 / max(white_text, key=lambda c: c.sum())
    return np.full(3, 255 / paper.max() if paper.max() > 140 else 1.0)


def _printed_colour(colour: np.ndarray, paper: np.ndarray) -> np.ndarray:
    """Snap to pure black or white when that's clearly what was printed."""
    colour = np.clip(colour, 0, 255)
    # Black ink never photographs as pure black: some of the paper shines through.
    shine = float(np.clip((colour @ paper) / max(paper @ paper, 1), 0, 0.2))
    if paper.max() > 90 and (colour - shine * paper).max() < 26:
        return np.zeros(3)
    if colour.min() > 214:
        return np.full(3, 255.0)
    return colour


def _even_out_colours(colours: list[np.ndarray]) -> list[np.ndarray]:
    """Lines printed in one ink measure slightly differently; give them one colour."""
    out = [c.copy() for c in colours]
    done: set[int] = set()
    for i, colour in enumerate(colours):
        if i in done:
            continue
        group = [j for j in range(i, len(colours)) if j not in done and np.linalg.norm(colours[j] - colour) < 34]
        done.update(group)
        mean = np.mean([colours[j] for j in group], axis=0)
        for j in group:
            out[j] = mean
    return out


def _even_out_sizes(looks: list[Look]) -> None:
    """Lines in one font that measure almost the same size were set in the same size."""
    for face in {look.face for look in looks}:
        same = sorted((look for look in looks if look.face == face), key=lambda look: look.em_px)
        group = same[:1]
        for look in [*same[1:], None]:
            if look and look.em_px / group[-1].em_px < 1.035:
                group.append(look)
                continue
            size = float(np.median([g.em_px for g in group]))
            for g in group:
                g.em_px = size
            group = [look]


def _alignments(boxes: list[tuple[int, int, int, int]], width: int) -> list[str]:
    """How each line is anchored, so new text grows in the right direction."""
    tolerance = width * 0.009
    anchors = {
        "left": [b[0] for b in boxes],
        "center": [(b[0] + b[2]) / 2 for b in boxes],
        "right": [b[2] for b in boxes],
    }
    out = []
    for i, box in enumerate(boxes):
        votes = {
            name: sum(abs(values[j] - values[i]) < tolerance for j in range(len(boxes)) if j != i)
            for name, values in anchors.items()
        }
        middle = (box[0] + box[2]) / 2
        if not any(votes.values()):
            votes["center"] = 1 if abs(middle - width / 2) < tolerance else 0
            votes["right"] = 0.5 if box[2] > 0.9 * width and box[0] > 0.5 * width else 0
        out.append(max(("left", "center", "right"), key=lambda name: votes[name]))
    return out


def _hex(colour: np.ndarray) -> str:
    r, g, b = (int(round(float(c))) for c in np.clip(colour, 0, 255))
    return f"#{r:02X}{g:02X}{b:02X}"
