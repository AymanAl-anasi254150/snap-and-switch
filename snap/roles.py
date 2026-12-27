"""Work out what each line on a card is: a name, a phone number, an address…

Contact details follow patterns. Names and company names don't, so those lean
on cross-references within the card: "j.devries@korenaar.nl" says that
"Jan de Vries" is the person and "Bakkerij De Korenaar" the company.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from snap.spec import Role


@dataclass
class Line:
    text: str
    x: float  # left, top, right and bottom in any unit, as long as it's the same for all lines
    y: float
    right: float
    bottom: float
    size: float  # font size, for telling big lines from small ones


LABELS: dict[str, Role] = {
    "t": "phone", "tel": "phone", "telefoon": "phone", "telephone": "phone", "phone": "phone", "p": "phone",
    "m": "mobile", "mob": "mobile", "mobiel": "mobile", "mobile": "mobile", "gsm": "mobile", "c": "mobile",
    "whatsapp": "mobile", "f": "fax", "fax": "fax",
    "e": "email", "email": "email", "e-mail": "email", "mail": "email",
    "w": "website", "web": "website", "website": "website", "i": "website",
    "a": "address", "adres": "address", "address": "address",
    "kvk": "registration", "btw": "registration", "vat": "registration", "iban": "registration",
    "kvk-nummer": "registration", "coc": "registration",
}
_LABEL = re.compile(
    r"^(" + "|".join(sorted(map(re.escape, LABELS), key=len, reverse=True)) + r")(?:\s*[.:|/]\s*|\s+|$)", re.I
)

# The reader sometimes joins a label to the number behind it: "T010 012 34 56".
_TIGHT_LABEL = re.compile(r"^(tel|mob|fax|t|m|f|p)[.:]?(?=[+(]?\d(?:[\s().–-]*\d){7})", re.I)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://)?(?:www\.)?[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?:/\S*)?", re.I)
# Without "www." a dot in a name ("J. Jansen") could pass for a web address, so the ending must be a known one.
_ENDINGS = re.compile(
    r"\.(nl|com|eu|be|de|org|net|info|io|ai|co|uk|fr|es|it|at|ch|lu|dk|se|no|fi|pl|pt|cz|ie|us|ca|au|nu|tv|me|app|dev"
    r"|tech|online|site|website|shop|store|studio|design|agency|digital|media|group|biz|amsterdam|frl|gent|brussels"
    r"|vlaanderen|academy|consulting|restaurant|bar|cafe|salon|photo|photography|legal|health|care|example)(/|$)",
    re.I,
)
_HANDLE = re.compile(r"^@[\w.]{2,}$")
_SOCIAL = re.compile(r"\b(instagram|facebook|linkedin|tiktok|twitter|youtube|pinterest)\b", re.I)
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}\s?[A-Z]{4}(?:\s?\d){10}\b")
_VAT = re.compile(r"\bNL\s?\d{9}\s?B\s?\d{2}\b", re.I)
_PHONE = re.compile(r"\+?[\d\s()./–-]{8,}")
_POSTCODE = re.compile(r"\b[1-9]\d{3}\s?[A-Z]{2}\b(?!\w)")
_CITY_FIRST = re.compile(r"\b(?:[BDFL]-)?\d{4,5}\s+[A-ZÀ-Ý][\w'’-]+")
_STREET_WORD = re.compile(
    r"(straat|weg|laan|plein|kade|singel|gracht|dijk|steeg|dreef|hof|pad|markt|park|haven|wal|baan|boulevard|plaats"
    r"|ring|street|road|avenue|lane|square|drive|rue|straße|strasse|platz|allee)\b\.?,?\s*\d",
    re.I,
)
_HOUSE_NUMBER = re.compile(r"^[A-ZÀ-Ý][\w.'’ -]+\s\d{1,4}\s?-?\s?[a-zA-Z]{0,2}(?:-\d+)?[,.]\s*(?:\d{4}|[A-ZÀ-Ý])")
_YEAR = re.compile(r"\b(sinds|since|est\.?|anno|vanaf|from|seit|depuis|founded|opgericht)\W+(1[6-9]|20)\d\d\b", re.I)
_PO_BOX = re.compile(r"\b(postbus|p\.?o\.? box|postfach|antwoordnummer)\s*\d", re.I)
_COUNTRY = re.compile(
    r"^(the netherlands|nederland|netherlands|holland|belgi[eë]|belgium|deutschland|germany|france|frankrijk"
    r"|united kingdom|luxembourg|spain|españa|italy|italia)\.?$",
    re.I,
)

_LEGAL = re.compile(r"\b(b\.?\s?v|v\.?o\.?f|n\.?v|c\.?v|ltd|llc|inc|gmbh|ag|s\.?a\.?r\.?l|bvba|plc|co)\b\.?$", re.I)
_BUSINESS = re.compile(
    r"\b(bakkerij|bakery|restaurant|caf[eé]|bar|bistro|brasserie|hotel|kapsalon|kappers|salon|studio|atelier|garage"
    r"|advocaten|notarissen|architecten|accountants|adviseurs|makelaars|makelaardij|bouwbedrijf|bouw|schilders|installatie\w*|techniek|hoveniers"
    r"|tandartspraktijk|praktijk|kliniek|clinic|apotheek|winkel|shop|store|slagerij|boekhandel|bloemen|autobedrijf"
    r"|transport|logistics|consultancy|consulting|solutions|group|groep|holding|agency|bureau|partners|company"
    r"|stichting|vereniging|academy|academie|school|fysiotherapie|drukkerij|print|media|software|labs?)\b",
    re.I,
)
_JOB = re.compile(
    r"(manager|directeur|director|eigenaar|eigenares|owner|founder|oprichter|\bceo\b|\bcto\b|\bcfo\b|\bcoo\b|president"
    r"|adviseur\b|advisor|adviser|consultant\b|engineer|developer|ontwikkelaar|designer|ontwerper|architect\b|advocaat"
    r"|lawyer|attorney|notaris\b|accountant\b|boekhouder|makelaar\b|\bagent\b|kapper|kapster|stylist|\bchef\b|\bkok\b"
    r"|bakker\b|banketbakker|barista|tandarts|dentist|\barts\b|doctor|therapeut|therapist|coach|trainer|docent"
    r"|teacher|teamleider|\blead\b|\bhead of\b|hoofd|co[oö]rdinator|specialist|medewerker|assistant|assistent"
    r"|secretaris|sales|verkoper|verkoop|accountmanager|inkoper|planner|analist|analyst|fotograaf|photographer"
    r"|journalist|redacteur|editor|schilder\b|timmerman|loodgieter|elektricien|monteur|technicus|technician"
    r"|hovenier|partner\b|vennoot|bedrijfsleider|uitvoerder|projectleider|vertaler|translator|producer)",
    re.I,
)
_PARTICLES = {
    "van", "de", "der", "den", "het", "'t", "ten", "ter", "te", "in", "op", "von", "zu", "del", "della", "di", "da",
    "dos", "la", "le", "el", "al", "bin", "ibn", "ben", "y", "e", "v.d.", "vd",
}
_TITLES = {"mr.", "mrs.", "ms.", "dr.", "drs.", "ir.", "ing.", "prof.", "dhr.", "mevr.", "bsc", "msc", "ma", "llm", "rb"}


# Common Dutch surnames that are also a job.
_JOB_SURNAMES = {"bakker", "kok", "schilder", "timmerman", "chef", "coach", "planner", "lead", "hoofd"}


def split_label(text: str) -> tuple[Role | None, str]:
    """Split "T 010 …" into its label's role and the rest."""
    match = _LABEL.match(text) or _TIGHT_LABEL.match(text)
    if not match:
        return None, text
    return LABELS[match.group(1).lower()], text[match.end():].strip()


def classify(lines: list[Line]) -> list[Role]:
    roles: list[Role | None] = [_by_pattern(line.text) for line in lines]

    # A label standing on its own says what the text to its right is.
    for i, line in enumerate(lines):
        label, rest = split_label(line.text)
        if not label or rest:
            continue
        neighbours = [
            j for j, other in enumerate(lines)
            if j != i and other.x >= line.right - 1e-6 and _same_row(line, other) and roles[j] != "label"
        ]
        if neighbours:
            j = min(neighbours, key=lambda k: lines[k].x)
            roles[i] = "label"
            if label in ("mobile", "fax", "phone", "registration") and re.search(r"\d{3}", lines[j].text):
                roles[j] = label
            elif roles[j] is None and label == "address":
                roles[j] = "address"

    _extend_address(lines, roles)
    _names_and_companies(lines, roles)
    return [role or "other" for role in roles]


def _by_pattern(text: str) -> Role | None:
    label, body = split_label(text)
    joined = re.sub(r"\s*([.@/:])\s*", r"\1", body)  # "www. korenaar .nl" was one word on the card
    if _EMAIL.search(joined):
        return "email"
    if _HANDLE.match(body) or _SOCIAL.search(text):
        return "social"
    if _is_web_address(joined):
        return "website"
    if _YEAR.search(body):
        return None
    if _IBAN.search(text) or _VAT.search(text) or (label == "registration" and re.search(r"\d{4}", body)):
        return "registration"
    if _POSTCODE.search(body) or _PO_BOX.search(body) or _STREET_WORD.search(body):
        return "address"
    digits = re.sub(r"\D", "", body)
    if 8 <= len(digits) <= 15 and _PHONE.match(body):
        return _phone_kind(label, body, digits)
    if _CITY_FIRST.search(body) or _HOUSE_NUMBER.match(body) or _COUNTRY.match(body):
        return "address"
    return None


def _is_web_address(text: str) -> bool:
    if not _URL.fullmatch(text) or _LEGAL.search(text):
        return False
    return bool(re.match(r"(https?://|www\.)", text, re.I) or _ENDINGS.search(text))


def _phone_kind(label: Role | None, body: str, digits: str) -> Role:
    if label in ("fax", "mobile"):
        return label
    if re.match(r"(?:0031|31)?0?6\d{8}$", digits):
        return "mobile"
    # Outside the Netherlands a country code is needed: 04… is Eindhoven here and mobile in Belgium.
    if body.lstrip().startswith(("+", "00")) and re.match(r"(?:00)?(?:320?4\d{8}|490?1[567]\d{8,9}|440?7\d{9}|330?[67]\d{8})$", digits):
        return "mobile"
    return "phone"


def _same_row(a: Line, b: Line) -> bool:
    overlap = min(a.bottom, b.bottom) - max(a.y, b.y)
    return overlap > 0.5 * min(a.bottom - a.y, b.bottom - b.y)


def _extend_address(lines: list[Line], roles: list[Role | None]) -> None:
    """A line with a digit just above a postcode line is the street, whatever it's called."""
    for i, line in enumerate(lines):
        if roles[i] != "address":
            continue
        for j, other in enumerate(lines):
            height = line.bottom - line.y
            above = 0 <= line.y - other.bottom < 1.6 * height
            aligned = other.x < line.right and other.right > line.x
            similar = 0.8 < other.size / max(line.size, 1e-6) < 1.25
            if roles[j] is None and above and aligned and similar and re.search(r"[A-Za-z].*\d", other.text):
                roles[j] = "address"


def _names_and_companies(lines: list[Line], roles: list[Role | None]) -> None:
    free = [i for i, role in enumerate(roles) if role is None]
    if not free:
        return
    domains, locals_ = _contact_cues(lines, roles)
    biggest = max(lines[i].size for i in free)

    company, name, job = {}, {}, {}
    for i in free:
        text, size = lines[i].text, lines[i].size / biggest
        has_job = _names_a_job(text)
        from_domain = max((_similar(_letters(_LEGAL.sub("", text)), d) for d in domains), default=0.0)
        from_mail = _mail_match(text, locals_)

        company[i] = 0.25 * size
        if _LEGAL.search(text):
            company[i] += 0.7
        if _BUSINESS.search(text) and not has_job:
            company[i] += 0.45
        if from_domain > 0.6:
            company[i] += 0.6 * from_domain
        if _YEAR.search(text):  # "Advocaten sinds 1987" describes the company, it isn't its name
            company[i] -= 0.5

        name[i] = 0.0
        if _looks_like_name(text):
            name[i] = 0.4 + 0.2 * size + 0.6 * from_mail
            if has_job or _BUSINESS.search(text) or _LEGAL.search(text):
                name[i] -= 0.5
            if from_domain > 0.8 and from_mail < 0.5:
                name[i] -= 0.3
        job[i] = 0.7 if has_job else 0.0

    # The person first: the strongest name that isn't an even stronger company or job title.
    person = max(free, key=lambda i: name[i] - 0.5 * company[i])
    if name[person] >= 0.45 and name[person] >= company[person] and name[person] > job[person]:
        roles[person] = "name"
    else:
        # A freelancer's domain is often their own name, which makes the name look like a company.
        # If the card has a job title, somebody must be named on it.
        named = [i for i in free if name[i] > 0 and len(lines[i].text.split()) >= 2]
        others = [i for i in free if job[i] and i not in named]
        person = max(named, key=lambda i: lines[i].size) if named and others and not _has_company(lines, free, named) else None
        if person is not None:
            roles[person] = "name"

    for i in free:
        if roles[i] is None and company[i] >= 0.55 and company[i] > job[i]:
            roles[i] = "company"
        elif roles[i] is None and job[i]:
            roles[i] = "job_title"
    if "company" not in roles:
        left = [i for i in free if roles[i] is None and lines[i].size >= 0.8 * biggest]
        if left:
            roles[max(left, key=lambda i: lines[i].size)] = "company"

    # What's left under the name in smaller type is most likely the job title; a phrase elsewhere is a tagline.
    for i in free:
        if roles[i] is not None or not re.search(r"[^\W\d_]{2}", lines[i].text):
            continue
        if person is not None and "job_title" not in roles and _just_below(lines[person], lines[i]):
            roles[i] = "job_title"
        elif len(lines[i].text.split()) >= 2:
            roles[i] = "tagline"


def _names_a_job(text: str) -> bool:
    if not _JOB.search(text):
        return False
    words = text.split()
    # "Pieter Kok" is a person, "Chef-kok" is a job.
    return not (len(words) >= 2 and words[-1].lower() in _JOB_SURNAMES and words[-1][0].isupper()
                and _looks_like_name(text) and not _JOB.search(" ".join(words[:-1])))


def _has_company(lines: list[Line], free: list[int], named: list[int]) -> bool:
    return any(
        i not in named and (_LEGAL.search(lines[i].text) or _BUSINESS.search(lines[i].text)) for i in free
    )


def tidy(text: str, role: Role) -> str:
    """Repair slips the reader makes that only make sense to fix once we know what the line is."""
    if role == "address":
        return re.sub(r"(\d[a-zA-Z]?)\.\s*(?=[A-ZÀ-Ý]|\d{4}\s?[A-Z]{2}\b)", r"\1, ", text)
    if role in ("email", "website"):
        body = split_label(text)[1]
        return text[: len(text) - len(body)] + re.sub(r"\s*([.@/])\s*(?=\w)", r"\1", body)
    return text


def _just_below(top: Line, line: Line) -> bool:
    gap = line.y - top.bottom
    overlaps = line.x < top.right and line.right > top.x
    return -0.2 * (top.bottom - top.y) <= gap < 1.5 * (top.bottom - top.y) and overlaps and line.size < top.size


def _contact_cues(lines: list[Line], roles: list[Role | None]) -> tuple[list[str], list[list[str]]]:
    """Company names hiding in domains, and people's names hiding in email addresses."""
    shared = {"gmail", "hotmail", "outlook", "live", "icloud", "yahoo", "ziggo", "kpnmail", "planet", "xs4all", "hetnet"}
    generic = {"info", "contact", "mail", "sales", "hello", "hallo", "office", "admin", "welkom", "receptie", "reserveren"}
    domains, people = [], []
    for line, role in zip(lines, roles):
        compact = re.sub(r"\s+", "", split_label(line.text)[1]).lower()
        if role == "email" and "@" in compact:
            local, _, host = compact.partition("@")
            local = local.rsplit(":", 1)[-1]
            if local not in generic:
                people.append([part for part in re.split(r"[._+-]", local) if part])
        elif role == "website":
            host = re.sub(r"^(https?://)?(www\.)?", "", compact)
        else:
            continue
        stem = _letters(host.split("/")[0].rsplit(".", 1)[0])
        if stem and stem not in shared:
            domains.append(stem)
    return domains, people


def _mail_match(text: str, people: list[list[str]]) -> float:
    words = [_letters(w) for w in text.split()]
    words = [w for w in words if w]
    joined = "".join(words)
    if not words:
        return 0.0
    best = 0.0
    for parts in people:
        whole = "".join(parts)
        if any(len(p) >= 3 and (p in words or p in joined) for p in parts):
            best = max(best, 1.0)
        elif len(whole) >= 4 and whole[0] == words[0][0] and joined.endswith(whole[1:]):
            best = max(best, 1.0)  # "jdevries" for "Jan de Vries"
    return best


def _looks_like_name(text: str) -> bool:
    words = [w for w in re.split(r"[\s]+", text.strip(" ,|")) if w]
    core = [w for w in words if w.lower() not in _PARTICLES and w.lower().strip(",") not in _TITLES]
    if not 1 <= len(core) <= 4 or len(words) > 7 or re.search(r"[\d@/&+|]", text):
        return False
    return len(words) >= 2 and all(re.match(r"^[A-ZÀ-ÞĀ-Ž][\w'’.-]*,?$", w) for w in core)


def _letters(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", plain.encode("ascii", "ignore").decode().lower())


def _similar(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 0.75 + 0.25 * min(len(a), len(b)) / max(len(a), len(b))
    return SequenceMatcher(None, a, b).ratio()
