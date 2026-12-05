#!/usr/bin/env python3
"""F2b probe: does PDFium sort a line by the object's matrix origin or by its first glyph?

STATUS — this probe does NOT answer its own question yet, and the measurement says why. On
`standard-clear` the rebuilt line extracts as 33 characters where the page has 26, and its leftmost glyph
sits at x=326 instead of 397: the rebuild moves glyphs and mints spaces, so any change in the extracted
order could be the damage rather than the sort. A probe whose geometry is not identical proves nothing
about order, so the single-object design (diagnosis §3-c-2) is adopted instead of this two-object route —
it removes the sort from the question. Kept as a recorded negative result, and as the parser it already
carries (CID -> unicode per font, per-glyph x and signed advance).

The question it was built for decides the design, so it must be answered by measurement not by reading:

  variant "true"      every object keeps its own origin, the Arabic run is MOVED TO THE FRONT of the
                      stream — if PDFium sorts by origin, nothing changes (the Latin stays first);
  variant "tied"      every object's origin is the line's left edge and each glyph is moved back to its
                      own x with a Td — if the sort honours the tie, the stream order decides.

Both variants print what PDFium extracts for that line, next to the untouched page.

Usage:
    python scripts/f2b_origin_probe.py IN.pdf OUTDIR [--y 18]
"""
from __future__ import annotations

import os
import re
import sys

import pikepdf

BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TOK = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                 rb"|3 Tr|0 Tr|(<[0-9A-Fa-f]{4,}>) Tj|/ReversedChars BMC|EMC")

#: cid -> unicode for every font of the page, so a unit can be classified without guessing from its number.
def cmaps(page) -> dict[str, dict[int, str]]:
    out = {}
    for name in page["/Resources"]["/Font"].keys():
        font = page["/Resources"]["/Font"][name]
        if "/ToUnicode" not in font:
            out[name] = {}
            continue
        data = font["/ToUnicode"].read_bytes().decode("latin-1")
        table: dict[int, str] = {}
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*>", data):
            table[int(src, 16)] = "".join(chr(int(dst[i:i + 4], 16)) for i in range(0, len(dst), 4))
        for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", data):
            for k, cid in enumerate(range(int(lo, 16), int(hi, 16) + 1)):
                table.setdefault(cid, chr(int(dst, 16) + k))
        out["/" + str(name).lstrip("/")] = table
    return out


class Unit:
    __slots__ = ("x", "y", "font", "size", "cid", "tr", "rev", "adv", "ch")

    def __init__(self, x, y, font, size, cid, tr, rev, ch):
        self.x, self.y, self.font, self.size, self.cid, self.tr, self.rev, self.ch = x, y, font, size, cid, tr, rev, ch
        self.adv = 0.0


def parse(block: bytes, table: dict[str, dict[int, str]]) -> list[Unit]:
    units: list[Unit] = []
    x = y = 0.0
    font, size, tr, rev = None, 0.0, 0, 0
    last = None
    for t in TOK.finditer(block):
        if t.group(1):
            font, size = "/" + t.group(1).decode(), float(t.group(2))
        elif t.group(3):
            x, y = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            dx = float(t.group(5)); x += dx
            if last is not None:          # the Td that follows a glyph IS its advance — negative on an RTL line
                last.adv = dx
                last = None
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(0) == b"/ReversedChars BMC":
            rev += 1
        elif t.group(0) == b"EMC":
            rev = max(0, rev - 1)
        elif t.group(7):
            h = t.group(7).decode()[1:-1]
            for i in range(0, len(h), 4):
                cid = h[i:i + 4]
                ch = table.get(font or "", {}).get(int(cid, 16), "")
                last = Unit(x, y, font, size, cid, tr, rev > 0, ch)
                units.append(last)
    return units


def recipe_a(units: list[Unit]) -> list[Unit]:
    """Arabic in reading order, then the separator cluster, then the Latin run — each part keeps its own
    internal order, so a merged run is never re-sorted by an arithmetic the probe would have to redo."""
    arabic = [u for u in units if u.rev]
    rest = [u for u in units if not u.rev]
    rest.sort(key=lambda u: u.x)
    last_letter = max((i for i, u in enumerate(rest) if u.ch.isalpha() and not u.rev), default=-1)
    latin, tail = rest[:last_letter + 1], rest[last_letter + 1:]
    return sorted(arabic, key=lambda u: -u.x) + tail + latin


def rebuild(order: list[Unit], tie: bool) -> bytes:
    if not order:
        return b""
    left = min(u.x for u in order)
    top = min(u.y for u in order)
    start = left if tie else order[0].x
    out = [b"BT\n", b"1 0 0 -1 %.4f %.4f Tm\n" % (start, top),
           b"/%s %s Tf\n" % (order[0].font.encode(), str(order[0].size).encode())]
    pen, font, tr, rev, y = start, order[0].font, 0, False, order[0].y
    for u in order:
        if u.font != font:
            out.append(b"/%s %s Tf\n" % (u.font.encode(), str(u.size).encode())); font = u.font
        if u.y != y:
            out.append(b"%.4f %.4f Td\n" % (u.x - pen, u.y - y)); pen, y = u.x, u.y
        elif abs(u.x - pen) > 1e-6:
            out.append(b"%.4f 0 Td\n" % (u.x - pen))
        if u.rev and not rev:
            out.append(b"/ReversedChars BMC\n"); rev = True
        elif not u.rev and rev:
            out.append(b"EMC\n"); rev = False
        if u.tr != tr:
            out.append(b"3 Tr\n" if u.tr == 3 else b"0 Tr\n"); tr = u.tr
        out.append(b"<%s> Tj\n" % u.cid.encode())
        pen = u.x + u.adv
    if rev:
        out.append(b"EMC\n")
    if tr:
        out.append(b"0 Tr\n")
    out.append(b"ET\n")
    return b"".join(out)


def variant(src: str, dst: str, y0: float, mode: str) -> int:
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    table = cmaps(page)
    raw = page["/Contents"].read_bytes()
    out, pos, hit = [], 0, 0
    for m in BLOCK.finditer(raw):
        units = parse(m.group(0), table)
        if units and any(abs(u.y - y0) < 1.0 for u in units):
            order = recipe_a(units)
            if mode == "true":
                order = sorted(order, key=lambda u: (0 if u.rev else 1))   # Arabic first in the STREAM only
            out.append(raw[pos:m.start()]); out.append(rebuild(order, tie=(mode == "tied"))); pos = m.end(); hit += 1
    out.append(raw[pos:])
    page["/Contents"].write(b"".join(out))
    pdf.save(dst)
    return hit


def read(path: str) -> str:
    import pypdfium2 as pdfium
    return pdfium.PdfDocument(path)[0].get_textpage().get_text_range().splitlines()[0]


def main(argv: list[str]) -> int:
    src, outdir = argv[0], argv[1]
    y0 = float(argv[argv.index("--y") + 1]) if "--y" in argv else 18.0
    os.makedirs(outdir, exist_ok=True)
    print(f"{'untouched':10s} {read(src)!r}")
    for mode in ("true", "tied"):
        dst = os.path.join(outdir, f"{mode}.pdf")
        n = variant(src, dst, y0, mode)
        if not n:
            raise SystemExit(f"no block at y={y0}")
        print(f"{mode:10s} {read(dst)!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
