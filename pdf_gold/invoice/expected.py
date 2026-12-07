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

from .format import (
    DOCUMENT_TYPE_LABEL,
    REASON_LABEL,
    REASON_SEPARATOR,
    REFERENCE_LABEL,
    REFERENCE_SEPARATOR,
    TYPE_LABEL,
    document_title,
    is_note,
    printed_amount,
    scheme_label,
)


@dataclass(frozen=True)
class Assertion:
    """One thing the page must show.

    `value`    one element's printed text, alone on the page   `فاتورة-2026-0001`
    `labelled` a template label and one element, one window    `المستحق 1,150.00 ⃁`
    `sub`      one element, inside the BLOCK that carries it   `شارع الاختبار` in the address block
    `row`      every cell of one line, in order                index, name, quantity, amounts…

    `sub` is a BLOCK, not a line: the party card prints its six address elements joined by `،` and the
    card's width wraps them onto two or three lines (measured: three, on every corpus document, in both
    readers), so the unit is the shortest window of 1..3 consecutive lines that carries the elements in
    order. A part that moved OUT of that block is not the same address any more — which is why the
    measurement is `scripts/invoice_text_measure.find_in_block` and not a page-wide search.

    The bilingual description is asserted through its row, not as a separate `part`: a half of a cell is
    not a window of its own, and asserting it by presence alone would pass a description that moved to
    another row. The row's cells are the smallest thing that can be wrong on its own.
    """

    field: str
    expected: str
    kind: str = "value"
    cells: tuple[tuple[str, str], ...] = ()
    times: int = 1                  # how many places the design prints it; every one must be exact


def _ident(party) -> str:
    """The card's identifier line: the scheme's label, then the value, on one baseline."""
    return f"{scheme_label(party.scheme_id)} {party.party_id}"


def assertions(inv) -> list[Assertion]:
    """Every assertion the page must satisfy, in the order the model carries them."""
    # the seller's name is in the header AND in the party card — two copies, so two must be exact
    out: list[Assertion] = [Assertion("seller.name", inv.seller.registration_name or "", times=2)]

    # The card prints the address as ONE comma-separated run, but at the card's width it WRAPS onto two or
    # three lines, so each element is asserted inside that BLOCK (`sub`) and never as a window of its own:
    # the block is the smallest unit the reader agrees on, and a part that moved out of it is not the same
    # address any more. The comma is not asserted: U+060C is bidi class CS (weak) and lands on whichever
    # side the line's direction puts it, which is the template's decoration and not the data.
    #
    # BOTH party cards, because the owner's condition is «البائع والمشتري معًا إن وجد»: the buyer's card is
    # printed by the same template, and the buyer's tail is where the defect was worst (a narrow column wraps
    # `SA ،12222` onto a line of its own). Measured on the eight documents: PDFKit exact 7/7, PDFium
    # `reordered` 7/7 — so the assertion holds for the reason it was written, and PDFium's share is declared.
    for party, prefix in ((inv.seller, "seller"), (inv.buyer, "buyer")):
        if party is None:
            continue
        for name, value in (("building", party.building_number), ("street", party.street),
                            ("district", party.district), ("city", party.city),
                            ("postal", party.postal_code), ("country", party.country_code)):
            if value:
                out.append(Assertion(f"{prefix}.address.{name}", value, "sub"))

    out.append(Assertion("invoice.id", inv.invoice_id))
    out.append(Assertion("issue.date", f"تاريخ الإصدار {inv.issue_date}", "labelled"))
    if inv.issue_time:
        out.append(Assertion("issue.time", f"وقت الإصدار {inv.issue_time}", "labelled"))
    out.append(Assertion("seller.vat", f"الرقم الضريبي {inv.seller.vat_number}", "labelled"))
    if inv.seller.party_id:
        out.append(Assertion("seller.identifier", _ident(inv.seller), "labelled"))
    if inv.buyer is not None:
        out.append(Assertion("buyer.name", inv.buyer.registration_name or ""))
        if inv.buyer.party_id:
            out.append(Assertion("buyer.identifier", _ident(inv.buyer), "labelled"))
        if inv.buyer.vat_number:
            out.append(Assertion("buyer.vat", f"الرقم الضريبي {inv.buyer.vat_number}", "labelled"))
    out.append(Assertion("currency", f"العملة {inv.currency}", "labelled"))

    # `BT-3`'s rule is the same for every document — the type appears as the TITLE, and the 386/self-
    # billed cases add their own strings through the same function — so the title is asserted for every
    # document, not only for the ones that arrived last.
    out.append(Assertion("doc.title", document_title(inv)))

    if is_note(inv.kind):
        # The two rows a note carries and an invoice does not: the type and the two `BT-25`/`KSA-10` cells.
        out.append(Assertion("note.type",
                             f"{TYPE_LABEL[inv.kind]} {DOCUMENT_TYPE_LABEL[(inv.kind, inv.mode)]}",
                             "labelled"))
        if inv.billing_references:
            out.append(Assertion("billing.reference",
                                 f"{REFERENCE_LABEL} {REFERENCE_SEPARATOR.join(inv.billing_references)}",
                                 "labelled"))
        if inv.note_reasons:
            out.append(Assertion("note.reason",
                                 f"{REASON_LABEL} {REASON_SEPARATOR.join(inv.note_reasons)}",
                                 "labelled"))
    else:
        # The invoice's type row is printed too (the `386`/self-billed cases made that a claim, not a
        # decoration): assert it on the page for every invoice, not only the two new types.
        out.append(Assertion("invoice.type",
                             f"{TYPE_LABEL[inv.kind]} {DOCUMENT_TYPE_LABEL[(inv.kind, inv.mode)]}",
                             "labelled"))

    for line in inv.lines:
        # the cells exactly as the template prints them: the model's strings, comma-grouped, each
        # monetary cell carrying the riyal sign its `amount()` call adds
        cells = [(f"line{line.index}.index", str(line.index))]
        if line.name:
            cells.append((f"line{line.index}.name", line.name))
        cells.append((f"line{line.index}.quantity", line.quantity or ""))
        cells.append((f"line{line.index}.unit_price", printed_amount(line.unit_price)))
        if inv.mode == "standard":
            cells.append((f"line{line.index}.extension", printed_amount(line.line_extension)))
            cells.append((f"line{line.index}.vat", printed_amount(line.vat_amount)))
        else:
            cells.append((f"line{line.index}.amount_incl", printed_amount(line.amount_incl_vat)))
        cells = [(name, text) for name, text in cells if text]
        out.append(Assertion(f"line{line.index}.row", " ".join(text for _name, text in cells), "row",
                             tuple(cells)))
    if inv.totals.payable is not None:
        out.append(Assertion("totals.payable", f"المستحق {printed_amount(inv.totals.payable)}", "labelled"))
    return out
