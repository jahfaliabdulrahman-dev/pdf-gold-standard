#!/usr/bin/env python3
"""Which edge positions make PDFKit reverse the tail? A controlled A/B on the PRE-CHANGE build.

The input is a build produced by the PRE-CHANGE writer (`f7fdb4e`, no tail rule). Rebuild it with
`git checkout f7fdb4e -- scripts/fix_text_layer.py` on a scratch copy, or point `F2D_OLD_BUILD` at a
directory of such PDFs. Each candidate pair is applied to a copy, so the two edges are tested
independently of the writer's own pen arithmetic.

Run:  F2D_OLD_BUILD=<dir of pre-change PDFs> .venv/bin/python experiments/f2d/probe_b3.py
"""
from __future__ import annotations

import json
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c"),
                os.path.join(PROJ, "experiments", "f2d")]

from f2d_marks import add_marks, pixel_gate, readers_text  # noqa: E402

PDFS = os.environ.get("F2D_OLD_BUILD", os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-old"))
OUT = os.environ.get("F2D_PROBE_OUT", os.path.expanduser("~/.hermes/cache/scratch/f2d/b3"))


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    src = os.path.join(PDFS, "Simplified_Invoice.pdf")   # a PRE-CHANGE build of the sample
    left = 119.375
    combos = {
        "left+after-space": [(left, 462.0, 12.8), (232.65, 462.0, 12.8)],
        "left+after-letter": [(left, 462.0, 12.8), (225.6, 462.0, 12.8)],
        "after-letter+after-space": [(225.6, 462.0, 12.8), (232.65, 462.0, 12.8)],
        "left-only": [(left, 462.0, 12.8)],
        "after-space-only": [(232.65, 462.0, 12.8)],
    }
    report = {}
    for tag, marks in combos.items():
        out = os.path.join(OUT, f"{tag}.pdf")
        add_marks(src, out, marks, mark="\u200f", inside=True)
        texts = readers_text(out)
        report[tag] = {"marks": marks, "pixels": pixel_gate(src, out)["identical"],
                       "pdfkit": [l for l in texts["pdfkit"]["text"].splitlines() if "23333" in l],
                       "pdfium": [l for l in texts["pdfium"]["text"].splitlines() if "23333" in l]}
        print(f"{tag:26} pixels={report[tag]['pixels']}")
        print(f"   pdfkit {report[tag]['pdfkit']}")
        print(f"   pdfium {report[tag]['pdfium']}")
    with open(os.path.join(OUT, "probe-b3.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
