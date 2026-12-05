#!/usr/bin/env python3
"""F2b: index the text layer block by block, then dump the glyphs of the blocks that carry a needle.

Built for the lam-alef defect: the copied word is wrong, so the question is where the layer actually put each
glyph — CID, x, y, render mode, size — relative to the letters it stands for.

The x of a glyph is the PEN, not the line origin: `Td` offsets from the start of the current line
(ISO 32000-1:2008 §9.4.2, Table 108) while a show moves `Tm` alone (§9.4.3, Table 109), so two shows with no
`Td` between them sit one glyph-width apart. The pen comes from `fix_text_layer.pen_offsets` — the same pass the
writer uses — and the widths from `fix_text_layer.parse_w`, so this probe cannot drift from the fix it measures.
A show the pen pass did not see is a `KeyError`, not an x of 0.

Usage:
    python scripts/f2b_block_index.py IN.pdf "ابتخ"        # index + glyph dump of matching blocks
    python scripts/f2b_block_index.py IN.pdf --all         # one line per block
"""
from __future__ import annotations

import os
import re
import sys

import pikepdf

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)),
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import fix_text_layer as ftl  # noqa: E402  — one pen, one width table

TOKEN = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm"
                   rb"|(-?[\d.]+) (-?[\d.]+) Td|3 Tr|0 Tr|<([0-9A-Fa-f]{4,})>\s*Tj")


def widths_of(font) -> dict[int, float]:
    """`{cid: width}` from the font's own `/W`, through the writer's parser."""
    return ftl.parse_w(font.DescendantFonts[0]["/W"])


def glyphs(block: bytes, fontmap: dict, cmaps: dict[str, dict[int, str]],
           widths: dict[str, dict[int, float]]):
    """`[(x, y, cid, text, render mode, size)]`, x being the pen (see the module docstring)."""
    pen = ftl.pen_offsets(block, fontmap, ftl.FontState)
    font, size, tr, ox, oy = None, 0.0, 0, 0.0, 0.0
    out = []
    for t in TOKEN.finditer(block):
        if t.group(1):
            font, size = "/" + t.group(1).decode(), float(t.group(2))
        elif t.group(3):
            ox, oy = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            ox += float(t.group(5)); oy += float(t.group(6))
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(7):
            h = t.group(7).decode()
            x = ox + pen[t.start()]
            for i in range(0, len(h), 4):
                cid = int(h[i:i + 4], 16)
                out.append((round(x, 2), round(oy, 2), cid, cmaps.get(font, {}).get(cid, ""), tr, size))
                x += widths.get(font, {}).get(cid, 0.0) / 1000 * size
    return out


FONTS: dict[str, pikepdf.Object] = {}


def main(argv: list[str]) -> int:
    path = argv[0]
    needle = None if "--all" in argv else (argv[1] if len(argv) > 1 else None)
    pdf = pikepdf.open(path)
    for page_no, page in enumerate(pdf.pages):
        FONTS.clear()
        for n in page["/Resources"]["/Font"].keys():
            FONTS[str(n)] = page["/Resources"]["/Font"][n]
        cmaps = {name: ftl.FontState(F).map for name, F in FONTS.items()
                 if F.get("/Subtype") == "/Type0" and "/ToUnicode" in F}
        widths = {name: widths_of(F) for name, F in FONTS.items()
                  if F.get("/Subtype") == "/Type0" and "/W" in F.DescendantFonts[0]}
        blocks = list(re.finditer(rb"BT\n(?:(?!ET\n).)*?ET\n", page["/Contents"].read_bytes(), re.S))
        print(f"page {page_no + 1}: {len(blocks)} block(s)")
        for i, m in enumerate(blocks):
            row = glyphs(m.group(0), FONTS, cmaps, widths)
            text = "".join(r[3] for r in row)
            if needle is None:
                y, size = (row[0][1], row[0][5]) if row else (0.0, 0.0)
                print(f"{i:3d} y={y:7.1f} size={size:5.1f} {text[:60]!r}")
            elif needle in text:
                y, size = (row[0][1], row[0][5]) if row else (0.0, 0.0)
                print(f"--- page {page_no + 1} block {i} y={y:7.1f} size={size} glyphs={len(row)}")
                for x, gy, cid, ch, tr, gsize in row:
                    print(f"    x={x:9.2f} y={gy:7.2f} cid={cid:04X} {ch!r:6s} tr={tr} size={gsize}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
