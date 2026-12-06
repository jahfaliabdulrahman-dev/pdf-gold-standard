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

from fix_text_layer import FontState, _view, page_rows, tail_extents  # noqa: E402

DEFAULT = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-old/standard-clear.pdf")


def writer_table(page, states):
    """The page as the WRITER reads it — `page_rows`, the same function the rule and the scanner use.

    This script publishes the numbers the 1-em threshold is justified with, so it has to measure the same
    table the rule applies that threshold to. It used to build its own from `PageBlocks` (a different
    extractor: TJ as well as Tj, every font, another y convention), which meant the threshold was defended
    on rows the writer never sees.
    """
    return page_rows(page, lambda F: states.setdefault(F.objgen, FontState(F)))


def gaps(items):
    """(pair, remaining pt, em) for every adjacent pair on one baseline. Geometry through `_view`: the
    script and the rule must read a glyph the same way, or the measured gap is not the rule's gap."""
    out = []
    for previous, current in zip(items, items[1:]):
        before, after = _view(previous), _view(current)
        em = max(before[2], after[2])
        remaining = after[1] - (before[1] + before[3])
        out.append((before[0] + after[0], remaining, remaining / em if em else 0.0))
    return out


def main(path: str, only_y: float | None) -> int:
    pdf = pikepdf.open(path)
    try:
        states = {}
        for index, page in enumerate(pdf.pages, 1):
            rows = writer_table(page, states)
            for position, (y, items, _line) in enumerate(rows):
                if only_y is not None and abs(y - only_y) > 0.5:
                    continue
                # same table, same entry point: the number this script publishes is computed on the rows
                # the threshold is applied to, not on a second reading of the page.
                runs = tail_extents(rows, position)
                if not runs:
                    continue
                text = "".join(item[2] for item in items)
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
