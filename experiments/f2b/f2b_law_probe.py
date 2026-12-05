#!/usr/bin/env python3
"""Measure the ONE rule that decides whether a mixed line can be copied: the segment count.

Why this exists: PDFium's line builder cuts the line buffer into direction segments and reverses the
WHOLE segment list when `nR2L > nL2R` (`core/fxcrt/fx_bidi.cpp:79-91,102-106`), then walks it once
(`core/fpdftext/cpdf_textpage.cpp:853-889`). One global reversal cannot satisfy two multi-word phrases
in two directions, so the answer to "can this line be fixed in the text layer?" is decided by
(a) which side wins the count and (b) whether the Latin side is a single token.

The probe changes nothing but the seller's name in `conformance/corpus/invoices/standard-clear.xml`,
builds the real invoice through the real pipeline, and asks `scripts/invoice_text_measure.py` for the
verdict on `seller.name` — the same instrument the gate uses.

Usage:
    python3 scripts/f2b_law_probe.py            # every case
    python3 scripts/f2b_law_probe.py "2 arabic + 2 latin"
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")]

from pdf_gold.invoice.parse import parse_invoice          # noqa: E402
from pdf_gold.invoice.render import build                  # noqa: E402
import invoice_text_measure as measure                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = os.path.join(ROOT, "conformance/corpus/invoices/standard-clear.xml")

#: name -> label. The label names the segments each side produces: one R per Arabic word, one L per
#: Latin token (`INV-2026-001` is L + LW because the hyphen and the digits are weak).
CASES = {
    "1 arabic + 1 token": "شركة | TestCompany",
    "1 arabic + 1 latin": "شركة | Test Company",
    "2 arabic + 1 token": "شركة اختبار | TestCompany",
    "2 arabic + 2 latin": "شركة اختبار | Test Company",
    "3 arabic + 2 latin": "شركة اختبار إضافية | Test Company",
    "2 arabic + 3 latin": "شركة اختبار | Test Company Extra",
}


def with_seller_name(name: str, base: bytes) -> bytes:
    """The corpus document with one value replaced — everything else is the shipped template."""
    patched, count = re.subn(r"<cbc:RegistrationName>[^<]*</cbc:RegistrationName>",
                             f"<cbc:RegistrationName>{name}</cbc:RegistrationName>", base.decode(), count=1)
    if count != 1:
        raise SystemExit("the corpus carries no seller RegistrationName: the probe would measure nothing")
    return patched.encode()


def verdict(label: str, name: str, base: bytes) -> str:
    xml = with_seller_name(name, base)
    invoice = parse_invoice(xml)
    with tempfile.TemporaryDirectory(prefix="f2b-law-") as work:
        pdf = os.path.join(work, "case.pdf")
        build(xml, pdf)
        rows = {row["field"]: row for row in measure.sweep(measure.pdfium_lines(pdf), invoice)}
        row = rows["seller.name"]
        return f"{label:22s} {row['status']:15s} {row['got']!r}"


def main(argv: list[str]) -> int:
    base = open(CORPUS, "rb").read()
    for label in argv or list(CASES):
        print(verdict(label, CASES[label], base), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
