#!/usr/bin/env python3
"""C1 font audit: every CID's /W versus the font program's hmtx, and the new alias GIDs."""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import pikepdf  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402

from fix_text_layer import parse_w  # noqa: E402


def main():
    pdf = pikepdf.open(os.environ["PDF_PATH"])
    seen = set()
    for page in pdf.pages:
        for name, F in page.Resources.get("/Font", {}).items():
            if F.get("/Subtype") != "/Type0" or F.objgen in seen:
                continue
            seen.add(F.objgen)
            D = F.DescendantFonts[0]
            tt = TTFont(io.BytesIO(D.FontDescriptor.FontFile2.read_bytes()))
            order = tt.getGlyphOrder()
            hmtx = tt["hmtx"].metrics
            upem = tt["head"].unitsPerEm
            W = parse_w(D.get("/W", []))
            dw = float(D.get("/DW", 1000))
            m = D.get("/CIDToGIDMap")
            gidmap = m.read_bytes() if isinstance(m, pikepdf.Stream) else None
            bad = 0
            for cid, width in W.items():
                gid = cid if gidmap is None else int.from_bytes(gidmap[2 * cid:2 * cid + 2], "big")
                if gid >= len(order):
                    bad += 1
                    continue
                fw = hmtx[order[gid]][0] * 1000 / upem
                if abs(width - fw) > 0.001:
                    bad += 1
                    if bad <= 5:
                        print("  %s cid %d /W %.4f font %.4f" % (name, cid, width, fw))
            print("%s: glyphs %d · /W %d · non-drawn/all-CID mismatches %d (not diagnostic of C1; use drawn_widths.py) · gidmap %s "
                  "(new GIDs: see font_compare.py; post-v3 regenerates names)" % (name, len(order), len(W), bad, "yes" if gidmap else "Identity"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
