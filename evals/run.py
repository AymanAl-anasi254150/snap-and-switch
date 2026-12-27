"""Score the whole reading pipeline.

    python -m evals.run            # every generated card, easy and hard photos
    python -m evals.run bakery -v  # one card, line by line
"""

import argparse
import time
from dataclasses import dataclass

import numpy as np
from PIL import ImageColor

from evals.cards import CARDS, Card
from evals.synth import draw_card, take_photo
from snap.detect import find_card, straighten
from snap.fonts import FAMILIES
from snap.reader import read_card
from snap.spec import CardSpec

GENERIC = dict(FAMILIES.values()) | {"Caladea-Bold.ttf": "serif", "Caladea-Italic.ttf": "serif", "Caladea-Regular.ttf": "serif"}


@dataclass
class Score:
    found: bool
    letters: int = 0
    wrong_letters: int = 0
    lines: int = 0
    exact: int = 0
    roles: int = 0
    kinds: int = 0  # right kind of font: sans, serif, script…
    families: int = 0
    weights: int = 0  # bold or not
    aligned: int = 0
    size_errors: tuple = ()
    place_errors: tuple = ()
    colour_errors: tuple = ()
    extra: int = 0
    seconds: float = 0.0


def edits(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (ca != cb))
    return row[-1]


def score(card: Card, seed: int, hard: bool, verbose: bool = False) -> Score:
    art, truth = draw_card(card)
    photo, _ = take_photo(art, card.table, seed, hard)
    start = time.perf_counter()
    found = find_card(photo)
    if not found:
        return Score(found=False, lines=len(card.lines), letters=sum(len(t.text) for t in card.lines),
                     wrong_letters=sum(len(t.text) for t in card.lines))
    _, spec = read_card(straighten(photo, found.corners))
    seconds = time.perf_counter() - start
    return _compare(card, truth, spec, seconds, verbose)


def _compare(card: Card, truth: list, spec: CardSpec, seconds: float, verbose: bool) -> Score:
    w, h = card.size_mm
    left = list(spec.front.lines)
    s = Score(found=True, lines=len(card.lines), seconds=seconds)
    sizes, places, colours = [], [], []
    for t, (x0, y0, x1, y1) in zip(card.lines, truth):
        s.letters += len(t.text)
        middle = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        best = min(left, default=None, key=lambda ln: np.linalg.norm(
            middle - [(ln.box.x + ln.box.w / 2) * w, (ln.box.y + ln.box.h / 2) * h]))
        if best is None or abs((best.box.y + best.box.h / 2) * h - middle[1]) > 2:
            s.wrong_letters += len(t.text)
            if verbose:
                print(f"  MISSED {t.text!r}")
            continue
        left.remove(best)
        wrong = edits(t.text, best.text)
        s.wrong_letters += wrong
        s.exact += wrong == 0
        s.roles += best.role == t.role
        s.kinds += best.style.family == GENERIC[t.font]
        s.families += best.style.font == t.font
        s.weights += (best.style.weight >= 600) == (t.weight >= 600 or "Bold" in t.font)
        s.aligned += best.style.align == t.align
        sizes.append(abs(best.style.size_pt / t.pt - 1))
        got = np.array([best.box.x * w, best.box.y * h, (best.box.x + best.box.w) * w, (best.box.y + best.box.h) * h])
        places.append(float(np.abs(got - [x0, y0, x1, y1]).max()))
        colours.append(float(np.abs(np.subtract(ImageColor.getrgb(t.colour), ImageColor.getrgb(best.style.colour))).max()))
        if verbose:
            st = best.style
            mark = " " if best.role == t.role and not wrong else "!"
            print(f"{mark} {best.role:<12} {best.text!r:<36} {st.font} {st.weight}{' italic' if st.italic else ''} {st.size_pt}pt "
                  f"{st.colour} {st.align} sp={st.letter_spacing_em}  | true: {t.role}, {t.font} {t.weight}"
                  f"{' italic' if t.italic else ''} {t.pt}pt {t.colour} {t.align} | off {places[-1]:.2f} mm, conf {best.confidence}")
    s.extra = len(left)
    if verbose:
        for ln in left:
            print(f"  EXTRA {ln.role} {ln.text!r} conf {ln.confidence}")
        print(f"  paper {spec.front.background} (true {card.paper})  {seconds:.1f}s")
    s.size_errors, s.place_errors, s.colour_errors = tuple(sizes), tuple(places), tuple(colours)
    return s


def summary(scores: list[Score]) -> dict[str, float]:
    lines = sum(s.lines for s in scores)
    flat = lambda name: [v for s in scores for v in getattr(s, name)] or [float("nan")]  # noqa: E731
    return {
        "cards found": sum(s.found for s in scores) / len(scores),
        "letters right": 1 - sum(s.wrong_letters for s in scores) / sum(s.letters for s in scores),
        "lines without a mistake": sum(s.exact for s in scores) / lines,
        "right label (name, phone…)": sum(s.roles for s in scores) / lines,
        "right kind of font": sum(s.kinds for s in scores) / lines,
        "exact font": sum(s.families for s in scores) / lines,
        "right boldness": sum(s.weights for s in scores) / lines,
        "right alignment": sum(s.aligned for s in scores) / lines,
        "size error, median": float(np.median(flat("size_errors"))),
        "position error in mm, median": float(np.median(flat("place_errors"))),
        "position error in mm, worst": float(np.max(flat("place_errors"))),
        "colour error 0-255, median": float(np.median(flat("colour_errors"))),
        "extra lines": sum(s.extra for s in scores),
        "seconds per card": float(np.mean([s.seconds for s in scores if s.found] or [float("nan")])),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cards", nargs="*")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--seeds", type=int, default=2)
    args = parser.parse_args()
    cards = [c for c in CARDS if not args.cards or c.id in args.cards]
    for hard in (False, True):
        scores = []
        for card in cards:
            for seed in range(args.seeds):
                if args.verbose:
                    print(f"\n{card.id}, {'hard' if hard else 'easy'} photo {seed}")
                scores.append(score(card, seed, hard, args.verbose))
        print(f"\n{'Hard' if hard else 'Easy'} photos ({len(scores)})")
        for name, value in summary(scores).items():
            percent = name.startswith(("cards", "letters", "lines", "right", "exact", "size"))
            print(f"  {name:<30} {value:.1%}" if percent else f"  {name:<30} {value:.2f}")


if __name__ == "__main__":
    main()
