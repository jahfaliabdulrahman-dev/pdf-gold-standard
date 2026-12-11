#!/usr/bin/env python3
"""Measure an L-2 candidate against its base: pixels (PDFium + MuPDF), reader pages/words, structure.

    python experiments/l2-merge/measure_l2.py base.pdf cand.pdf [base2 cand2 ...]

The command FAILS (exit 1) on a page-count change, a moved pixel page, a moved reader page/word in a
required reader (pdfium/mupdf/poppler), or a `/ReversedChars` inside a Form XObject (out of scope).
Optional readers (pdfkit/pdfminer/pdfjs) are reported but never turn a pass into a failure.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys

import pikepdf
import pymupdf

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import text_contract  # noqa: E402
from conformance.readers import available, pages_many  # noqa: E402
from render_sha import page_hashes  # noqa: E402  — the repo's one 150 dpi PDFium definition

REQUIRED = ("pdfium", "mupdf", "poppler")
OPTIONAL = ("pdfkit", "pdfminer", "pdfjs")
EMC = re.compile(rb"(?<![A-Za-z])EMC(?![A-Za-z])")


def mupdf_hashes(path, dpi=150):
    doc = pymupdf.open(path)
    m = pymupdf.Matrix(dpi / 72, dpi / 72)
    return [hashlib.sha256(page.get_pixmap(matrix=m, alpha=False).samples).hexdigest() for page in doc]


def content(pdf):
    for page in pdf.pages:
        c = page.obj.get("/Contents")
        if c is None:
            yield b""
        elif isinstance(c, pikepdf.Array):
            yield b"".join(s.read_bytes() + b"\n" for s in c)
        else:
            yield c.read_bytes()


def diagnostics(path):
    with pikepdf.open(path) as pdf:
        rev = bmc = emc = 0
        for data in content(pdf):
            rev += data.count(b"/ReversedChars")
            bmc += data.count(b" BMC")
            emc += len(EMC.findall(data))
        pt = pdf.Root.get("/StructTreeRoot", {}).get("/ParentTree")
        raw = pt.unparse() if pt is not None else b""
        pth = hashlib.sha256(raw if isinstance(raw, bytes) else raw.encode()).hexdigest()
        return rev, bmc, emc, pth[:16]


def form_rev_count(path):
    """Form XObjects carrying /ReversedChars — outside this page-stream experiment."""
    with pikepdf.open(path) as pdf:
        n = 0
        for obj in pdf.objects:
            try:
                if isinstance(obj, pikepdf.Stream) and obj.get("/Subtype") == pikepdf.Name("/Form") \
                        and b"/ReversedChars" in obj.read_bytes():
                    n += 1
            except Exception:
                continue
        return n


def words(text):
    return text_contract.words(text)


def main():
    args = sys.argv[1:]
    if not args or len(args) % 2:
        raise SystemExit("give base/candidate pairs")
    ok, missing = available()
    print("readers available:", ", ".join(sorted(ok)), "| missing:", ", ".join(sorted(missing)) or "none")
    failures = 0
    for k in range(0, len(args), 2):
        a, b = args[k], args[k + 1]
        print(f"== {os.path.basename(a)} -> {os.path.basename(b)}")
        print("  diagnostics rev/bmc/emc/ParentTree-raw:", diagnostics(a), "->", diagnostics(b))
        forms = (form_rev_count(a), form_rev_count(b))
        if forms != (0, 0):
            print(f"  FAIL form XObjects with /ReversedChars: {forms}; this tool reads page streams only")
            failures += 1
        for engine in ("pdfium", "mupdf"):
            ha = page_hashes(a, 150) if engine == "pdfium" else mupdf_hashes(a)
            hb = page_hashes(b, 150) if engine == "pdfium" else mupdf_hashes(b)
            if len(ha) != len(hb):
                print(f"  FAIL {engine} page counts {len(ha)} vs {len(hb)}")
                failures += 1
                continue
            moved = [i + 1 for i, (x, y) in enumerate(zip(ha, hb)) if x != y]
            print(f"  {engine:6s} pages {len(ha)}/{len(hb)} · moved {len(moved)} {moved[:8]}")
            failures += bool(moved)
        for reader in REQUIRED + OPTIONAL:
            if reader not in ok:
                line = f"  {reader:6s} n/a ({missing.get(reader, '')[:60]})"
                print(line)
                if reader in REQUIRED:
                    failures += 1
                continue
            pages = pages_many(reader, [a, b])
            if pages is None:
                print(f"  {reader:6s} cannot name pages")
                failures += reader in REQUIRED
                continue
            pa, pb = pages
            if len(pa) != len(pb):
                print(f"  FAIL {reader} page counts {len(pa)} vs {len(pb)}")
                failures += 1
                continue
            page_moved = [i + 1 for i, (x, y) in enumerate(zip(pa, pb)) if x != y]
            word_moved = [i + 1 for i, (x, y) in enumerate(zip(pa, pb)) if words(x) != words(y)]
            print(f"  {reader:6s} pages {len(pa)}/{len(pb)} · text moved {len(page_moved)} {page_moved[:8]} "
                  f"· words moved {len(word_moved)} {word_moved[:8]}")
            if reader in REQUIRED:
                failures += bool(page_moved or word_moved)
    print("PASS — no required movement" if not failures else f"FAIL — {failures} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
