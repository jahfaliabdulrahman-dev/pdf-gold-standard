"""The copy limits we have MEASURED, declared one field at a time.

`scripts/invoice_text_measure.py` compares every printed XML element with what each reader hands back,
and names the difference (`reordered`, `reversed-words`, `reversed-groups`, `missing`, `mangled`,
`extra-text`).

A limit is only legitimate once it is named here. The gate fails on any failing field this list does not
carry, and it fails on a line this list carries that no longer fails — a stale excuse is as bad as a
hidden one. `reader` is one of `pdfium` (Chrome, Edge, Android — and what CI can see) or `pdfkit`
(Preview on macOS and iOS).

**Why these and not a template change.** The page's SHAPE is the owner's: one visible line per value, the
facts as label/value rows, `MAX_LINES = 9`. A bilingual value on one line is a line with two strong
directions, and PDFium decides one direction per line by COUNTING segments (`core/fxcrt/fx_bidi.cpp`,
`nR2L > nL2R`, then the whole segment list is reversed at `:104`) — so the outcome depends on the line,
not on the value's markup. The measurement below is what that costs: every field that still copies wrong
is listed here instead of being hidden behind a re-shaped page.
"""
from __future__ import annotations

from .format import halves, is_mixed_identifier

#: Filled from `scripts/invoice_text_measure.py`, one entry per (reader, field, class) that really fails.
#:
#: The numbers are the 8-document run the README carries (6 corpus + 2 authority samples). `when` says
#: which documents the limit is about, so a certificate never prints a limit for a value it was not
#: measured on: `always` is used only for fields that failed on EVERY document that printed them.
#: `scope` says where the class was OBSERVED: `corpus` entries are the ones the gate can re-measure and
#: must see again, `samples` entries were seen only on the authority's two samples — the gate does not see
#: those, so it must not claim to have checked them (that caveat is printed in the README, not hidden).
DECLARED_LIMITS: list[dict[str, str]] = [
    # ---- PDFium, observed on the six corpus documents (the gate's own set)
    {"reader": "pdfium", "field": "seller.name", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.name", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "currency", "got_class": "reversed-words", "when": "always", "scope": "corpus"},
    # EVERY invoice number copies wrong in PDFium, Latin ones included: `INV-2026-001` came back
    # `-2026-001INV` on `standard-latin-id`. The predicate said `bilingual-or-mixed`, so the certificate
    # stayed silent for exactly the documents that fail — a hidden footnote. It is `always` now, and the
    # gate refuses a declaration whose `when` does not cover the document it is failing on.
    {"reader": "pdfium", "field": "invoice.id", "got_class": "mangled", "when": "always", "scope": "corpus"},
    # The row's cells are now separated by real spaces (0041e93 repaired the space the span had renamed), so
    # the failure is no longer a reflow of glued tokens: the whole row comes back MIRRORED (the R segment count
    # wins on that line, `fx_bidi.cpp:102-106` reverses the segment list once), and a mirrored row cannot be
    # tiled by a token window at all — the classifier names that `missing`. Measured on the same eight
    # documents: `mangled` 6/6 before the space repair, `missing` 6/6 after it, and the two authority samples
    # (a shorter row) copy exactly. Nothing about the page changed; the class is what changed.
    {"reader": "pdfium", "field": "line1.row", "got_class": "missing", "when": "bilingual-line", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.building", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.street", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.district", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.city", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.postal", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.country", "got_class": "mangled", "when": "always", "scope": "corpus"},
    # ---- PDFKit, same six documents: the address is the only thing it copies wrong there
    {"reader": "pdfkit", "field": "seller.address.building", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.address.street", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.address.district", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.address.city", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.address.postal", "got_class": "mangled", "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.address.country", "got_class": "mangled", "when": "always", "scope": "corpus"},
    # the label carries a parenthesised code (`الرقم الموحد (700)`): in an RTL line the brackets mirror,
    # so the label comes back as `)700(`. Only that label — a CRN or a licence label has no brackets.
    {"reader": "pdfium", "field": "seller.identifier", "got_class": "reordered",
     "when": "parenthesised-scheme", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.building", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfium", "field": "seller.address.street", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfium", "field": "seller.address.district", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfium", "field": "seller.address.city", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfium", "field": "seller.address.postal", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfium", "field": "seller.address.country", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.building", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.street", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.district", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.city", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.postal", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address.country", "got_class": "reordered",
     "when": "always", "scope": "samples"},
    # ---- seen ONLY on the two authority samples: the same field, a different defect on that page
    {"reader": "pdfium", "field": "invoice.id", "got_class": "reversed-groups",
     "when": "always", "scope": "samples"},
]

#: The predicates a declaration's `when` may name.
WHEN = {
    "always": lambda inv, value: True,
    "mixed-arabic-identifier": lambda inv, value: is_mixed_identifier(value),
    # the number mixes scripts (or carries Arabic and digits) and the line therefore has two directions
    "bilingual-or-mixed": lambda inv, value: len(halves(value)) == 2 or is_mixed_identifier(value),
    # a line item whose description is bilingual: the one row-level limit, and only on those documents
    "bilingual-line": lambda inv, value: any(len(halves(line.name or "")) == 2 for line in inv.lines),
    # a scheme label the table prints with brackets around the code, e.g. `الرقم الموحد (700)`
    "parenthesised-scheme": lambda inv, value: "(" in value,
}


def declaration_lines(inv) -> list[str]:
    """`text copy · {reader} · {field} · expected {value!r} · got_class {class}` for the values it is about."""
    from .expected import assertions

    expected: dict[str, str] = {}
    for item in assertions(inv):
        expected.setdefault(item.field, item.expected)

    grouped: dict[tuple[str, str, str], set[str]] = {}
    for item in DECLARED_LIMITS:
        grouped.setdefault((item["reader"], item["field"], item["when"]), set()).add(item["got_class"])
    lines = []
    for (reader, field, when), classes in sorted(grouped.items()):
        value = expected.get(field)
        if value is None:
            continue                     # the field is not in this document: there is nothing to copy
        predicate = WHEN.get(when)
        if predicate is None:
            raise ValueError(f"a declared limit names an unknown predicate: {when!r}")
        if not predicate(inv, value):
            continue                     # the document prints a value this limit was never measured on
        lines.append(f"text copy · {reader} · {field} · expected {value!r} · "
                     f"got_class {'|'.join(sorted(classes))}")
    return lines
