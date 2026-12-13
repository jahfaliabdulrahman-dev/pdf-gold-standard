#!/usr/bin/env python3
"""Measure a descent variant against Acrobat's word list (the REPORT.md table).

The writer has one production rule (0.60 em, all-or-nothing per page, 4 pt row
clearance).  This probe is the measurement instrument that chose it: it
overrides the rule in memory, writes a variant, and compares Acrobat's words
page by page.  A broken word changes the token multiset; a word that merely
moved leaves it equal (the report's page-6 label reorder is the second kind).

    python experiments/table-separator/descent_probe.py report.pdf \
        --mode emscale --value 0.55 --expect 48 --label report
    python experiments/table-separator/descent_probe.py guide-v2-ar.pdf \
        --mode fixed --value 0 --expect 28 --label guide

macOS only (Acrobat); exits 2 with a named reason elsewhere.
"""
import argparse
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import pikepdf  # noqa: E402
import pymupdf  # noqa: E402
import add_separator as A  # noqa: E402
import acrobat_words as AW  # noqa: E402


def apply_variant(mode, value):
    """Override the production rule, in memory, for one measurement."""
    A.MIN_ROW_CLEARANCE_PT = 0.0  # allow the variant on every page
    if mode == "emscale":
        A.DESCENT_EM = value
        A.MAX_DESCENT_PT = 6.0
    else:  # fixed page points, independent of the font size
        A.DESCENT_EM = 99.0
        A.MAX_DESCENT_PT = value


def compare(base, sep):
    broken = 0
    reordered = []
    details = []
    for page, (before, after) in enumerate(zip(base, sep), 1):
        base_words = [w for w in before if w.strip() not in ("\u060c", "")]
        sep_words = [w for w in after if w.strip() not in ("\u060c", "")]
        if Counter(base_words) != Counter(sep_words):
            missing = Counter(base_words) - Counter(sep_words)
            extra = Counter(sep_words) - Counter(base_words)
            broken += sum(missing.values()) + sum(extra.values())
            details.append((page, list(missing.items())[:4], list(extra.items())[:4]))
        elif base_words != sep_words:
            reordered.append(page)
    return broken, reordered, details


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--mode", choices=("emscale", "fixed"), default="emscale")
    ap.add_argument("--value", type=float, required=True)
    ap.add_argument("--out", help="variant PDF (default: a temporary file, never the repository)")
    ap.add_argument("--expect", type=int, help="expected number of new tokens")
    ap.add_argument("--label", default="document")
    args = ap.parse_args()
    if sys.platform != "darwin":
        print("NOT RUN — Acrobat text extraction is macOS-only", file=sys.stderr)
        return 2
    apply_variant(args.mode, args.value)
    out = args.out or str(Path(tempfile.gettempdir()) / (Path(args.base).stem + "-variant.pdf"))
    pdf = pikepdf.open(args.base)
    doc = pymupdf.open(args.base)
    cells, denominator = A.page_cells(pdf)
    A.insert(pdf, doc, cells, denominator, A.SEPARATORS["comma"])
    pdf.save(out)
    base = AW.acrobat_words(args.base)
    sep = AW.acrobat_words(out)
    broken, reordered, details = compare(base, sep)
    inserted = sum(len(page) for page in sep) - sum(len(page) for page in base)
    print(f"{args.label} {args.mode} {args.value}: Acrobat "
          f"{sum(len(p) for p in base)} -> {sum(len(p) for p in sep)} words · "
          f"inserted {inserted} · {broken} broken word(s) · reordered page(s) {reordered or 0}")
    for page, missing, extra in details[:5]:
        print(f"   page {page}: missing {missing!r} · extra {extra!r}")
    if args.expect is not None and inserted != args.expect:
        print(f"FAIL {args.label}: inserted {inserted}, expected {args.expect}")
        return 1
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
