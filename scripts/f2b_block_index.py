#!/usr/bin/env python3
"""F2b: index the text layer block by block, then dump the glyphs of the blocks that carry a needle.

Built for the lam-alef defect: the copied word is wrong, so the question is where the layer actually put
each glyph — CID, x, render mode, size — relative to the letters it stands for.

Usage:
    python scripts/f2b_block_index.py IN.pdf "ابتخ"        # index + glyph dump of matching blocks
    python scripts/f2b_block_index.py IN.pdf --all         # one line per block
"""
from __future__ import annotations

import re
import sys

import pikepdf

TOKEN = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                   rb"|3 Tr|0 Tr|<([0-9A-Fa-f]{4,})>\s*Tj")


def cmap_of(font) -> dict[int, str]:
    data = font["/ToUnicode"].read_bytes().decode("latin-1")
    return {int(a, 16): "".join(chr(int(b[i:i + 4], 16)) for i in range(0, len(b), 4))
            for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", data)}


def glyphs(block: bytes, fonts: dict[str, dict[int, str]]):
    font, size, x, y, tr = None, 0.0, 0.0, 0.0, 0
    out = []
    for t in TOKEN.finditer(block):
        if t.group(1):
            font, size = "/" + t.group(1).decode(), float(t.group(2))
        elif t.group(3):
            x, y = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            x += float(t.group(5))
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(7):
            h = t.group(7).decode()
            for i in range(0, len(h), 4):
                cid = int(h[i:i + 4], 16)
                out.append((round(x, 2), cid, fonts.get(font, {}).get(cid, ""), tr, size))
    return out


def main(argv: list[str]) -> int:
    path = argv[0]
    needle = None if "--all" in argv else (argv[1] if len(argv) > 1 else None)
    pdf = pikepdf.open(path)
    page = pdf.pages[0]
    fonts = {str(n): cmap_of(page["/Resources"]["/Font"][n])
             for n in page["/Resources"]["/Font"].keys()
             if "/ToUnicode" in page["/Resources"]["/Font"][n]}
    blocks = list(re.finditer(rb"BT\n(?:(?!ET\n).)*?ET\n", page["/Contents"].read_bytes(), re.S))
    print(f"{len(blocks)} block(s)")
    for i, m in enumerate(blocks):
        row = glyphs(m.group(0), fonts)
        text = "".join(r[2] for r in row)
        if needle is None:
            print(f"{i:3d} y={row[0][4] if row else 0:6.1f} size={row[0][3] if row else 0:5.1f} {text[:60]!r}")
        elif needle in text:
            print(f"--- block {i} y={row[0][4]:7.1f} size={row[0][3]} glyphs={len(row)}")
            for x, cid, ch, tr, size in row:
                print(f"    x={x:9.2f} cid={cid:04X} {ch!r:6s} tr={tr}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
