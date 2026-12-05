#!/usr/bin/env python3
"""F2b defect 1: what the lam-alef cluster looks like in the text layer, glyph by glyph.

The complaint is measured, not assumed: `الاختبار` is copied `االختبار` at 8.4pt and correct at 14pt.
So the question is what differs between the two sizes at the level of glyphs — the CID each one carries,
its ToUnicode, its x, its render mode — and where `fix_text_layer` decided to make the pair.

Usage:
    python scripts/f2b_lamalef_probe.py IN.pdf "الاختبار"
"""
from __future__ import annotations

import re
import sys

import pikepdf

BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TM = re.compile(rb"1 0 0 -1 ([\d.]+) ([\d.]+) Tm")
TOKEN = re.compile(rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                   rb"|3 Tr|0 Tr|<([0-9A-Fa-f]{4,})>\s*Tj")


def cmap_of(font) -> dict[int, str]:
    data = font["/ToUnicode"].read_bytes().decode("latin-1")
    table: dict[int, str] = {}
    for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*>", data):
        table[int(src, 16)] = "".join(chr(int(dst[i:i + 4], 16)) for i in range(0, len(dst), 4))
    for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", data):
        for k, cid in enumerate(range(int(lo, 16), int(hi, 16) + 1)):
            table.setdefault(cid, chr(int(dst, 16) + k))
    return table


def main(argv: list[str]) -> int:
    path, needle = argv[0], argv[1]
    pdf = pikepdf.open(path)
    page = pdf.pages[0]
    fonts = {"/" + str(n).lstrip("/"): cmap_of(page["/Resources"]["/Font"][n])
             for n in page["/Resources"]["/Font"].keys()
             if "/ToUnicode" in page["/Resources"]["/Font"][n]}
    raw = page["/Contents"].read_bytes().decode("latin-1")
    for block in re.findall(r"BT\n(?:(?!ET\n).)*?ET\n", raw, re.S):
        font, size, x, y, tr = None, 0.0, 0.0, 0.0, 0
        row = []
        for t in TOKEN.finditer(block.encode("latin-1")):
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
                    row.append((round(x, 2), cid, fonts.get(font, {}).get(cid, ""), tr, size))
        text = "".join(r[2] for r in row if r[3] != 3)
        if needle in text:
            print(f"--- y={y:7.2f} size={size} font={font} glyphs={len(row)}")
            for xg, cid, ch, trg, sz in row:
                print(f"    x={xg:8.2f} cid={cid:04X} {ch!r:6s} tr={trg}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
