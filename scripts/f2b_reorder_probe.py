#!/usr/bin/env python3
"""F2b prototype probe: give one line the buffer order recipe A asks for, without moving a glyph.

What the built page looks like today (measured, `y=18`, one BT..ET):

    'Test Company | رابتخا ةكرش'      Latin first, Arabic stored visually inside /ReversedChars

The Arabic is already stored the way ISO 32000 wants it (visual order, tagged /ReversedChars). What is
wrong is the ORDER of the objects: PDFium sorts a line by the text object's origin
(`cpdf_textpage.cpp:949-959` uses `text_obj->GetPos()`), so the left-hand Latin run enters the buffer
first and the right-hand Arabic run last. Recipe A needs the opposite: the Arabic run first, in the
paragraph's reading order, then the separator, then the Latin words in logical order.

The probe sets every object of the line to the line's left edge and moves each glyph back to its own x
with a Td, so all origins tie, the x-sort keeps the stream order, and the stream order is the recipe.
Nothing is painted differently: every glyph lands on the coordinate it already had.

Usage:
    python scripts/f2b_reorder_probe.py IN.pdf OUT.pdf [--y 18]
"""
from __future__ import annotations

import re
import sys

import pikepdf

BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TOK = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                 rb"|3 Tr|0 Tr|(<[0-9A-Fa-f]{4,}>) Tj|(/ReversedChars) BMC|EMC")


class Unit:
    """One shown glyph: where it lands, in which font, and how much the pen advances after it."""
    __slots__ = ("x", "y", "font", "size", "cid", "tr", "rev", "adv")

    def __init__(self, x, y, font, size, cid, tr, rev):
        self.x, self.y, self.font, self.size, self.cid, self.tr, self.rev = x, y, font, size, cid, tr, rev
        self.adv = 0.0


def parse(block: bytes) -> list[Unit]:
    """Glyphs of one BT..ET in stream order, each with its absolute x and its advance."""
    units: list[Unit] = []
    x = y = 0.0
    font = None
    size = 0.0
    tr = 0
    rev = 0
    last = None
    for t in TOK.finditer(block):
        if t.group(1):
            font, size = t.group(1).decode(), float(t.group(2))
        elif t.group(3):
            x, y = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            dx = float(t.group(5))
            x += dx
            if last is not None and dx > 0:
                last.adv += dx
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(8):
            rev += 1
        elif t.group(0) == b"EMC":
            rev = max(0, rev - 1)
        elif t.group(7):
            h = t.group(7).decode()[1:-1]
            for i in range(0, len(h), 4):
                last = Unit(x, y, font, size, h[i:i + 4], tr, rev > 0)
                units.append(last)
    return units


def rebuild(units: list[Unit]) -> bytes:
    """Recipe A: Arabic run first in reading order, then the separator, then the Latin run in logical order.

    Reading order for the Arabic means descending x (the line is RTL, so the rightmost word comes first);
    logical order for the Latin means ascending x. The separator sits between them on the page and goes
    between them in the buffer.
    """
    if not units:
        return b""
    arabic = [u for u in units if u.rev]
    rest = [u for u in units if not u.rev]
    neutrals = [u for u in rest if u.cid in NEUTRAL_CIDS and u.tr != 3]
    latin = [u for u in rest if u not in neutrals]
    order = (sorted(arabic, key=lambda u: -u.x) + sorted(neutrals, key=lambda u: u.x)
             + sorted(latin, key=lambda u: u.x))
    left = min(u.x for u in units)
    top = min(u.y for u in units)
    out = [b"BT\n", b"/%s %s Tf\n" % (order[0].font.encode(), str(order[0].size).encode()),
           b"1 0 0 -1 %.4f %.4f Tm\n" % (left, top)]
    pen, font, tr, rev = left, order[0].font, 0, False
    for u in order:
        if u.font != font:
            out.append(b"/%s %s Tf\n" % (u.font.encode(), str(u.size).encode())); font = u.font
        if u.rev and not rev:
            out.append(b"/ReversedChars BMC\n"); rev = True
        elif not u.rev and rev:
            out.append(b"EMC\n"); rev = False
        if u.tr != tr:
            out.append(b"3 Tr\n" if u.tr == 3 else b"0 Tr\n"); tr = u.tr
        if abs(u.x - pen) > 1e-6:
            out.append(b"%.4f 0 Td\n" % (u.x - pen))
        out.append(b"<%s> Tj\n" % u.cid.encode())
        pen = u.x + u.adv
    if rev:
        out.append(b"EMC\n")
    if tr:
        out.append(b"0 Tr\n")
    out.append(b"ET\n")
    return b"".join(out)


#: cids that are a space or the `|` separator in the shipped subsets — the separator cluster of any line.
NEUTRAL_CIDS = {"0003"}


def main(argv: list[str]) -> int:
    src, dst = argv[0], argv[1]
    want_y = float(argv[argv.index("--y") + 1]) if "--y" in argv else 18.0
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    raw = page["/Contents"].read_bytes()
    hit = 0
    out = []
    pos = 0
    for m in BLOCK.finditer(raw):
        block = m.group(0)
        units = parse(block)
        ys = {round(u.y, 1) for u in units}
        if units and any(abs(y - want_y) < 1.0 for y in ys):
            out.append(raw[pos:m.start()]); out.append(rebuild(units)); pos = m.end(); hit += 1
    out.append(raw[pos:])
    if not hit:
        raise SystemExit(f"no block at y={want_y}: nothing rebuilt")
    page["/Contents"].write(b"".join(out))
    pdf.save(dst)
    print(f"rebuilt {hit} block(s) at y={want_y} -> {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
