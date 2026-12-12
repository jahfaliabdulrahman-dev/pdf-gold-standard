#!/usr/bin/env python3
"""Check the P2-1 separator denominator and placement on built PDFs.

For every real /TH and /TD cell:
  * the cell's real denominator is counted (not only cells the writer touched);
  * a separator glyph must sit at the cell's logical end (left of a RTL cell)
    with no overlap of the cell's text bbox;
  * its text-trace index must follow the cell's last drawn text, so a comma in
    the middle of a word fails;
  * ActualText cells are reported as skipped, not silently omitted.

Usage:
    python experiments/table-separator/check_cells.py base.pdf separated.pdf --sep comma
"""
import argparse
import sys
import unicodedata
from pathlib import Path

import pikepdf
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "experiments" / "table-separator"))
import add_separator as A  # noqa: E402
import page_text  # noqa: E402


def trace_with_index(page):
    out = []
    for i, s in enumerate(page.get_texttrace()):
        text = unicodedata.normalize("NFC", A.BIDI.sub("", "".join(chr(c[0]) for c in s["chars"])))
        out.append((i, text, s["bbox"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("separated")
    ap.add_argument("--sep", choices=("comma", "semicolon"), required=True)
    args = ap.parse_args()
    sep = A.SEPARATORS[args.sep]
    pdf = pikepdf.open(args.base)
    doc = pymupdf.open(args.base)
    outdoc = pymupdf.open(args.separated)
    cells, denominator = A.page_cells(pdf)
    texts = page_text.read_pages(pdf)[2]
    origins = page_text.text_origins(pdf)

    touched = skipped = 0
    problems = []
    for pno, numbered in cells.items():
        spans = A.trace_spans(doc[pno])
        traces = trace_with_index(outdoc[pno])
        last = A.last_shows(pdf.pages[pno])
        for key, cell in numbered.items():
            if cell["actual"]:
                skipped += 1
                continue
            drawn = [m for m in cell["mcids"] if m in last]
            if not drawn:
                problems.append(f"p{pno + 1} cell {key}: no drawn MCID")
                continue
            target = max(drawn, key=lambda m: last[m])
            text = " ".join(texts.get(pno, {}).get(m, "") for m in cell["mcids"])
            bbox = A.cell_bbox(doc[pno], text, spans, origins.get(pno, {}).get(target))
            if bbox is None:
                problems.append(f"p{pno + 1} cell {key}: no bbox")
                continue
            x0, _x1, y1 = bbox
            # The separator must be outside the text bbox, to the left (RTL),
            # and after the cell's last drawn text in trace order.
            candidates = [(i, b) for i, t, b in traces
                          if t.strip() == sep
                          and abs((b[1] + b[3]) / 2 - (y1 - 4)) <= 12
                          and b[2] <= x0 + 0.6]
            # One separator per cell: the nearest one to the left edge.
            near = [max(candidates, key=lambda ib: ib[1][2])] if candidates else []
            inside = [(i, b) for i, t, b in traces
                      if t.strip() == sep
                      and abs((b[1] + b[3]) / 2 - (y1 - 4)) <= 12
                      and b[0] < x0 - 0.5 and b[2] > x0]
            if not near:
                problems.append(f"p{pno + 1} cell {key}: no separator left of bbox")
                continue
            if inside:
                problems.append(f"p{pno + 1} cell {key}: separator overlaps cell")
                continue
            # The cell's own text trace indices on the same line; the
            # separator must come after the last drawn one.
            idx = [i for i, t, b in traces
                   if t.strip() and t.strip() != sep and b[0] >= x0 - 1
                   and abs((b[1] + b[3]) / 2 - (y1 - 4)) <= 8]
            if idx and min(i for i, _b in near) <= max(idx):
                problems.append(f"p{pno + 1} cell {key}: separator precedes cell text")
                continue
            touched += 1

    denom = denominator - skipped
    print(f"{args.separated}: {touched}/{denom} real cell(s) (+{skipped} ActualText skipped)")
    for p in problems[:12]:
        print("FAIL " + p)
    if touched != denom or problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
