"""Invented cards with known contents. Every business, person and number is made up:
the .example domains can't be registered and the phone numbers can't exist."""

from dataclasses import dataclass, field

from snap.products import BUSINESS_CARD


@dataclass
class T:
    """One line: role, text, font, size in points, position in mm."""

    role: str
    text: str
    font: str  # a family from snap/fonts.py, or a file in evals/fonts that the matcher doesn't have
    pt: float
    x: float
    y: float  # baseline
    weight: int = 400
    italic: bool = False
    colour: str = "#000000"
    align: str = "left"
    spacing: float = 0.0  # em


@dataclass
class Card:
    id: str
    lines: list[T]
    paper: str = "#FFFFFF"
    table: tuple[int, int, int] = (92, 74, 60)
    portrait: bool = False
    shapes: list[tuple] = field(default_factory=list)  # (kind, colour, x0, y0, x1, y1) in mm

    @property
    def size_mm(self) -> tuple[float, float]:
        w, h = BUSINESS_CARD.trim_mm
        return (h, w) if self.portrait else (w, h)


CARDS = [
    Card("bakery", [
        T("company", "Bakkerij De Korenaar", "Montserrat", 13, 6, 14, 700, colour="#8A4B12"),
        T("tagline", "Elke ochtend vers brood", "Montserrat", 7, 6, 18.6, 400, colour="#8A4B12"),
        T("name", "Jan de Vries", "Montserrat", 9.5, 6, 32, 700),
        T("job_title", "Eigenaar en bakker", "Montserrat", 7, 6, 36),
        T("phone", "010 012 34 56", "Montserrat", 7, 6, 43),
        T("email", "jan@dekorenaar.example", "Montserrat", 7, 6, 46.6),
        T("website", "www.dekorenaar.example", "Montserrat", 7, 6, 50.2),
        T("address", "Molenstraat 48", "Montserrat", 7, 52, 46.6),
        T("address", "3011 ZX Rotterdam", "Montserrat", 7, 52, 50.2),
    ]),
    Card("lawyer", [
        T("company", "VERMEER & BAKKER", "EB Garamond", 14, 42.5, 20, 400, colour="#D9B968", align="center", spacing=0.12),
        T("tagline", "Advocaten sinds 1987", "EB Garamond", 8, 42.5, 25, 400, True, colour="#D9B968", align="center"),
        T("name", "mr. Sophie Vermeer", "EB Garamond", 10, 42.5, 37, 700, colour="#FFFFFF", align="center"),
        T("phone", "+31 (0)20 012 98 76", "EB Garamond", 8, 42.5, 43, colour="#FFFFFF", align="center"),
        T("email", "s.vermeer@vermeerbakker.example", "EB Garamond", 8, 42.5, 47, colour="#FFFFFF", align="center"),
    ], paper="#14284B", table=(205, 198, 186)),
    Card("hairdresser", [
        T("company", "Kapsalon Noor", "Dancing Script", 20, 27.5, 27, 700, colour="#B0305C", align="center"),
        T("name", "Noor El Amrani", "Raleway", 9, 27.5, 48, 700, align="center"),
        T("job_title", "Haarstylist", "Raleway", 7.5, 27.5, 52.2, align="center"),
        T("mobile", "06 09 87 65 43", "Raleway", 7.5, 27.5, 63, align="center"),
        T("social", "@kapsalonnoor", "Raleway", 7.5, 27.5, 67, align="center"),
        T("address", "Lijnbaan 7, Breda", "Raleway", 7.5, 27.5, 71, align="center"),
    ], portrait=True, table=(120, 128, 122)),
    Card("builder", [
        T("company", "KOK BOUW B.V.", "Oswald", 18, 6, 15, 700),
        T("name", "Pieter Kok", "Roboto Condensed", 10, 6, 28, 700),
        T("job_title", "Projectleider", "Roboto Condensed", 8, 6, 32),
        T("phone", "T 076 012 11 22", "Roboto Condensed", 7.5, 6, 41),
        T("mobile", "M 06 01 44 55 66", "Roboto Condensed", 7.5, 6, 44.6),
        T("email", "E pieter@kokbouw.example", "Roboto Condensed", 7.5, 6, 48.2),
        T("website", "W kokbouw.example", "Roboto Condensed", 7.5, 46, 41),
        T("address", "Industrieweg 112-B", "Roboto Condensed", 7.5, 46, 44.6),
        T("address", "4815 AB Breda", "Roboto Condensed", 7.5, 46, 48.2),
        T("registration", "KvK 01234567", "Roboto Condensed", 6, 46, 51.4),
    ], paper="#FFC400", table=(70, 72, 78)),
    Card("developer", [
        T("name", "Fatima Yıldız", "Cousine", 12, 6, 17, 700, colour="#0B5D4B"),
        T("job_title", "Backend developer", "Cousine", 8, 6, 22),
        T("email", "hello@fatima.example", "Cousine", 7.5, 6, 41),
        T("website", "https://fatima.example", "Cousine", 7.5, 6, 45),
        T("mobile", "+31 6 0123 4567", "Cousine", 7.5, 6, 49),
    ], paper="#FFFFFF", table=(46, 52, 60)),
    Card("restaurant", [
        T("company", "Brasserie Lumière", "Playfair Display", 15, 79, 18, 700, colour="#5A1E24", align="right"),
        T("tagline", "Keuken & wijnbar", "Lato", 7.5, 79, 23, 400, colour="#5A1E24", align="right"),
        T("name", "Hélène Dubois", "Lato", 9, 79, 36, 700, align="right"),
        T("job_title", "Gastvrouw", "Lato", 7, 79, 39.6, align="right"),
        T("phone", "Tel. 030 012 45 78", "Lato", 7, 79, 45.6, align="right"),
        T("address", "Oudegracht 15, 3511 AB Utrecht", "Lato", 7, 79, 49, align="right"),
    ], paper="#F3E7D2", table=(58, 66, 58)),
    Card("dentist", [
        T("company", "Tandartspraktijk Lindehof", "Open Sans", 11, 22, 14, 700, colour="#0077A8"),
        T("name", "drs. Anouk van den Berg-Smit", "Open Sans", 8.5, 22, 27, 600),
        T("job_title", "Tandarts-implantoloog", "Open Sans", 7, 22, 31),
        T("phone", "070 012 33 44", "Open Sans", 7, 22, 40),
        T("email", "info@lindehof.example", "Open Sans", 7, 22, 43.6),
        T("address", "Lindehof 3a, 2514 GL Den Haag", "Open Sans", 7, 22, 47.2),
    ], table=(150, 118, 86), shapes=[("circle", "#0077A8", 7, 6, 17, 16)]),
    # Set in fonts the matcher has never seen, to test "closest" instead of "same".
    Card("photographer", [
        T("name", "Tomás Hendriks", "Caladea-Bold.ttf", 12, 6, 24),
        T("job_title", "Fotograaf", "Caladea-Italic.ttf", 9, 6, 29),
        T("mobile", "06 08 12 90 34", "Caladea-Regular.ttf", 8, 6, 42),
        T("email", "tomas@hendriksfoto.example", "Caladea-Regular.ttf", 8, 6, 46),
        T("website", "hendriksfoto.example", "Caladea-Regular.ttf", 8, 6, 50),
    ], table=(30, 32, 36)),
]
