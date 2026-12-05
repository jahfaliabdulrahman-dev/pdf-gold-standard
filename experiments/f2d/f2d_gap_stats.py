#!/usr/bin/env python3
"""The three numbers behind the 1 em threshold, recomputed from a built PDF — in one command.

The threshold is `TAIL_GAP_EM = 1.0` in `scripts/fix_text_layer.py`: a candidate tail ends when the next
glyph starts more than one em past the previous glyph's advance. Three measurements justify it, and until
this script existed none of them had a producer in the repository:

  · the largest POSITIVE gap inside a real address tail — the residual a shaper leaves between an ASCII
    word and the Arabic comma (measured +0.0147 pt, three times, on `standard-clear`);
  · the largest OVERLAP, i.e. a negative remaining — the kerning of a Latin pair (measured −0.1792 pt, `y`
    against `a`), which is why the comparison cannot be "the gap is exactly zero";
  · the gap between the two party cards on one baseline — the only value anywhere near the threshold
    (measured +257.1006 pt = 20.09 em, `h` of `Riyadh` to `S` of `SA`), which is why 1 em is safe and 0.5
    em would not be: nothing real sits between 0.02 pt and 257 pt.

`remaining` is `x(next) - (x(previous) + advance(previous))`: the space left after the glyph has drawn
itself, which is what a threshold on "the run ends here" has to be a function of. It is NOT the difference
between the two origins — that number counts the glyph's own width and is 20.65 em for the same pair, and
quoting one as the other is how a 264 pt "gap" appeared in an earlier draft.

    .venv/bin/python experiments/f2d/f2d_gap_stats.py [--pdf PATH] [--y 544]
"""
from __future__ import annotations

import argparse
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

import pikepdf  # noqa: E402

from f2d_marks import PageBlocks  # noqa: E402
from fix_text_layer import block_neighbours, tail_extents  # noqa: E402

DEFAULT = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-old/standard-clear.pdf")


def rows_of(pdf, page):
    """Every baseline on the page, as (y, [(char, x, size, advance)]) in x order."""
    blocks = PageBlocks(pdf, page)
    lines: dict[float, list] = {}
    for row in blocks.rows:
        for glyph in row["glyphs"]:
            table, default = blocks.fonts.widths(glyph["font"])
            advance = table.get(glyph["code"], default) / 1000 * glyph["size"]
            lines.setdefault(round(glyph["y"], 1), []).append((glyph["ch"], glyph["x"], glyph["size"],
                                                              advance))
    return {y: sorted(items, key=lambda item: item[1]) for y, items in lines.items()}


def gaps(items):
    """(pair, remaining pt, em) for every adjacent pair on one baseline."""
    out = []
    for previous, current in zip(items, items[1:]):
        em = max(previous[2], current[2])
        remaining = current[1] - (previous[1] + previous[3])
        out.append((previous[0] + current[0], remaining, remaining / em if em else 0.0))
    return out


def main(path: str, only_y: float | None) -> int:
    pdf = pikepdf.open(path)
    try:
        for index, page in enumerate(pdf.pages, 1):
            table = rows_of(pdf, page)
            order = sorted(table, reverse=True)
            rows = [(y, table[y], "".join(item[0] for item in table[y])) for y in order]
            for position, y in enumerate(order):
                items = table[y]
                if only_y is not None and abs(y - only_y) > 0.5:
                    continue
                # the same context the writer passes, so a two-segment tail is measured too — the number
                # this script publishes is the one the threshold is applied to.
                above, below = block_neighbours(rows, position)
                runs = tail_extents(items, above + " " + below)
                if not runs:
                    continue
                text = "".join(item[0] for item in items)
                inside = []
                for first, last in runs:
                    inside += gaps(items[first:last + 1])
                whole = gaps(items)
                positive = [g for g in inside if g[1] > 0]
                print(f"page {index} · y={y} · tail {text!r}")
                if positive:
                    best = max(positive, key=lambda g: g[1])
                    print(f"  max POSITIVE inside the tail : {best[1]:+.4f} pt ({best[2]:+.4f} em)  {best[0]!r}")
                if inside:
                    worst = min(inside, key=lambda g: g[1])
                    print(f"  max OVERLAP inside the tail  : {worst[1]:+.4f} pt ({worst[2]:+.4f} em)  {worst[0]!r}")
                biggest = max(whole, key=lambda g: g[1])
                print(f"  largest gap on the baseline  : {biggest[1]:+.4f} pt ({biggest[2]:+.3f} em)  "
                      f"{biggest[0]!r}")
                print(f"  the threshold: 1.0000 em — everything real is below {biggest[2]:.3f} em")
    finally:
        pdf.close()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", default=DEFAULT)
    parser.add_argument("--y", type=float, default=None, help="only this baseline (default: every tail)")
    args = parser.parse_args()
    raise SystemExit(main(args.pdf, args.y))
