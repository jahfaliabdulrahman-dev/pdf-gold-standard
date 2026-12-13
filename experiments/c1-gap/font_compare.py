#!/usr/bin/env python3
"""Compare embedded font glyph counts and alias GIDs between the raw and C1 builds."""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import pikepdf  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402


def fonts(path):
    pdf = pikepdf.open(path)
    out = {}
    for page in pdf.pages:
        for name, F in page.Resources.get("/Font", {}).items():
            if F.get("/Subtype") != "/Type0" or "*" in str(F.BaseFont) and False:
                continue
            key = str(F.BaseFont)
            D = F.DescendantFonts[0]
            tt = TTFont(io.BytesIO(D.FontDescriptor.FontFile2.read_bytes()))
            m = D.get("/CIDToGIDMap")
            gidmap = m.read_bytes() if isinstance(m, pikepdf.Stream) else None
            maxgid = max(int.from_bytes(gidmap[2 * c:2 * c + 2], "big") for c in range(len(gidmap) // 2)) if gidmap else None
            out[key] = (tt["maxp"].numGlyphs, len(tt.getGlyphOrder()), maxgid, len(gidmap) // 2 if gidmap else None)
    return out


def main():
    raw = fonts(os.environ["RAW"])
    fixed = fonts(os.environ["FIXED"])
    for key in sorted(set(raw) | set(fixed)):
        print(key, "raw", raw.get(key), "fixed", fixed.get(key))


if __name__ == "__main__":
    main()
