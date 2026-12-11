#!/usr/bin/env python3
"""Measure an L-2 candidate against its base: pixels (PDFium + MuPDF), reader pages/words, structure.

    python experiments/l2-merge/measure_l2.py base.pdf cand.pdf [base2 cand2 ...]

Every pair is one built document before/after the marker merge. The output is deliberately
machine-checkable: SAME/MOVED per page per engine, and the first page whose reader text differs.
"""
from __future__ import annotations

import hashlib
import os
import sys

import pikepdf
import pymupdf
import pypdfium2 as pdfium

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import text_contract  # noqa: E402
from conformance.readers import available, pages_many  # noqa: E402


def pdfium_hashes(path, dpi=150):
    doc = pdfium.PdfDocument(path)
    scale = dpi / 72
    return [hashlib.sha256(page.render(scale=scale).to_pil().tobytes()).hexdigest() for page in doc]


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


def counts(path):
    with pikepdf.open(path) as pdf:
        rev = bmc = emc = 0
        for data in content(pdf):
            rev += data.count(b"/ReversedChars")
            bmc += data.count(b" BMC")
            emc += data.count(b"\nEMC")
        pt = pdf.Root.get("/StructTreeRoot", {}).get("/ParentTree")
        raw = pt.unparse() if pt is not None else b""
        pth = hashlib.sha256(raw if isinstance(raw, bytes) else raw.encode()).hexdigest()
        st = pdf.Root.get("/StructTreeRoot")
        # a stable structure fingerprint: the number tree's own entries
        nums = st.get("/ParentTree", {}).get("/Nums") if st is not None else None
        numhash = hashlib.sha256(str(nums).encode()).hexdigest() if nums is not None else "-"
        return rev, bmc, emc, pth[:16], numhash[:16]


def compare(name, a, b, dpi=150):
    fn = pdfium_hashes if name == "pdfium" else mupdf_hashes
    ha, hb = fn(a, dpi), fn(b, dpi)
    diffs = [i + 1 for i, (x, y) in enumerate(zip(ha, hb)) if x != y]
    print(f"  {name:6s} pages {len(ha)}/{len(hb)} · moved {len(diffs)} {diffs[:8]}")
    return diffs


def words(text):
    return text_contract.words(text)


def main():
    args = sys.argv[1:]
    if len(args) % 2:
        raise SystemExit("give base/candidate pairs")
    ok, missing = available()
    print("readers available:", ", ".join(sorted(ok)), "| missing:", ", ".join(sorted(missing)) or "none")
    for k in range(0, len(args), 2):
        a, b = args[k], args[k + 1]
        print(f"== {os.path.basename(a)} -> {os.path.basename(b)}")
        print("  content counts (rev/bmc/emc/ParentTree/PTnums):", counts(a), "->", counts(b))
        for engine in ("pdfium", "mupdf"):
            compare(engine, a, b)
        for reader in ("pdfium", "mupdf", "poppler", "pdfkit", "pdfminer", "pdfjs"):
            if reader not in ok:
                print(f"  {reader:6s} n/a ({missing.get(reader, '')[:60]})")
                continue
            pages = pages_many(reader, [a, b])
            if pages is None:
                print(f"  {reader:6s} cannot name pages")
                continue
            pa, pb = pages
            page_moved = [i + 1 for i, (x, y) in enumerate(zip(pa, pb)) if x != y]
            word_moved = [i + 1 for i, (x, y) in enumerate(zip(pa, pb)) if words(x) != words(y)]
            print(f"  {reader:6s} pages {len(pa)}/{len(pb)} · text moved {len(page_moved)} {page_moved[:8]} "
                  f"· words moved {len(word_moved)} {word_moved[:8]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
