"""Read whole cards, from photo to CardSpec. See evals/run.py for the full scores."""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from evals.cards import CARDS
from evals.run import score
from evals.synth import draw_card, take_photo
from snap.detect import find_card, straighten
from snap.fonts import find_face
from snap.reader import _reading_order, read_card

BY_ID = {card.id: card for card in CARDS}


@pytest.mark.parametrize("card_id, hard", [("bakery", True), ("lawyer", False), ("hairdresser", True)])
def test_a_card_is_read_almost_perfectly(card_id, hard):
    card = BY_ID[card_id]
    result = score(card, seed=1, hard=hard)
    assert result.found
    assert result.wrong_letters <= 1
    assert result.roles >= len(card.lines) - 1
    assert result.weights >= len(card.lines) - 1
    assert result.aligned == len(card.lines)
    assert np.median(result.size_errors) < 0.03
    assert max(result.place_errors) < 0.5  # mm


@pytest.mark.parametrize("degrees", [90, 180, 270])
def test_a_card_photographed_sideways_or_upside_down_is_turned(degrees):
    card = BY_ID["dentist"]
    flat, _ = draw_card(card)
    _, spec = read_card(flat.resize((1700, 1100)).rotate(degrees, expand=True))
    assert spec.orientation == "landscape"
    assert "Tandartspraktijk Lindehof" in [line.text for line in spec.front.lines]


def test_upright_text_is_not_called_italic():
    """A line set slightly wider than normal once came out as italic, because slanted letters are wider."""
    line = "Molenstraat 48, 3011 ZX Rotterdam"
    art = Image.new("RGB", (1700, 1100), "white")
    pen, font, x = ImageDraw.Draw(art), ImageFont.truetype(str(find_face("Arimo").path), 50), 130
    for char in line:
        pen.text((x, 900), char, font=font, fill="black", anchor="ls")
        x += font.getlength(char) + 1  # 2% extra space
    _, spec = read_card(art)
    assert [(ln.text, ln.style.font, ln.style.italic) for ln in spec.front.lines] == [(line, "Arimo", False)]


def test_italic_text_is_recognised():
    card = BY_ID["lawyer"]
    photo, _ = take_photo(draw_card(card)[0], card.table, seed=3, hard=True)
    _, spec = read_card(straighten(photo, find_card(photo).corners))
    assert {line.text for line in spec.front.lines if line.style.italic} == {"Advocaten sinds 1987"}


def test_colours_survive_warm_light():
    card = BY_ID["builder"]  # black on yellow
    photo, _ = take_photo(draw_card(card)[0], card.table, seed=1)
    _, spec = read_card(straighten(photo, find_card(photo).corners))
    r, g, b = (int(spec.front.background[i:i + 2], 16) for i in (1, 3, 5))
    assert r > 240 and 170 < g < 215 and b < 40
    assert {line.style.colour for line in spec.front.lines} == {"#000000"}


def test_a_blank_card_has_no_lines():
    _, spec = read_card(Image.new("RGB", (1700, 1100), (250, 250, 250)))
    assert spec.front.lines == []
    assert spec.front.background == "#FFFFFF"


def test_columns_are_read_one_after_the_other():
    boxes = [
        (100, 100, 700, 180),  # company
        (100, 700, 400, 730), (900, 702, 1300, 732),  # two columns, slightly uneven
        (100, 760, 400, 790), (900, 758, 1300, 788),
    ]
    assert _reading_order(boxes) == [0, 1, 3, 2, 4]


def test_a_label_stays_with_its_number():
    boxes = [(100, 700, 115, 730), (160, 701, 400, 731), (100, 760, 118, 790), (160, 759, 400, 789)]
    assert _reading_order(boxes) == [0, 1, 2, 3]
