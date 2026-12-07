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
from typing import TYPE_CHECKING

from .fields import NOTE_KINDS

if TYPE_CHECKING:                       # the model imports `fields`, never this module; a runtime import
    from .model import Invoice          # here would close the cycle the lazy `profile` property avoids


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
#: code- will be printed in the title»). It is also the one place the four note titles exist —
#: `document_title` is the ONE selector the template, XMP, assertion table and gate call; production
#: never indexes this map directly, so a title edited here moves every reader that must agree.
#:
#: The SIX keys are the `(kind, mode)` pairs the Data Dictionary has status columns for. `386` is NOT a
#: seventh key: it is an invoice (same layout, same field obligations) with a different BT-3, and its
#: title lives in `PREPAYMENT_TITLE` below. `document_title` is the ONE function that selects among
#: them; no production caller indexes this map directly.
DOCUMENT_TITLE: dict[tuple[str, str], str] = {
    ("invoice", "standard"): "فاتورة ضريبية",
    ("invoice", "simplified"): "فاتورة ضريبية مبسطة",
    ("credit", "standard"): "إشعار دائن للفاتورة الضريبية",
    ("credit", "simplified"): "إشعار دائن للفاتورة الضريبية المبسطة",
    ("debit", "standard"): "إشعار مدين للفاتورة الضريبية",
    ("debit", "simplified"): "إشعار مدين للفاتورة الضريبية المبسطة",
}

#: `386` — the prepayment invoice (Implementation Standard v1.2 §11.2.1: `386 Prepayment Invoice`, with
#: subtypes `01` and `02`; §9.5: «An invoice representing the prepayment must use the invoice type code
#: as '386'»). The Arabic wording is the authority's own term (الإرشادات التفصيلية: «فاتورة الدفعة
#: المقدمة»), not a translation of my own; there is no published 386 PDF whose title could be quoted.
PREPAYMENT_TITLE: dict[str, str] = {
    "standard": "فاتورة الدفعة المقدمة",
    "simplified": "فاتورة الدفعة المقدمة المبسطة",
}

#: Data Dictionary row 10, cell V: «For Self-billed invoices, it should be marked as "Self-billed Tax
#: Invoice" on human readable form in the title». The Arabic string is ZATCA's own PDF for
#: `Data/Samples/PDF-A3/Self-billing invoice.pdf` — «فاتورة ذاتية ضريبية» — verbatim.
SELF_BILLED_TITLE = "فاتورة ذاتية ضريبية"
#: The composition for a self-billed `386`. The SDK accepts it (0100001 + 386 ⇒ PASSED), but there is
#: no authority PDF to quote; it is derived from the two strings above and recorded as inferred (مرجّح).
SELF_BILLED_PREPAYMENT_TITLE = f"{SELF_BILLED_TITLE} للدفعة المقدمة"
#: The string `main` wrote into a `388`'s metadata, without the mode's word (`مبسطة` is absent even in
#: simplified mode). A named constant, so the compatibility branch does not spell a second literal.
XMP_INVOICE_TITLE_388 = "فاتورة ضريبية"


def is_prepayment(kind: str, type_code: str) -> bool:
    """`386` — a prepayment invoice is the invoice layout with a different `BT-3`, not a seventh profile."""
    return kind == "invoice" and type_code == "386"


def is_self_billed(kind: str, mode: str, transaction_code: str) -> bool:
    """KSA-2 position 7 (`B`) — the authority's self-billing flag, and only where it is legal.

    `BR-KSA-06` (NNPNESB) names position 7 `Self billed invoice`; position 6 (`S`) is the SUMMARY flag, so
    `388 + KSA-2(S=1)` is a summary invoice, never a self-billed one.

    Restricted to `invoice` in `standard` mode:
      · §5.3 — self-billing is B2B only, and `BR-KSA-31` refuses it on a simplified invoice (02);
      · Data Dictionary row 10 puts the title instruction in the STANDARD visibility column (V) and
        leaves the simplified one (W) as bare `Not Required`;
      · §5.3 calls it a property of the invoice, not of a credit/debit note.

    A 7-digit code is what `parse.TRANSACTION_CODE` accepts; the length guard keeps this function total
    for any caller that has not gone through the parser.
    """
    return (kind == "invoice" and mode == "standard"
            and len(transaction_code) == 7 and transaction_code[6] == "1")


def document_title(inv: "Invoice") -> str:
    """The title the PAGE prints — one construction for the page, the XMP and the assertion table.

    `BT-3` selects the type, not the code (DD row 9): `388` keeps `DOCUMENT_TITLE`, `386` reads
    `PREPAYMENT_TITLE`, and the self-billing flag marks the title of a standard invoice. A `388` with
    `B=0` returns exactly the string `main` wrote (`فاتورة ضريبية` + the mode's word), so its page and
    metadata do not move; the new strings exist only for the types F3c adds.
    """
    self_billed = is_self_billed(inv.kind, inv.mode, inv.transaction_code)
    if is_prepayment(inv.kind, inv.type_code):
        return SELF_BILLED_PREPAYMENT_TITLE if self_billed else PREPAYMENT_TITLE[inv.mode]
    if self_billed:
        return SELF_BILLED_TITLE
    return DOCUMENT_TITLE[(inv.kind, inv.mode)]


def document_tag(inv: "Invoice") -> str:
    """The English noun the XMP description names — the SAME set of branches the title prints, one place.

    A kind outside the three the model carries is a build failure here, not a guess: `inv.kind` is a
    `Literal` the parser produces. The embedded file's `/Desc` keeps its own `(kind, mode)` contract:
    a 386 is still an e-invoice there, and the payload carries the BT-3 itself.
    """
    if inv.kind == "credit":
        return "credit note"
    if inv.kind == "debit":
        return "debit note"
    self_billed = is_self_billed(inv.kind, inv.mode, inv.transaction_code)
    if is_prepayment(inv.kind, inv.type_code):
        return "self-billed prepayment tax invoice" if self_billed else "prepayment tax invoice"
    return "self-billed tax invoice" if self_billed else "tax invoice"


def document_type(inv: "Invoice") -> str:
    """The presentation type, for the certificate: `prepayment` is a 386; every other kind is itself."""
    return "prepayment" if is_prepayment(inv.kind, inv.type_code) else inv.kind


def document_description(inv: "Invoice") -> str:
    """The XMP description. For a `388` it is byte-identical to `main`'s sentence."""
    return (f"ZATCA {inv.mode} {document_tag(inv)} rendered from the UBL 2.1 XML supplied by the issuer")


def xmp_title(inv: "Invoice") -> str:
    """The title the METADATA carries — ONE construction, with ONE byte-for-byte exception.

    It takes the MODEL, not `(kind, mode, id)`: a caller that passed only the triple would silently
    lose the BT-3 and the self-billing flag, and the metadata would disagree with the page.

    A `388` with `B=0` keeps EXACTLY the string `main` wrote — `فاتورة ضريبية {mode} {id}`, without the
    word `مبسطة` even in simplified mode. That asymmetry between the page title (`فاتورة ضريبية مبسطة`)
    and the XMP title is a documented F3a constraint (a 388's metadata does not move), not a second
    construction: `test_invoice_parse` asserts both the page title and this exact XMP string. A 386 and
    a self-billed 388 carry the new title, because their metadata must name their type.
    """
    if inv.kind == "invoice" and inv.type_code == "388" and not is_self_billed(
            inv.kind, inv.mode, inv.transaction_code):
        return f"{XMP_INVOICE_TITLE_388} {inv.mode} {inv.invoice_id}"
    return f"{document_title(inv)} {inv.mode} {inv.invoice_id}"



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
