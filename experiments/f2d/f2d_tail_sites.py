#!/usr/bin/env python3
"""Every site the address-tail rule would mark, across the eleven documents that ship.

Why a scanner and not the build log alone: the writer reports how many marks it planted, not WHERE. A rule
that fires on the wrong line is invisible in a count that happens to match, and the three long documents
must carry ZERO sites. This prints the text of each site so the answer can be read, and it shares the rule
itself (`fix_text_layer.tail_extents`) rather than restating it.

The glyph list here comes from the content stream (`experiments/f2d/f2d_marks.PageBlocks`), which is a
second reader of the same stream the writer walks; the writer's own count is published beside it, so the
two instruments have to agree before either is believed.

Run:  .venv/bin/python experiments/f2d/f2d_tail_sites.py [--json]
"""
from __future__ import annotations

import json
import os
import sys

PROJ = "/Users/abdurrahmanjahfali/Projects/pdf-gold-standard"
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pikepdf  # noqa: E402

from f2d_marks import PageBlocks  # noqa: E402
from fix_text_layer import tail_extents  # noqa: E402

INVOICES = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-old")  # built by the PRE-CHANGE writer
LONG = os.path.expanduser("~/.hermes/cache/scratch/f2d/big-before")   # also PRE-CHANGE
DOCS = [(name, os.path.join(INVOICES, name + ".pdf")) for name in
        ("standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
         "standard-latin-id", "standard-no-crn", "Standard_Invoice", "Simplified_Invoice")]
DOCS += [("guide", os.path.join(LONG, "guide-v2-ar.pdf")), ("report", os.path.join(LONG, "report.pdf")),
         ("najd", os.path.join(LONG, "najd.pdf"))]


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
            for y, items in lines.items():
                items.sort(key=lambda item: item[1])
                for first, last in tail_extents(items):
                    out.append({"page": page_index, "y": y,
                                "text": "".join(item[0] for item in items[first:last + 1]),
                                "x": round(items[first][1], 2)})
        return out
    finally:
        pdf.close()


def main(as_json: bool) -> int:
    report = {}
    for name, path in DOCS:
        found = sites(path)
        report[name] = found
        print(f"{name:24} sites={len(found)}")
        for site in found:
            print(f"    page {site['page']} y={site['y']} x={site['x']} {site['text']!r}")
    print()
    invoices = {name: len(report[name]) for name, _ in DOCS[:8]}
    long_docs = sum(len(report[name]) for name, _ in DOCS[8:])
    print(f"invoices: {sum(invoices.values())} site(s) over {len(invoices)} document(s) · "
          f"long documents: {long_docs} site(s)")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    # The assertion is derived, not a magic total: a document that prints an address must carry at least one
    # tail site (a zero there means the rule stopped seeing an address it used to mark), and the three long
    # documents must carry none at all.
    empty = [name for name, count in invoices.items() if count == 0]
    if empty:
        print(f"FAIL — no site on {empty}: the rule no longer sees an address it used to mark")
    return 0 if long_docs == 0 and not empty else 1


if __name__ == "__main__":
    raise SystemExit(main("--json" in sys.argv))
