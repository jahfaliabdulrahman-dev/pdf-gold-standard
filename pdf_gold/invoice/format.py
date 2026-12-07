"""How one value becomes the characters on the page — the single source both the template and the
expectation table read.

It lives here, below `html` and below `expected`, because the gate is only honest if it asks the same
function the page asked. When the printed form of a money cell was spelled twice (once in `html` for
the ink, once in `expected` for the assertion) the two could drift apart in silence, and the gate would
blame the reader for a change made in the template.
"""
from __future__ import annotations

import re
import unicodedata

from .fields import NOTE_KINDS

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


#: The document's TITLE, one per `(kind, mode)`. This is `BT-3`'s rule: the Data Dictionary forbids
#: printing the CODE and requires the TYPE in the title (row 9, cell V/W: «The invoice type -not the
#: code- will be printed in the title»). It is also the one place the four note titles exist — the
#: template, the XMP, the assertion table and the gate all read THIS map, so a title edited here moves
#: everything that must agree and nothing that must not.
DOCUMENT_TITLE: dict[tuple[str, str], str] = {
    ("invoice", "standard"): "فاتورة ضريبية",
    ("invoice", "simplified"): "فاتورة ضريبية مبسطة",
    ("credit", "standard"): "إشعار دائن للفاتورة الضريبية",
    ("credit", "simplified"): "إشعار دائن للفاتورة الضريبية المبسطة",
    ("debit", "standard"): "إشعار مدين للفاتورة الضريبية",
    ("debit", "simplified"): "إشعار مدين للفاتورة الضريبية المبسطة",
}

def xmp_title(kind: str, mode: str, invoice_id: str) -> str:
    """The title the METADATA carries — ONE construction, two shapes, and the reason for each.

    A NOTE carries the title the page prints (`DOCUMENT_TITLE`), then the mode and the number: editing a
    title moves the page and the metadata together instead of leaving the metadata on the old wording.

    An INVOICE keeps the exact string `main` wrote (`فاتورة ضريبية` + the mode + the number, without the
    word `مبسطة`). F3a's constraint is that a 388's metadata does not move, and it was compared byte for
    byte against `b35a799`; aligning the two shapes is a deliberate follow-up, not a side effect of
    adding notes. The difference is a fact about this branch, so it is written here and in the README
    rather than left for a reader to discover.
    """
    if is_note(kind):
        return f"{DOCUMENT_TITLE[(kind, mode)]} {mode} {invoice_id}"
    return f"فاتورة ضريبية {mode} {invoice_id}"


#: The VALUE of the "type" row: `نوع الفاتورة` for an invoice, `نوع الإشعار` for a note.
DOCUMENT_TYPE_LABEL: dict[tuple[str, str], str] = {
    ("invoice", "standard"): "قياسية",
    ("invoice", "simplified"): "مبسطة",
    ("credit", "standard"): "إشعار دائن قياسي",
    ("credit", "simplified"): "إشعار دائن مبسط",
    ("debit", "standard"): "إشعار مدين قياسي",
    ("debit", "simplified"): "إشعار مدين مبسط",
}

#: The heading over the key/value block, and the two labels the notes add. One map, because the
#: assertion table has to know the same words the page prints.
#: TWO rows, not three: the words change with the SHAPE (invoice or note), and a fourth kind of note
#: inherits the note row instead of duplicating it. The three maps below are projections of this table
#: keyed by the kind, so no Arabic string is written twice and a new kind is one entry in `NOTE_KINDS`.
#: (`DOCUMENT_TITLE` and `DOCUMENT_TYPE_LABEL` stay two-dimensional on purpose: the title and the type's
#: VALUE change with the mode as well.)
_KIND_WORDS: dict[str, tuple[str, str, str]] = {  # (section heading, id label, type label)
    "invoice": ("بيانات الفاتورة", "رقم الفاتورة", "نوع الفاتورة"),
    "note": ("بيانات الإشعار", "رقم الإشعار", "نوع الإشعار"),
}


def _kind_words(kind: str) -> tuple[str, str, str]:
    """The three kind-only words, asked of `fields.NOTE_KINDS` — the one list of what a note is."""
    return _KIND_WORDS["note" if kind in NOTE_KINDS else "invoice"]


SECTION_LABEL = {kind: _kind_words(kind)[0] for kind in ("invoice", *NOTE_KINDS)}
ID_LABEL = {kind: _kind_words(kind)[1] for kind in ("invoice", *NOTE_KINDS)}
TYPE_LABEL = {kind: _kind_words(kind)[2] for kind in ("invoice", *NOTE_KINDS)}
REFERENCE_LABEL = "رقم الفاتورة المرجعية"
REASON_LABEL = "سبب إصدار الإشعار"

#: `BT-25` is `1..n` and `KSA-10` is `0..*`: the separators are the template's decoration and live here
#: so the page and the expectation cannot disagree about them.
REFERENCE_SEPARATOR = "، "
REASON_SEPARATOR = "؛ "


def is_note(kind: str) -> bool:
    """A credit or debit note — the two kinds that carry a billing reference and a reason.

    `fields.NOTE_KINDS` is the one list; this predicate is how the presentation asks it, so the parser,
    the template and the tests cannot drift into three different spellings of the same question.
    """
    return kind in NOTE_KINDS


def first_strong_is_latin(value: str) -> bool:
    """True when the first character with a bidi class of its own is Latin, and Arabic follows it.

    This is the shape that decides whether a reader hands a bilingual cell back in the order it was
    written: with an Arabic first half the cell copies exactly in both readers, with a Latin first half
    both readers can return the halves swapped (measured on the four official notes: `note.reason`).
    The predicate is written on the CHARACTER CLASSES, not on a document name, so a new document with a
    Latin-led value inherits the declaration honestly. `copy_limits` names it for `note.reason`; the
    item-name declaration (`line1.row`) is the sibling `bilingual-line` predicate, which asks the same
    question of a value that always starts with its label.
    """
    seen_latin = False
    for ch in value:
        bidi = unicodedata.bidirectional(ch)
        if bidi == "L":
            seen_latin = True
        elif bidi in ("R", "AL"):
            return seen_latin
    return False
