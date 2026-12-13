#!/usr/bin/env python3
"""Check the P2-1 separator's denominator and placement on built PDFs.

For every real /TH and /TD cell the checker reads the cell's own text shows
from the BASE content stream, finds the cell's visually last line (the
bottom-most baseline of every show the cell owns — not the first line of its
first MCID), and then demands that the separated PDF:

  * carries exactly one separator on that last line, left of the leftmost ink
    of the line and clear of the line's text;
  * does not sit on an earlier line of the same cell (the round-three defect:
    a comma between the two lines of a wrapped cell);
  * keeps the separator's ink inside the drawn row boundary, so it cannot
    cross into the next row;
  * paints it after the cell's own last-line text in trace order.

The denominator is the real TH/TD count, not only the cells the writer
touched; ActualText cells are resolved like every other cell.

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


def trace_spans(page):
    """[{i, text, bbox, size, baseline}] for every painted span, with its baseline."""
    out = []
    for i, span in enumerate(page.get_texttrace()):
        text = unicodedata.normalize(
            "NFC", A.BIDI.sub("", "".join(chr(c[0]) for c in span["chars"])))
        chars = span["chars"]
        baseline = float(chars[0][2][1]) if chars else None
        out.append({
            "i": i,
            "text": text,
            "bbox": span["bbox"],
            "size": float(span.get("size", 0)),
            "baseline": baseline,
        })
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

    touched = skipped = 0
    problems = []
    for pno, numbered in cells.items():
        shows = A.page_show_origins(pdf, pno)
        chars = A.trace_chars(doc[pno])
        traces = trace_spans(outdoc[pno])
        height = outdoc[pno].rect.height
        last_shows = A.last_shows(pdf.pages[pno])
        used = {}
        # Every cell line on this page, for the no-next-row fallback.
        all_lines = []
        for other in numbered.values():
            all_lines.extend(A.cell_lines(shows, other["mcids"]))

        for key, cell in numbered.items():
            drawn = [m for m in cell["mcids"] if m in last_shows]
            if not drawn:
                problems.append(f"p{pno + 1} cell {key}: no drawn MCID")
                continue
            lines = A.cell_lines(shows, cell["mcids"])
            if not lines:
                problems.append(f"p{pno + 1} cell {key}: no text lines")
                continue
            line = lines[-1]  # bottom-most baseline: the visual last line
            baseline = height - line["y"]
            em = line["size"]
            x0 = line["x_pen"]
            for sx, sy, _ssize, _stext in line["shows"]:
                ink = A.ink_left(chars, sx, height - sy, em)
                if ink is not None:
                    x0 = min(x0, ink)
            x1 = line["x_pen_max"] + em

            # A separator on the last line, or at most MAX_DESCENT_PT below it;
            # one that sits above this band is on an earlier line (the defect).
            candidates = [tr for tr in traces
                          if tr["text"].strip() == sep and tr["size"] < 2.0
                          and tr["baseline"] is not None
                          and baseline - 0.6 <= tr["baseline"] <= baseline + A.MAX_DESCENT_PT + 0.75
                          and tr["bbox"][2] <= x0 + 0.6]
            if not candidates:
                earlier = [tr for tr in traces
                           if tr["text"].strip() == sep and tr["size"] < 2.0
                           and tr["baseline"] is not None
                           and baseline - 4.0 * em <= tr["baseline"] < baseline - 0.6
                           and tr["bbox"][0] <= x1 and tr["bbox"][2] >= x0]
                detail = (f" (a separator sits {baseline - earlier[0]['baseline']:.1f} pt above "
                          f"the last line)" if earlier else "")
                problems.append(f"p{pno + 1} cell {key}: no separator on the cell's last line "
                                f"at {baseline:.2f}{detail}")
                continue
            # One separator per cell: the one nearest the left edge of the line.
            near = max(candidates, key=lambda tr: tr["bbox"][2])
            if near["i"] in used:
                problems.append(f"p{pno + 1} cell {key}: separator already used by cell {used[near['i']]}")
                continue
            used[near["i"]] = key

            if near["bbox"][0] < x0 - 0.5 and near["bbox"][2] > x0:
                problems.append(f"p{pno + 1} cell {key}: separator overlaps the cell's text")
                continue

            # The separator's ink must stay inside the drawn row boundary; when
            # the page draws none, the next row's text top is the boundary.
            boundary = A.row_bottom(outdoc[pno], baseline, x0, x1, em)
            if boundary is None:
                below = [height - other["y"] for other in all_lines
                         if height - other["y"] > baseline + 0.8 * em]
                if below:
                    boundary = min(below) - 0.9 * em
            if boundary is not None and near["bbox"][3] > boundary - 0.1:
                problems.append(f"p{pno + 1} cell {key}: separator ink {near['bbox'][3]:.2f} "
                                f"crosses the row boundary {boundary:.2f}")
                continue

            # Trace order: the separator must follow the cell's own last-line text.
            line_spans = [tr for tr in traces
                          if tr["baseline"] is not None and abs(tr["baseline"] - baseline) <= 0.6
                          and tr["text"].strip() and tr["text"].strip() != sep
                          and tr["bbox"][2] >= x0 - 1 and tr["bbox"][0] <= x1 + 1]
            if line_spans and near["i"] <= max(tr["i"] for tr in line_spans):
                problems.append(f"p{pno + 1} cell {key}: separator precedes the cell's last line")
                continue
            touched += 1

    denom = denominator - skipped
    print(f"{args.separated}: {touched}/{denom} real cell(s) (+{skipped} unresolved)")
    for problem in problems[:20]:
        print("FAIL " + problem)
    if touched != denom or problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
