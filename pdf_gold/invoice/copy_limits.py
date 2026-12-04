"""The copy limits we have MEASURED, declared one field at a time.

`scripts/invoice_text_measure.py` compares, for every printed field, the XML's string with the line each
reader hands back, and names the difference (`reversed-words`, `reversed-groups`, `reordered`, `mangled`).

A limit is only legitimate once it is named here. The gate fails on any failing field this list does not
carry, and it fails on a line this list carries that no longer fails — a stale excuse is as bad as a hidden
one. The certificate prints the list with the expected value filled in from the model, so the reader of a
certificate sees the raw fact rather than a footnote.

`reader` is one of `pdfium` (what CI can see) or `pdfkit` (what Preview on macOS shows).
"""
from __future__ import annotations

import re

from .html import RIYAL, money

#: Filled from `scripts/invoice_text_measure.py`, one entry per (reader, field) that really fails.
DECLARED_LIMITS: list[dict[str, str]] = [
    {"reader": "pdfium", "field": "buyer.name", "got_class": "reordered", "scope": "corpus"},
    {"reader": "pdfium", "field": "currency", "got_class": "reordered", "scope": "corpus"},
    {"reader": "pdfium", "field": "invoice.id", "got_class": "mangled", "scope": "corpus"},
    {"reader": "pdfium", "field": "invoice.id", "got_class": "reversed-groups", "scope": "samples"},
    {"reader": "pdfium", "field": "line1.row", "got_class": "mangled", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address", "got_class": "reversed-groups", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.identifier", "got_class": "reversed-groups", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.name", "got_class": "reordered", "scope": "corpus"},
    {"reader": "pdfkit", "field": "line1.row", "got_class": "mangled", "scope": "corpus"},
    {"reader": "pdfkit", "field": "line2.row", "got_class": "mangled", "scope": "samples"},
    {"reader": "pdfkit", "field": "seller.address", "got_class": "reversed-groups", "scope": "corpus"},
    {"reader": "pdfkit", "field": "seller.identifier", "got_class": "reversed-groups", "scope": "corpus"},
]


def printed_fields(inv) -> list[tuple[str, str]]:
    """(field, the text the page must show) in reading order — the ONE definition of what is asserted.

    Built from the model only, never from the template: a template that prints the wrong thing must fail the
    gate, not define the expectation.
    """
    out: list[tuple[str, str]] = [("seller.name", inv.seller.registration_name or "")]
    parts = [x for x in (inv.seller.building_number, inv.seller.street, inv.seller.district, inv.seller.city)
             if x]
    out.append(("seller.address", "، ".join(parts)))
    out.append(("invoice.id", f"رقم الفاتورة {inv.invoice_id}"))
    out.append(("issue.date", f"تاريخ الإصدار {inv.issue_date}"))
    if inv.issue_time:
        out.append(("issue.time", f"وقت الإصدار {inv.issue_time}"))
    out.append(("seller.vat", f"الرقم الضريبي للبائع {inv.seller.vat_number}"))
    if inv.seller.party_id:
        out.append(("seller.identifier", f"السجل التجاري للبائع {inv.seller.party_id}"))
    if inv.buyer is not None:
        out.append(("buyer.name", inv.buyer.registration_name or ""))
        if inv.buyer.party_id:
            out.append(("buyer.identifier", f"السجل التجاري للمشتري {inv.buyer.party_id}"))
    out.append(("currency", f"العملة {inv.currency}"))
    for line in inv.lines:
        cells = [str(line.index)]
        if line.name:
            cells.append(line.name)
        cells += [line.quantity or "", money(line.unit_price.value), RIYAL]
        if inv.mode == "standard":
            cells += [money(line.line_extension.value), RIYAL, money(line.vat_amount.value), RIYAL]
        else:
            cells += [money(line.amount_incl_vat.value), RIYAL]
        out.append((f"line{line.index}.row", " ".join(cells)))
    if inv.totals.payable is not None:
        out.append(("totals.payable", f"المستحق {money(inv.totals.payable.value)} {RIYAL}"))
    return out


def expected_value(inv, field: str) -> str | None:
    """The string the page must show for a field name, read back out of the model."""
    simple = {
        "seller.name": lambda: inv.seller.registration_name,
        "seller.address": lambda: "، ".join(
            x for x in (inv.seller.building_number, inv.seller.street, inv.seller.district, inv.seller.city) if x
        ),
        "invoice.id": lambda: inv.invoice_id,
        "issue.date": lambda: inv.issue_date,
        "issue.time": lambda: inv.issue_time,
        "seller.vat": lambda: inv.seller.vat_number,
        "seller.identifier": lambda: inv.seller.party_id,
        "buyer.name": lambda: inv.buyer.registration_name if inv.buyer else None,
        "buyer.identifier": lambda: inv.buyer.party_id if inv.buyer else None,
        "currency": lambda: inv.currency,
        "totals.payable": lambda: inv.totals.payable.value if inv.totals.payable else None,
    }
    if field in simple:
        return simple[field]()
    for name, text in printed_fields(inv):
        if name == field:
            return text
    return None


def declaration_lines(inv) -> list[str]:
    """`text copy · {reader} · {field} · expected {value!r} · got_class {class}`."""
    grouped: dict[tuple[str, str], set[str]] = {}
    for item in DECLARED_LIMITS:
        grouped.setdefault((item["reader"], item["field"]), set()).add(item["got_class"])
    lines = []
    for (reader, field), classes in sorted(grouped.items()):
        value = expected_value(inv, field)
        if value is None:
            continue                     # the field is not in this document: there is nothing to copy
        lines.append(f"text copy · {reader} · {field} · expected {value!r} · "
                     f"got_class {'|'.join(sorted(classes))}")
    return lines
