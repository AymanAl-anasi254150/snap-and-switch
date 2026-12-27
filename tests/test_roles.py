"""Labels for whole cards, given only the text and where it sits. All details are invented."""

import pytest

from snap.roles import Line, classify, tidy

# Each line: (expected role, text, size in points, x, y of the baseline in mm)
CARDS = {
    "labels in their own column": [
        ("company", "Garage Zuidwijk", 14, 8, 12),
        ("name", "Mo Aydin", 10, 8, 25),
        ("job_title", "Werkplaatschef", 8, 8, 29),
        ("label", "T", 8, 8, 38), ("phone", "010 012 44 55", 8, 14, 38),
        ("label", "M", 8, 8, 42), ("mobile", "06 0144 5566", 8, 14, 42),
        ("label", "E", 8, 8, 46), ("email", "mo@zuidwijk.example", 8, 14, 46),
    ],
    "surname is a job": [
        ("name", "Lisa Bakker", 11, 8, 20),
        ("job_title", "Accountmanager", 8, 8, 24),
        ("company", "Noordzee Software", 9, 8, 34),
        ("email", "lisa.bakker@noordzeesoftware.example", 8, 8, 42),
    ],
    "company is the biggest line, with no hints in its name": [
        ("company", "Zonneveld", 18, 8, 15),
        ("name", "Erik Smit", 10, 8, 30),
        ("job_title", "Inkoop", 8, 8, 34),
        ("phone", "T +31 (0)10 012 34 56", 8, 8, 42),
        ("website", "www.zonneveld.example", 8, 8, 46),
    ],
    "freelancer whose domain is their name": [
        ("name", "Sanne de Groot", 13, 8, 18),
        ("job_title", "Grafisch ontwerper", 8, 8, 23),
        ("website", "sannedegroot.example", 8, 8, 40),
        ("mobile", "+31 6 01 23 45 67", 8, 8, 44),
    ],
    "shop card without a person": [
        ("company", "Bloemen aan de Gracht", 15, 8, 18),
        ("tagline", "Boeketten met een verhaal", 8, 8, 24),
        ("address", "Prinsengracht 12", 8, 8, 40),
        ("address", "1015 AB Amsterdam", 8, 8, 44),
        ("phone", "020 012 34 56", 8, 8, 48),
    ],
    "street without a street word": [
        ("company", "Van Dam Notarissen", 14, 8, 15),
        ("name", "mr. dr. Karel van Dam", 10, 8, 26),
        ("job_title", "Notaris", 8, 8, 30),
        ("address", "Blaak 31", 8, 8, 42),
        ("address", "3011 GA Rotterdam", 8, 8, 46),
        ("registration", "KvK 01234567", 6, 8, 50),
    ],
    "company with legal form, phone, fax and post box": [
        ("company", "Hendriks Metaal B.V.", 14, 8, 12),
        ("address", "Postbus 210", 8, 8, 30),
        ("address", "5600 AE Eindhoven", 8, 8, 34),
        ("phone", "Tel: 040 012 34 56", 8, 8, 40),
        ("fax", "Fax: 040 012 34 57", 8, 8, 44),
        ("email", "info@hendriksmetaal.example", 8, 8, 48),
    ],
    "Belgian card": [
        ("company", "Atelier Lien", 15, 8, 14),
        ("name", "Lien Peeters", 10, 8, 26),
        ("job_title", "Zaakvoerder", 8, 8, 30),
        ("mobile", "+32 470 01 23 45", 8, 8, 40),
        ("address", "Kerkstraat 9, 9000 Gent", 8, 8, 44),
        ("address", "België", 8, 8, 48),
    ],
    "English card": [
        ("company", "Harbour & Finch Ltd", 14, 8, 14),
        ("name", "Oliver Finch", 10, 8, 26),
        ("job_title", "Managing Director", 8, 8, 30),
        ("mobile", "+44 7700 900123", 8, 8, 40),
        ("email", "oliver@harbourfinch.example", 8, 8, 44),
    ],
    "social media and a slogan": [
        ("company", "Studio Fonk", 16, 8, 16),
        ("tagline", "Wij maken merken wakker", 8, 8, 21),
        ("name", "Yara van 't Hof", 9, 8, 34),
        ("job_title", "Oprichter", 7, 8, 38),
        ("social", "@studiofonk", 8, 8, 46),
        ("website", "studiofonk.example", 8, 8, 50),
    ],
    "founding year": [
        ("company", "DE JONG & ZONEN", 16, 8, 16),
        ("tagline", "Schilders sinds 1921", 8, 8, 21),
        ("name", "Bas de Jong", 9, 8, 34),
        ("phone", "T010 012 34 56", 8, 8, 40),
        ("mobile", "M: 06-01234567", 8, 8, 44),
    ],
    "initials and a double surname": [
        ("name", "ing. J.P. Mulder-Van Dijk", 10, 8, 22),
        ("job_title", "Constructeur", 8, 8, 26),
        ("company", "Ingenieursbureau Delta", 9, 8, 12),
        ("email", "jp.mulder@delta.example", 8, 8, 42),
        ("phone", "(0118) 012 345", 8, 8, 46),
    ],
}


@pytest.mark.parametrize("card", CARDS)
def test_lines_get_the_right_label(card):
    lines = []
    for _, text, pt, x, y in CARDS[card]:
        height = pt * 0.35
        lines.append(Line(text, x, y - height * 0.75, x + len(text) * height * 0.5, y + height * 0.2, pt))
    got = classify(lines)
    assert [(role, text) for role, (_, text, *_) in zip(got, CARDS[card])] == [(r, t) for r, t, *_ in CARDS[card]]


@pytest.mark.parametrize("text, role, expected", [
    ("Lijnbaan 7. Breda", "address", "Lijnbaan 7, Breda"),
    ("Hoogstraat 12a. 3011 AB Rotterdam", "address", "Hoogstraat 12a, 3011 AB Rotterdam"),
    ("St. Jansplein 3", "address", "St. Jansplein 3"),
    ("www. korenaar .example", "website", "www.korenaar.example"),
    ("E. jan @korenaar.example", "email", "E. jan@korenaar.example"),
    ("J. Jansen", "name", "J. Jansen"),
])
def test_tidy_repairs_only_what_it_should(text, role, expected):
    assert tidy(text, role) == expected
