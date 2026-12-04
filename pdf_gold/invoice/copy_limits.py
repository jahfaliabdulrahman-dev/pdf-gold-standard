"""The copy limits we have MEASURED, declared one field at a time.

`scripts/invoice_text_measure.py` compares every printed XML element with what each reader hands back,
and names the difference (`reversed-words`, `reordered`, `ambiguous`, `missing`, `mangled`).

A limit is only legitimate once it is named here. The gate fails on any failing field this list does
not carry, and it fails on a line this list carries that no longer fails — a stale excuse is as bad as
a hidden one. The certificate prints the list with the expected value filled in from the model, and
ONLY for the values the entry says it is about: a limit declared for `فاتورة-2026-0001` must not be
printed on an invoice whose number is `INV-2026-001`.

`reader` is one of `pdfium` (what CI can see) or `pdfkit` (what Preview on macOS shows).
"""
from __future__ import annotations

from .format import is_mixed_identifier

#: Filled from `scripts/invoice_text_measure.py`, one entry per (reader, field, class, when) that really fails.
#:
#: One entry, and it is the assignment's §4-1c case: an identifier that mixes Arabic letters with digits
#: and hyphens. Seven constructs were measured in BOTH readers — the two the assignment mandates first
#: (`dir=ltr` with LRM around each hyphen; the boundary marks `fix_text_layer.direction_marks` adds) and
#: five more (two spans, two `<bdi>`s, `<bdo dir=rtl>`, `unicode-bidi: embed`, marks inside the RTL run).
#: Not one is correct in both, and the same construct flips with the rest of its line: `dir=ltr` with LRM
#: came back right in both readers when a `[tag]` preceded it on the line and right in only one when it
#: stood alone. That is PDFium's design — one direction decision per line, taken by counting segments
#: (`core/fxcrt/fx_bidi.cpp:79-91,104`) — so the outcome depends on the line, not on the value's markup.
#:
#: The template therefore prints the segmented form, which is the shape that works in PDFium: Chrome, Edge
#: and Android are PDFium, and it is the reader the authority's portal and the customer's phone use. The
#: PDFKit difference is declared here with the exact predicate below, never for a Latin identifier, which
#: copies exactly in both readers.
DECLARED_LIMITS: list[dict[str, str]] = [
    {"reader": "pdfkit", "field": "invoice.id", "got_class": "reordered", "when": "mixed-arabic-identifier"},
]

#: The predicates a declaration's `when` may name. A declaration without one applies to nothing.
WHEN = {"mixed-arabic-identifier": is_mixed_identifier}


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
        if not predicate(value):
            continue                     # the document prints a value this limit was never measured on
        lines.append(f"text copy · {reader} · {field} · expected {value!r} · "
                     f"got_class {'|'.join(sorted(classes))}")
    return lines
