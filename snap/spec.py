"""CardSpec: the one data structure every stage of the pipeline shares.

A reader (an AI model looking at a photo, or Claude in a chat) produces a
CardSpec. The renderer turns a CardSpec into a print-ready PDF. Edits change
the CardSpec, never the PDF. Keeping this the single source of truth is what
lets the same rebuild run from the website and from the Claude connector.

Positions are fractions of the trim area (0 to 1, origin top-left), so a spec
does not depend on the photo's resolution or the card's physical size.
"""

from typing import Literal

from pydantic import BaseModel, Field

Hex = str  # "#RRGGBB"

Role = Literal[
    "name",
    "job_title",
    "company",
    "tagline",
    "phone",
    "mobile",
    "fax",
    "email",
    "website",
    "address",
    "social",
    "registration",  # chamber of commerce, VAT or bank number
    "label",  # a separate "T", "M", "E" or "W" in front of another line
    "other",
]


class Box(BaseModel):
    """A rectangle in trim coordinates."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class TextStyle(BaseModel):
    family: Literal["sans", "serif", "slab", "mono", "script", "display"] = "sans"
    font: str = Field(default="Arimo", description="Closest font in our library, see snap/fonts.py.")
    weight: int = Field(default=400, ge=100, le=900)
    italic: bool = False
    size_pt: float = Field(default=8.0, gt=0, description="Font size in points at print size.")
    colour: Hex = "#000000"
    align: Literal["left", "center", "right"] = "left"
    uppercase: bool = False
    letter_spacing_em: float = 0.0


class TextLine(BaseModel):
    role: Role
    text: str
    box: Box = Field(description="Tight around the ink of the letters, not the line height.")
    baseline: float | None = Field(default=None, description="Baseline as a fraction of the card height.")
    style: TextStyle = TextStyle()
    confidence: float | None = Field(default=None, description="0 to 1, how sure the reader is of the text.")


class Logo(BaseModel):
    box: Box
    svg: str | None = Field(default=None, description="Vector logo, filled in by the logo stage.")
    description: str | None = Field(default=None, description="What the logo shows, for a text-only fallback.")


class Side(BaseModel):
    background: Hex = "#FFFFFF"
    lines: list[TextLine] = []
    logo: Logo | None = None


class CardSpec(BaseModel):
    product_id: str = "business-card-85x55"
    orientation: Literal["landscape", "portrait"] = "landscape"
    front: Side
    back: Side | None = None
