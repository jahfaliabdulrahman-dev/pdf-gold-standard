#!/usr/bin/env python3
"""Every site the address-tail rule would mark, across the eleven documents that ship.

Why a scanner and not the build log alone: the writer reports how many marks it planted, not WHERE. A rule
that fires on the wrong line is invisible in a count that happens to match, and the three long documents
must carry ZERO sites. This prints the text of each site so the answer can be read, and it shares the rule
itself (`fix_text_layer.tail_extents`) rather than restating it.

The glyph list here comes from the content stream (`experiments/f2d/f2d_marks.PageBlocks`), which is a
second reader of the same stream the writer walks; the writer's own count is published beside it, so the
two instruments have to agree before either is believed.

THE EXPECTED COUNT IS DERIVED FROM THE MODEL, not typed in. Every party card that carries an address group
prints one tail, so a document must show `seller` + `buyer` sites — two for the corpus, one where the card
has no address (the authority's `Simplified_Invoice`). A count that drifts from that is either a rule that
stopped seeing a tail or one that invented a site, and both are failures.

Run:  .venv/bin/python experiments/f2d/f2d_tail_sites.py [--json]
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pikepdf  # noqa: E402

from f2d_marks import PageBlocks  # noqa: E402
from fix_text_layer import STRONG_RTL, _segment_ok, tail_extents  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")
SDK = os.path.expanduser(
    "~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples")
INVOICES = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-old")  # built by the PRE-CHANGE writer
LONG = os.path.expanduser("~/.hermes/cache/scratch/f2d/big-before")    # also PRE-CHANGE
DOCS = [(name, os.path.join(INVOICES, name + ".pdf"), os.path.join(CORPUS, name + ".xml")) for name in
        ("standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
         "standard-latin-id", "standard-no-crn")]
DOCS += [("Standard_Invoice", os.path.join(INVOICES, "Standard_Invoice.pdf"),
          os.path.join(SDK, "Standard", "Invoice", "Standard_Invoice.xml")),
         ("Simplified_Invoice", os.path.join(INVOICES, "Simplified_Invoice.pdf"),
          os.path.join(SDK, "Simplified", "Invoice", "Simplified_Invoice.xml"))]
DOCS += [("guide", os.path.join(LONG, "guide-v2-ar.pdf"), None),
         ("report", os.path.join(LONG, "report.pdf"), None),
         ("report-print", os.path.join(LONG, "report-print.pdf"), None),
         ("najd", os.path.join(LONG, "najd.pdf"), None)]


def _model_tail(parts: list[str]) -> list[str]:
    """The trailing segments of an address that carry no strong RTL letter — the run the rule would see."""
    segments = [part.strip() for part in parts if part and part.strip()]
    tail: list[str] = []
    for segment in reversed(segments):
        if any(unicodedata.bidirectional(ch) in STRONG_RTL for ch in segment):
            break
        tail.insert(0, segment)
    return tail


def _card_sites(party) -> int:
    """Does this card print a tail? Derived from the same predicate the writer applies, not from two fields.

    The first cut required `postal_code and country_code`, while the template prints the address group
    when ANY of the six is present — so a standard export invoice (a buyer outside Saudi Arabia, no postal)
    prints `city، country`, the rule finds a two-segment tail there, and the count said 1. The tail is the
    trailing run without a strong RTL letter; it is a site when the rule's own acceptance holds: at least
    two segments, three if the block has no RTL context (a card is always inside an Arabic document, so two
    is enough), at least two carrying a letter or digit, and at least one of them Latin.
    """
    if party is None:
        return 0
    parts = [party.building_number, party.street, party.district, party.city, party.postal_code,
             party.country_code]
    tail = _model_tail([part for part in parts if part])
    if len(tail) < 2:
        return 0
    flags = [_segment_ok(segment) for segment in tail]
    if sum(1 for alnum, _latin in flags if alnum) < 2 or not any(latin for _alnum, latin in flags):
        return 0
    return 1


def expected_sites(xml_path: str | None) -> int | None:
    """How many party cards print a tail: one per card whose address group ends in an LTR-only run."""
    if xml_path is None:
        return None
    with open(xml_path, "rb") as fh:
        inv = parse_invoice(fh.read())
    return _card_sites(inv.seller) + _card_sites(inv.buyer)


def sites(path: str) -> list[dict]:
    pdf = pikepdf.open(path)
    try:
        out = []
        for page_index, page in enumerate(pdf.pages, 1):
            blocks = PageBlocks(pdf, page)
            lines: dict[float, list] = {}
            for row in blocks.rows:
                for glyph in row["glyphs"]:
                    table, default = blocks.fonts.widths(glyph["font"])
                    advance = table.get(glyph["code"], default) / 1000 * glyph["size"]
                    lines.setdefault(round(glyph["y"], 1), []).append(
                        (glyph["ch"], glyph["x"], glyph["size"], advance))
            order = sorted(lines, reverse=True)          # y grows downward: this is reading order
            text_of = {y: "".join(item[0] for item in sorted(lines[y], key=lambda item: item[1]))
                       for y in order}
            def edges(items_):
                return (items_[0][1], items_[-1][1] + items_[-1][3]) if items_ else None

            def block_neighbours(position: int, y, reach: int = 6):
                """The same rule the writer applies (`fix_text_layer.block_neighbours`): a block is FLUSH.

                A neighbouring row belongs to the block when its left or right edge is within 1.5 pt of this
                line's edge, and the search may skip up to `reach` rows because the two party cards
                interleave. A scanner that passed the page's neighbours instead would report sites the
                writer never marks — measured: 15 vs 14 on the eight documents.
                """
                mine = edges(sorted(lines[y], key=lambda item: item[1]))
                found = {"above": "", "below": ""}
                for direction, name in ((-1, "above"), (1, "below")):
                    for step in range(1, reach + 1):
                        other = position + direction * step
                        if not (0 <= other < len(order)):
                            break
                        theirs = edges(sorted(lines[order[other]], key=lambda item: item[1]))
                        if theirs is None:
                            continue
                        if min(abs(theirs[0] - mine[0]), abs(theirs[1] - mine[1])) <= 1.5:
                            found[name] = text_of[order[other]]
                            break
                return found["above"], found["below"]

            for position, y in enumerate(order):
                items = sorted(lines[y], key=lambda item: item[1])
                above, below = block_neighbours(position, y)
                for first, last in tail_extents(items, above + " " + below):
                    out.append({"page": page_index, "y": y,
                                "text": "".join(item[0] for item in items[first:last + 1]),
                                "x": round(items[first][1], 2)})
        return out
    finally:
        pdf.close()


def main(as_json: bool) -> int:
    report, problems = {}, []
    for name, path, xml in DOCS:
        found = sites(path)
        report[name] = {"sites": found, "expected": expected_sites(xml)}
        want = report[name]["expected"]
        verdict = "" if want is None else ("  ok" if len(found) == want else f"  MISMATCH want {want}")
        print(f"{name:24} sites={len(found)}{verdict}")
        for site in found:
            print(f"    page {site['page']} y={site['y']} x={site['x']} {site['text']!r}")
        if want is not None and len(found) != want:
            problems.append(f"{name}: {len(found)} site(s), the model prints {want}")
    print()
    long_docs = sum(len(report[name]["sites"]) for name in ("guide", "report", "report-print", "najd"))
    total = sum(len(report[name]["sites"]) for name, _p, _x in DOCS[:8])
    print(f"invoices: {total} site(s) over 8 document(s) · long documents: {long_docs} site(s) "
          f"over 4 (12 + 17 + 17 + 11 = 57 pages)")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    if long_docs:
        problems.append(f"{long_docs} site(s) on the long documents: the rule fired outside an invoice card")
    for problem in problems:
        print(f"FAIL — {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main("--json" in sys.argv))
