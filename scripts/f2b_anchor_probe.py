#!/usr/bin/env python3
"""F2b: rebuild ONE line so PDFium's buffer follows recipe A — zero-width anchor, no pixel moved.

One show per run (the owner's rule):

  Arabic run  — one `TJ` inside `/ReversedChars`. Its FIRST item is an LRM drawn at an x left of the
                Latin run's first glyph, so PDFium's x-sort (`cpdf_textpage.cpp:949-959`) meets the run
                before the Latin one; a TJ number then jumps back to the run's true position. The run's
                tokens follow in paragraph reading order (rightmost first) while every word keeps its
                visual letter order — exactly what one global reversal needs to emit both words logically.
  Latin run   — untouched.

Every glyph keeps its own coordinate (positions are recomputed from the drawn x), so the page must render
to the same bytes. A run's invisible copy (render mode 3) cannot live inside a TJ array, so it is carried
as its own show after the TJ — stated here because it is a real limitation of this probe.

Usage:
    python scripts/f2b_anchor_probe.py IN.pdf OUT.pdf --y 18 [--anchor-x 470]
"""
from __future__ import annotations

import re
import sys

import pikepdf

BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TM = re.compile(rb"1 0 0 -1 ([\d.]+) ([\d.]+) Tm")
TOKEN = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                   rb"|3 Tr|0 Tr|/ReversedChars BMC|EMC|<([0-9A-Fa-f]{4,})>\s*Tj")
SPACE = "0003"


class Glyph:
    __slots__ = ("cid", "x", "y", "size", "tr", "adv")

    def __init__(self, cid, x, y, size, tr):
        self.cid, self.x, self.y, self.size, self.tr = cid, x, y, size, tr
        self.adv = 0.0


def glyphs_of(segment: bytes) -> list[Glyph]:
    out: list[Glyph] = []
    x = y = 0.0
    size = 12.0
    tr = 0
    last = None
    for t in TOKEN.finditer(segment):
        if t.group(1):
            size = float(t.group(2))
        elif t.group(3):
            x, y = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            dx = float(t.group(5)); x += dx
            if last is not None:
                last.adv = dx; last = None
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(7):
            h = t.group(7).decode()
            for i in range(0, len(h), 4):
                last = Glyph(h[i:i + 4], x, y, size, tr); out.append(last)
    return out


def reading_order(gs: list[Glyph]) -> list[int]:
    """Tokens right-to-left, each token left-to-right — the order one global reversal needs."""
    tokens, cur = [], []
    for i, g in enumerate(gs):
        cur.append(i)
        if g.cid == SPACE:
            tokens.append(cur); cur = []
    if cur:
        tokens.append(cur)
    return [i for tok in reversed(tokens) for i in tok]


def show(gs: list[Glyph], order: list[int], font: bytes, anchor: str, anchor_x: float) -> bytes:
    """One TJ for the visible glyphs with the anchor first; invisible copies follow as their own shows."""
    size = gs[0].size
    y = gs[0].y
    out = [b"/ReversedChars BMC\n", b"/%s %g Tf\n" % (font, size),
           b"1 0 0 -1 %.4f %.4f Tm\n" % (anchor_x, y), b"[<%s> 0" % anchor.encode()]
    pen = anchor_x
    for i in order:
        g = gs[i]
        if g.tr:
            continue
        delta = g.x - pen
        if abs(delta) > 1e-6:
            out.append(b" %.3f" % (-delta * 1000.0 / size))
        out.append(b" <%s>" % g.cid.encode())
        pen = g.x + g.adv
    out.append(b" ] TJ\n")
    for g in gs:
        if g.tr:
            out.append(b"3 Tr\n1 0 0 -1 %.4f %.4f Tm\n<%s> Tj\n0 Tr\n" % (g.x, g.y, g.cid.encode()))
    out.append(b"EMC\n")
    return b"".join(out)


def main(argv: list[str]) -> int:
    src, dst = argv[0], argv[1]
    y0 = float(argv[argv.index("--y") + 1]) if "--y" in argv else 18.0
    anchor_x = float(argv[argv.index("--anchor-x") + 1]) if "--anchor-x" in argv else 470.0
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    raw = page["/Contents"].read_bytes()
    out, pos, hit = [], 0, 0
    for m in BLOCK.finditer(raw):
        block = m.group(0)
        ys = [float(t.group(2)) for t in TM.finditer(block)]
        if not (ys and any(abs(y - y0) < 1.0 for y in ys)):
            continue
        start = block.find(b"/ReversedChars BMC")
        end = block.find(b"EMC", start)
        if start < 0 or end < 0:
            raise SystemExit("the line carries no /ReversedChars run: nothing to rebuild")
        gs = glyphs_of(block[start:end])
        if not gs:
            raise SystemExit("the run parsed to zero glyphs")
        font = b"F4"
        for t in re.finditer(rb"/(F\d+)\s+([\d.]+)\s+Tf", block[:start]):
            font = t.group(1)
        out.append(raw[pos:m.start()])
        out.append(block[:start] + show(gs, reading_order(gs), font, "066A", anchor_x) + block[end + 3:])
        pos = m.end(); hit += 1
    out.append(raw[pos:])
    if not hit:
        raise SystemExit(f"no block at y={y0}")
    page["/Contents"].write(b"".join(out))
    pdf.save(dst)
    print(f"rebuilt {hit} line(s) at y={y0}, anchor x={anchor_x} -> {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
