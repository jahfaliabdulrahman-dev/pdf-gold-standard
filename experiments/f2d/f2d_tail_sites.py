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

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pikepdf  # noqa: E402

from f2d_marks import PageBlocks  # noqa: E402
from fix_text_layer import tail_extents  # noqa: E402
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
         ("najd", os.path.join(LONG, "najd.pdf"), None)]


def expected_sites(xml_path: str | None) -> int | None:
    """How many party cards print a tail: the seller always, the buyer when its address group is printed."""
    if xml_path is None:
        return None
    with open(xml_path, "rb") as fh:
        inv = parse_invoice(fh.read())
    count = 1                                    # the seller's card is part of the design
    buyer = inv.buyer
    if buyer is not None and buyer.postal_code and buyer.country_code:
        count += 1
    return count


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
            for position, y in enumerate(order):
                items = sorted(lines[y], key=lambda item: item[1])
                above = text_of[order[position - 1]] if position else ""
                below = text_of[order[position + 1]] if position + 1 < len(order) else ""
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
    long_docs = sum(len(report[name]["sites"]) for name in ("guide", "report", "najd"))
    total = sum(len(report[name]["sites"]) for name, _p, _x in DOCS[:8])
    print(f"invoices: {total} site(s) over 8 document(s) · long documents: {long_docs} site(s)")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    if long_docs:
        problems.append(f"{long_docs} site(s) on the long documents: the rule fired outside an invoice card")
    for problem in problems:
        print(f"FAIL — {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main("--json" in sys.argv))
