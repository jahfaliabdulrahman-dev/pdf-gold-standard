"""What the page must show, one printed XML element at a time — the ONE definition of the assertion.

This lives in the package, not in `scripts/invoice_text_measure.py`, because two consumers need it and
neither is the measurement script: the certificate fills its `limitations_applied` from it
(`copy_limits.declaration_lines`) and the gate judges against it. A package that imports a script to
know what it is supposed to print has the dependency backwards, and it works only while something else
happens to have put `scripts/` on `sys.path`.

The table is built from the MODEL only, never from the template: a template that prints the wrong thing
must fail the gate, not define the expectation.
"""
from __future__ import annotations

from dataclasses import dataclass

from .html import RIYAL, money


@dataclass(frozen=True)
class Assertion:
    """One thing the page must show.

    `value`    one element's printed text               `فاتورة-2026-0001`
    `labelled` a template label and one element         `المستحق 1,150.00 ⃁`
    `part`     one half of a bilingual cell             `service Consulting`
    `row`      every cell of one line, in order         index, name, quantity, amounts…

    `part` exists for the half of a bilingual description that shares its line with the numeric cells:
    it is not a window of its own, so it is judged by presence AND by order against its sibling.
    """

    field: str
    expected: str
    kind: str = "value"
    cells: tuple[tuple[str, str], ...] = ()


def riyal_amount(el) -> str:
    """The printed form of one monetary element: the XML string, comma-grouped, then the riyal sign.

    One space, from this one place. The sign is decoration the template adds around the XML's string,
    so a cell is asserted with it (the design decision of 3 December prints it) while the number inside
    it is still the XML's own characters.
    """
    return f"{money(el.value)} {RIYAL}" if el is not None else ""


def parts(value: str | None) -> list[str]:
    """Split a bilingual value on the LITERAL ` | `; nothing else is a separator."""
    if not value:
        return []
    head, marker, tail = value.partition(" | ")
    return [f"{head} |", tail] if marker else [value]


def assertions(inv) -> list[Assertion]:
    """Every assertion the page must satisfy, in the order the model carries them."""
    out: list[Assertion] = [Assertion("seller.name", inv.seller.registration_name or "")]

    # the four address elements the assignment names, each by itself and in this order. No comma is
    # asserted: it is the template's decoration, and U+060C is bidi class CS — weak — so it cannot be
    # made to stay on one side of a digits-only part (measured mirrored); the template prints the parts
    # as separate lines instead.
    for name, value in (("building", inv.seller.building_number), ("street", inv.seller.street),
                        ("district", inv.seller.district), ("city", inv.seller.city)):
        if value:
            out.append(Assertion(f"seller.address.{name}", value))

    out.append(Assertion("invoice.id", inv.invoice_id))
    out.append(Assertion("issue.date", f"تاريخ الإصدار {inv.issue_date}", "labelled"))
    if inv.issue_time:
        out.append(Assertion("issue.time", f"وقت الإصدار {inv.issue_time}", "labelled"))
    out.append(Assertion("seller.vat", f"الرقم الضريبي للبائع {inv.seller.vat_number}", "labelled"))
    if inv.seller.party_id:
        out.append(Assertion("seller.identifier", inv.seller.party_id))
    if inv.buyer is not None:
        out.append(Assertion("buyer.name", inv.buyer.registration_name or ""))
        if inv.buyer.party_id:
            out.append(Assertion("buyer.identifier", inv.buyer.party_id))
        if inv.buyer.vat_number:
            out.append(Assertion("buyer.vat", f"الرقم الضريبي للمشتري {inv.buyer.vat_number}", "labelled"))
    out.append(Assertion("currency", inv.currency))

    for line in inv.lines:
        # the cells exactly as the template prints them: the model's strings, comma-grouped, each
        # monetary cell carrying the riyal sign its `amount()` call adds
        cells = [(f"line{line.index}.index", str(line.index))]
        if line.name:
            cells.append((f"line{line.index}.name", line.name))
        cells.append((f"line{line.index}.quantity", line.quantity or ""))
        cells.append((f"line{line.index}.unit_price", riyal_amount(line.unit_price)))
        if inv.mode == "standard":
            cells.append((f"line{line.index}.extension", riyal_amount(line.line_extension)))
            cells.append((f"line{line.index}.vat", riyal_amount(line.vat_amount)))
        else:
            cells.append((f"line{line.index}.amount_incl", riyal_amount(line.amount_incl_vat)))
        cells = [(name, text) for name, text in cells if text]
        out.append(Assertion(f"line{line.index}.row", " ".join(text for _name, text in cells), "row",
                             tuple(cells)))
        # each half of a bilingual description, in order — a cell is not one contiguous window
        for n, part in enumerate(parts(line.name), 1):
            out.append(Assertion(f"line{line.index}.desc{n}", part, "part"))

    if inv.totals.payable is not None:
        out.append(Assertion("totals.payable", f"المستحق {riyal_amount(inv.totals.payable)}", "labelled"))
    return out
