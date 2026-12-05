#!/usr/bin/env python3
"""F2b probe: move ONE number — the Arabic run's text-matrix origin — and leave every glyph where it is.

Why this is the smallest possible test of the owner's rule: PDFium sorts a line's text objects by
`GetPos().x` (cpdf_textpage.cpp:949-959), so the Latin object, whose origin sits at the left, enters the
buffer first. The Arabic object's origin can be moved left of it with a compensating `Td` that puts the
first glyph back on its own coordinate: no glyph moves, no advance changes, and the buffer order flips.

`/ReversedChars` cannot wrap half of a single `TJ`, so "one object per line" and "the Arabic run keeps its
tag" cannot both hold; this probe keeps the tag and moves the origin instead, and the report says so.

Usage:
    python scripts/f2b_shift_probe.py IN.pdf OUT.pdf [--y 18]
"""
from __future__ import annotations

import re
import sys

import pikepdf

BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TM = re.compile(rb"1 0 0 -1 ([\d.]+) ([\d.]+) Tm")


def shift(block: bytes) -> tuple[bytes, float]:
    """Move the LAST text-matrix origin of the block to the left of every glyph, and pay the difference."""
    hits = list(TM.finditer(block))
    if len(hits) < 2:
        raise SystemExit("the block carries one text matrix: nothing to separate, nothing to test")
    xs = [float(h.group(1)) for h in hits]
    last = hits[-1]
    x = xs[-1]
    target = min(xs) - 4.0
    if x <= target:
        raise SystemExit(f"the last origin ({x}) is already left of the block ({target}): nothing to shift")
    replacement = b"1 0 0 -1 %.4f %s Tm\n%.4f 0 Td\n" % (target, last.group(2), x - target)
    return block[:last.start()] + replacement + block[last.end():], x - target


def main(argv: list[str]) -> int:
    src, dst = argv[0], argv[1]
    y0 = float(argv[argv.index("--y") + 1]) if "--y" in argv else 18.0
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    raw = page["/Contents"].read_bytes()
    out, pos, hit, jump = [], 0, 0, 0.0
    for m in BLOCK.finditer(raw):
        block = m.group(0)
        ys = [float(t.group(2)) for t in TM.finditer(block)]
        if ys and any(abs(y - y0) < 1.0 for y in ys):
            new, jump = shift(block)
            out.append(raw[pos:m.start()]); out.append(new); pos = m.end(); hit += 1
    out.append(raw[pos:])
    if not hit:
        raise SystemExit(f"no block at y={y0}")
    page["/Contents"].write(b"".join(out))
    pdf.save(dst)
    print(f"shifted {hit} block(s) at y={y0} by {jump:.2f}pt (origin only) -> {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
