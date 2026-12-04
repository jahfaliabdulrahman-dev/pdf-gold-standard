"""How one value becomes the characters on the page — the single source both the template and the
expectation table read.

It lives here, below `html` and below `expected`, because the gate is only honest if it asks the same
function the page asked. When the printed form of a money cell was spelled twice (once in `html` for
the ink, once in `expected` for the assertion) the two could drift apart in silence, and the gate would
blame the reader for a change made in the template.
"""
from __future__ import annotations

import re

#: U+20C1, the new riyal sign the authority's design uses.
RIYAL = "\u20c1"


def money(value: str) -> str:
    """The XML string with thousands separators added to its integer part. Nothing else changes."""
    sign = ""
    text = value
    if text[:1] in "+-":
        sign, text = text[0], text[1:]
    whole, dot, fraction = text.partition(".")
    whole = whole or "0"
    # group from the right, three digits at a time; a leading zero run is kept as written ("00.00")
    groups, index = [], len(whole)
    while index > 0:
        groups.append(whole[max(0, index - 3):index])
        index -= 3
    grouped = ",".join(reversed(groups))
    return f"{sign}{grouped}{dot}{fraction}"


def printed_amount(el) -> str:
    """The characters a money cell prints: the XML's number, comma-grouped, then ONE space and the sign."""
    return f"{money(el.value)} {RIYAL}" if el is not None else ""


def halves(value: str | None) -> list[str]:
    """A value split on the LITERAL ` | ` and nothing else; the separator stays on the first half.

    Joined back with one space the halves are the XML string again, which is what the assertion relies
    on: the template prints them as two visible lines and the two lines, read in order, are the value.
    """
    if not value:
        return []
    head, marker, tail = value.partition(" | ")
    return [f"{head} |", tail] if marker else [value]


SCHEME_LABELS: dict[str, str] = {
    "CRN": "السجل التجاري",
    "MOM": "رخصة وزارة الشؤون البلدية والقروية والإسكان",
    "MLS": "رخصة وزارة الموارد البشرية والتنمية الاجتماعية",
    "700": "الرقم الموحد (700)",
    "SAG": "رخصة وزارة الاستثمار",
    "OTH": "معرّف آخر",
    # buyer-side codes, BR-KSA-14
    "TIN": "الرقم الضريبي",
    "NAT": "الهوية الوطنية",
    "GCC": "معرّف خليجي",
    "IQA": "رقم الإقامة",
    "PAS": "رقم الجواز",
}


#: Arabic letters, the letters of a word that has a direction of its own.
ARABIC_CHAR = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def is_mixed_identifier(value: str) -> bool:
    """An identifier that mixes Arabic letters with digits and hyphens — `فاتورة-2026-0001`.

    This is the ONE measured shape the two readers disagree about in opposite directions, so the rule
    and the declaration that depends on it must be the same predicate. A digit AND a hyphen are both
    required: `شركة-الاختبار` is Arabic with a hyphen and no digit, was never measured, and must not
    inherit a limit declared for something else.
    """
    return (" " not in value and "-" in value
            and bool(ARABIC_CHAR.search(value)) and bool(re.search(r"[0-9]", value)))


def scheme_label(code: str | None) -> str:
    """The Arabic name of one `@schemeID`, or a neutral one for a code outside the table.

    ONE function: the card prints it and the assertion expects it, so a code the table does not carry
    (the README allows it to be printed as it comes) cannot make the gate disagree with the page.
    """
    return SCHEME_LABELS.get(code or "") or (f"معرّف ({code})" if code else "معرّف")
