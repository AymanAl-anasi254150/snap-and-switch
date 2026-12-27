"""The free fonts we can match a card to and embed in a print file.

All have a free licence that allows embedding in a PDF (SIL Open Font License, or
Apache 2.0 for Roboto Slab; see the licence file in each folder) and are
shipped unmodified. Several share their proportions with fonts that are common
on printed cards: Arimo with Arial, Carlito with Calibri, Tinos with Times New
Roman, Gelasio with Georgia, Cousine with Courier New.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).parent / "fontfiles"

FAMILIES = {
    "arimo": ("Arimo", "sans"),
    "roboto": ("Roboto", "sans"),
    "open-sans": ("Open Sans", "sans"),
    "lato": ("Lato", "sans"),
    "montserrat": ("Montserrat", "sans"),
    "poppins": ("Poppins", "sans"),
    "carlito": ("Carlito", "sans"),
    "raleway": ("Raleway", "sans"),
    "jost": ("Jost", "sans"),
    "nunito": ("Nunito", "sans"),
    "barlow": ("Barlow", "sans"),
    "oswald": ("Oswald", "sans"),
    "roboto-condensed": ("Roboto Condensed", "sans"),
    "tinos": ("Tinos", "serif"),
    "eb-garamond": ("EB Garamond", "serif"),
    "playfair-display": ("Playfair Display", "serif"),
    "libre-baskerville": ("Libre Baskerville", "serif"),
    "gelasio": ("Gelasio", "serif"),
    "roboto-slab": ("Roboto Slab", "slab"),
    "cousine": ("Cousine", "mono"),
    "great-vibes": ("Great Vibes", "script"),
    "dancing-script": ("Dancing Script", "script"),
    "pacifico": ("Pacifico", "script"),
    "bebas-neue": ("Bebas Neue", "display"),
}


@dataclass(frozen=True)
class Face:
    """One font file."""

    family: str  # display name, for example "Open Sans"
    generic: str  # sans, serif, slab, mono, script or display
    weight: int
    italic: bool
    path: Path


@lru_cache(maxsize=1)
def faces() -> tuple[Face, ...]:
    found = []
    for folder, (name, generic) in FAMILIES.items():
        for path in sorted((FONT_DIR / folder).glob("*.ttf")):
            # File names look like 700Bold.ttf or 400Regular_Italic.ttf.
            found.append(Face(name, generic, int(path.stem[:3]), path.stem.endswith("_Italic"), path))
    return tuple(found)


def find_face(family: str, weight: int = 400, italic: bool = False) -> Face:
    """The closest file we have for a family, weight and slant."""
    options = [f for f in faces() if f.family == family]
    if not options:
        raise KeyError(f"No font called {family!r} in the library.")
    return min(options, key=lambda f: (f.italic != italic, abs(f.weight - weight)))
