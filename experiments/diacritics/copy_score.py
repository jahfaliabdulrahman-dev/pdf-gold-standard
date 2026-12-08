#!/usr/bin/env python3
"""Word-sequence copy score for the diacritics variants (PDFium and MuPDF against ayat.json).

The selection probe says whether the boxes are inside the page; this says whether a fix candidate keeps the
copy order the writer exists to produce. `want` is the Quran text from ayat.json (the fixture's source), so
the score is words-in-order, not a similarity to the PDF.

Usage: python3 experiments/diacritics/copy_score.py <pdf> [<pdf> ...]
"""
import difflib
import json
import os
import re
import sys
import unicodedata

import pymupdf
import pypdfium2

HERE = os.path.dirname(os.path.abspath(__file__))
CTRL = re.compile("[\u2060\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c\u0640\x00\u200b\u200c\u200d]")
norm = lambda t: unicodedata.normalize("NFC", CTRL.sub("", t))     # noqa: E731


def score(got_text: str, want: list[str]) -> float:
    got = norm(got_text).split()
    return sum(b.size for b in difflib.SequenceMatcher(None, want, got, autojunk=False).get_matching_blocks()) / len(want)


def main() -> int:
    want = []
    for s in json.load(open(os.path.join(HERE, "ayat.json"), encoding="utf-8"))["surahs"]:
        want += [w for a in s["ayahs"] for w in a["text"].split()]
    for path in sys.argv[1:]:
        doc = pypdfium2.PdfDocument(path)
        pdfium = "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
        mu = "\n".join(pg.get_text() for pg in pymupdf.open(path))
        print(f"{os.path.basename(path):16s} PDFium={score(pdfium, want):.3f} MuPDF={score(mu, want):.3f} "
              f"words={len(norm(pdfium).split())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
