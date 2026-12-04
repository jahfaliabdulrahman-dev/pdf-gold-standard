"""The copy limits we have MEASURED, declared one field at a time.

`scripts/invoice_text_measure.py` compares every printed XML element with what each reader hands back,
and names the difference (`reversed-words`, `reordered`, `ambiguous`, `missing`, `mangled`).

A limit is only legitimate once it is named here. The gate fails on any failing field this list does
not carry, and it fails on a line this list carries that no longer fails — a stale excuse is as bad as
a hidden one. The certificate prints the list with the expected value filled in from the model, so the
reader of a certificate sees the raw fact rather than a footnote.

`reader` is one of `pdfium` (what CI can see) or `pdfkit` (what Preview on macOS shows).
"""
from __future__ import annotations

#: Filled from `scripts/invoice_text_measure.py`, one entry per (reader, field, class, scope) that really fails.
#:
#: One entry, and it is the assignment's §4-1c case: an identifier that mixes Arabic letters with digits
#: and hyphens. Both readers can copy it, but never with the same markup — the segmented form
#: (`<span dir=rtl>فاتورة</span><span dir=ltr>-2026-0001</span>`) copies right in PDFium and reversed in
#: PDFKit, and the single `dir=auto` form copies right in PDFKit and reversed in PDFium. Four constructs
#: were measured (segmented spans, two `<bdi>`s, `<bdo dir=rtl>`, `unicode-bidi: embed`): each repaired
#: exactly one reader. The template prints the segmented form because PDFium is Chrome, Edge and Android
#: and it is the reader the gate can see; the PDFKit difference is declared here with its exact scope.
#: It is NOT declared for a Latin identifier, which copies exactly in both readers.
DECLARED_LIMITS: list[dict[str, str]] = [
    {"reader": "pdfkit", "field": "invoice.id", "got_class": "reordered", "scope": "corpus"},
]


def declaration_lines(inv) -> list[str]:
    """`text copy · {reader} · {field} · expected {value!r} · got_class {class}`."""
    from invoice_text_measure import assertions

    expected: dict[str, str] = {}
    for item in assertions(inv):
        expected.setdefault(item.field, item.expected)

    grouped: dict[tuple[str, str], set[str]] = {}
    for item in DECLARED_LIMITS:
        grouped.setdefault((item["reader"], item["field"]), set()).add(item["got_class"])
    lines = []
    for (reader, field), classes in sorted(grouped.items()):
        value = expected.get(field)
        if value is None:
            continue                     # the field is not in this document: there is nothing to copy
        lines.append(f"text copy · {reader} · {field} · expected {value!r} · "
                     f"got_class {'|'.join(sorted(classes))}")
    return lines
