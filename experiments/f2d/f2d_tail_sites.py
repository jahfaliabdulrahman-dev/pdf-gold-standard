#!/usr/bin/env python3
"""Every site the address-tail rule would mark, across the twelve documents that ship.

Why a scanner and not the build log alone: the writer reports how many marks it planted, not WHERE. A rule
that fires on the wrong line is invisible in a count that happens to match, and the four long documents
must carry ZERO sites. This prints the text of each site so the answer can be read, and it shares the rule
itself (`fix_text_layer.tail_extents`) rather than restating it.

The glyph list here comes from the content stream (`experiments/f2d/f2d_marks.PageBlocks`), which is a
second reader of the same stream the writer walks; the writer's own count is published beside it, so the
two instruments have to agree before either is believed.

THE EXPECTED COUNT IS DERIVED FROM THE MODEL, not typed in. Every party card that carries an address group
prints one tail, so a document must show `seller` + `buyer` sites — two for the corpus, one where the card
has no address (the authority's `Simplified_Invoice`). A count that drifts from that is either a rule that
stopped seeing a tail or one that invented a site, and both are failures.

The output of the writer is a second run of the same command: `--pdf-dir <dir>` points it at a fresh build,
where the expected count is ZERO — the rule must find nothing left to mark.

Run:  .venv/bin/python experiments/f2d/f2d_tail_sites.py [--json] [--pdf-dir DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import unicodedata

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pikepdf  # noqa: E402

from f2d_marks import PageBlocks  # noqa: E402
from fix_text_layer import STRONG_RTL  # noqa: E402
from fix_text_layer import block_neighbours as writer_neighbours  # noqa: E402
from fix_text_layer import is_tail, tail_extents  # noqa: E402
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
    # the SAME predicate the writer applies (`fix_text_layer.is_tail`), never a second copy of it: a change
    # to the shape test has to move the writer and this expectation together, or the scanner reports a
    # correct writer as a MISMATCH. A card is always inside an Arabic invoice, so `in_block` is true here.
    return 1 if is_tail(tail, True) else 0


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
            # the writer's own rule, imported — not re-typed: a change to the edge tolerance or to `reach`
            # has to move the guard with it, and a guard that restates the rule is a second rule.
            # built once per page, not once per row: the writer's rule takes the page as a table
            rows = [(y, sorted(lines[y], key=lambda item: item[1]), text_of[y]) for y in order]

            for position, y in enumerate(order):
                items = rows[position][1]
                for first, last in tail_extents(rows, position):
                    out.append({"page": page_index, "y": y,
                                "text": "".join(item[0] for item in items[first:last + 1]),
                                "x": round(items[first][1], 2)})
        return out
    finally:
        pdf.close()


#: The file each document is called on disk. `guide` is `guide-v2-ar.pdf`; the rest match their name. The
#: mapping exists so `--pdf-dir` can swap EVERY document — the four long ones included. Reading the long ones
#: from an old build while printing "0 on a fresh build" would have been a claim the command did not measure.
FILENAME = {"guide": "guide-v2-ar.pdf"}


def main(as_json: bool, pdf_dirs: list[str] | None = None) -> int:
    report, problems = {}, []
    pdf_dirs = pdf_dirs or []
    for name, path, xml in DOCS:
        if pdf_dirs:                         # a fresh build: the same documents, in other directories
            # Several directories are allowed because the build writes the eight invoices and the four long
            # documents in two places; the first directory that HAS the file answers for it, and a document
            # nobody has is a FAIL, never a silent read of an old build.
            found_path = next((os.path.join(directory, FILENAME.get(name, name + ".pdf"))
                               for directory in pdf_dirs
                               if os.path.exists(os.path.join(directory, FILENAME.get(name, name + ".pdf")))), None)
            if found_path is None:
                problems.append(f"{name}: not in {', '.join(pdf_dirs)}")
                report[name] = {"sites": [], "expected": 0, "missing": True}
                continue
            path = found_path
        found = sites(path)
        # over a FRESH build the expectation inverts: the writer has already marked every tail, so the rule
        # must find nothing. Two different questions, two different expectations — never one number.
        expected = 0 if pdf_dirs else expected_sites(xml)
        report[name] = {"sites": found, "expected": expected}
        want = report[name]["expected"]
        verdict = "" if want is None else ("  ok" if len(found) == want else f"  MISMATCH want {want}")
        print(f"{name:24} sites={len(found)}{verdict}")
        for site in found:
            print(f"    page {site['page']} y={site['y']} x={site['x']} {site['text']!r}")
        if want is not None and len(found) != want:
            problems.append(f"{name}: {len(found)} site(s), the model prints {want}")
    print()
    long_docs = sum(len(report[name]["sites"]) for name in ("guide", "report", "report-print", "najd")
                    if name in report)
    total = sum(len(report[name]["sites"]) for name, _p, _x in DOCS[:8])
    print(f"invoices: {total} site(s) over 8 document(s) · long documents: {long_docs} site(s) "
          f"over 4 (12 + 17 + 17 + 11 = 57 pages)")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    if pdf_dirs:
        print(f"--pdf-dir {' '.join(pdf_dirs)}: the same rule, run over a fresh build")
    if long_docs:
        problems.append(f"{long_docs} site(s) on the long documents: the rule fired outside an invoice card")
    for problem in problems:
        print(f"FAIL — {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    # argparse, not a hand-rolled scan: `--pdf-dir` with no value must be an ERROR. The hand-rolled version
    # dropped a valueless flag, fell back to the pre-change build, printed 15 sites and exited 0 — a guard
    # that silently certifies the wrong tree, which is the failure this whole file exists to prevent.
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="the report as JSON")
    parser.add_argument("--pdf-dir", action="append", metavar="DIR",
                        help="read the documents from DIR instead of the recorded builds; repeat it when the "
                             "eight invoices and the four long documents live in different directories")
    options = parser.parse_args()
    raise SystemExit(main(options.json, options.pdf_dir))
