#!/usr/bin/env python3
"""Does a direction mark inside the HTML survive into the PDF's text layer? Measured, not assumed.

The engine can only steer PDFium's line decision with characters it actually writes into the text
layer. If Chrome drops U+200E/U+200F while printing, then a mark placed in the template is not a lever
at all — and any plan built on "just add a mark" would be measuring the HTML, not the PDF.

The probe prints the same line six ways, renders each through the same Chrome the product uses, and
reads the page back with PDFium. Six identical lines mean the marks never arrived.

Usage:
    python3 scripts/f2b_marks_probe.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]

import pypdfium2 as pdfium                                   # noqa: E402
from conformance.adapters import chrome as chrome_adapter     # noqa: E402

#: name -> the exact text drawn on the page. LRM = U+200E (class L), RLM = U+200F (class R).
VARIANTS = {
    "A plain": "شركة اختبار | Test Company",
    "B rlm-in-separator": "شركة اختبار \u200f| Test Company",
    "C rlm-before-latin": "شركة اختبار | \u200fTest Company",
    "D lrm-around-latin": "شركة اختبار | \u200eTest Company\u200e",
    "E rlm-and-lrm": "شركة اختبار \u200f| \u200eTest Company\u200e",
    "F two-rlm": "شركة اختبار \u200f| \u200fTest Company",
}

PAGE = """<!DOCTYPE html><html dir="auto"><head><meta charset="utf-8">
<style>@page{{size:A4;margin:20mm}}body{{font-family:"IBM Plex Sans Arabic",sans-serif;font-size:12pt}}
p{{margin:6mm 0}}</style></head><body><p dir="rtl">{text}</p></body></html>"""


def first_line(text: str) -> str:
    with tempfile.TemporaryDirectory(prefix="f2b-marks-") as work:
        src = os.path.join(work, "page.html")
        pdf = os.path.join(work, "page.pdf")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(PAGE.format(text=text))
        chrome, _version = chrome_adapter.chrome_bin()
        subprocess.run([chrome, *chrome_adapter.launch_args(), f"--user-data-dir={os.path.join(work, 'p')}",
                        f"--print-to-pdf={pdf}", "file://" + src], check=True, capture_output=True)
        page = pdfium.PdfDocument(pdf)[0].get_textpage().get_text_range()
        return next(line for line in page.splitlines() if line.strip())


def main() -> int:
    seen = {}
    for label, text in VARIANTS.items():
        seen[label] = first_line(text)
        print(f"{label:22s} {seen[label]!r}", flush=True)
    distinct = set(seen.values())
    arrived = [label for label, line in seen.items() if "\u200e" in line or "\u200f" in line]
    print(f"\n{len(distinct)} distinct line(s) from {len(seen)} variants; "
          f"marks present in the extracted text: {arrived or 'none'}")
    if not arrived:
        print("the marks do NOT reach the text layer — a mark in the template is not a lever")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
