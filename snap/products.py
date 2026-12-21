"""Print specs for the products we can rebuild.

Every rebuilt design is checked against one of these specs. Trim size is
confirmed for HelloPrint's standard card; bleed and safe margin are common
industry values until they are checked against HelloPrint's own guidelines.
"""

from pydantic import BaseModel, Field


class PrintSpec(BaseModel):
    """Physical rules a print file must follow."""

    id: str
    name: str
    trim_mm: tuple[float, float] = Field(description="Finished size after cutting (width, height).")
    bleed_mm: float = Field(description="Extra background beyond the trim on every side.")
    safe_mm: float = Field(description="Keep text and logos at least this far inside the trim.")
    min_dpi: int = Field(description="Lowest resolution for raster images at print size.")
    colour_mode: str = "CMYK"
    bleed_confirmed: bool = Field(
        default=False,
        description="True once bleed and safe margin are checked against the printer's own spec.",
    )

    @property
    def file_size_mm(self) -> tuple[float, float]:
        """Size of the PDF page including bleed."""
        w, h = self.trim_mm
        return (w + 2 * self.bleed_mm, h + 2 * self.bleed_mm)


BUSINESS_CARD = PrintSpec(
    id="business-card-85x55",
    name="Business card, standard",
    trim_mm=(85.0, 55.0),
    bleed_mm=3.0,
    safe_mm=3.0,
    min_dpi=300,
)

PRODUCTS = {BUSINESS_CARD.id: BUSINESS_CARD}
