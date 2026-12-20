#!/usr/bin/env python3
"""Guard: Preview (PDFKit) must not read a space before punctuation attached to a word.

PDFKit's `selection` inserts a space before a punctuation mark when any text show sits between the
punctuation glyph and the word it follows in the content stream. Chrome paints a punctuation mark in a
text object of its own, right before the word; a hoisted-marks object left before that word lands exactly
in that gap — the bug this guard exists for (`ليُنسخ:` read `ليُنسخ :`, `أصلًا.` read `أصلًا .` on report p6).

Measured with the project's own Preview reader (scripts/preview_selection.py, CHK-7) and the gate's
normalization N: every page, every occurrence of whitespace directly before [.:،؛؟!…].

    python3 scripts/check_preview_punctuation.py PDF [PDF ...]

Exit 0 only when every page is clean. The recorded mutation is the build before the writer fix
(round-2026-12-21/punct-space/before/report.pdf): the same guard fails there with 13 hits and passes on
the fixed build.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

import preview_selection  # noqa: E402
from conformance.checks.metrics import N  # noqa: E402

SEP = re.compile(r"\s([.:،؛؟!…])")


def scan(pages):
    hits = []
    for i, page in enumerate(pages):
        text = N(page)
        for m in SEP.finditer(text):
            hits.append((i + 1, text[max(0, m.start() - 25): m.end() + 15]))
    return hits


def check(path):
    pages = preview_selection.pages_many([path])[0]
    hits = scan(pages)
    if hits:
        for page, ctx in hits[:8]:
            print(f"FAIL {os.path.basename(path)} p{page}: {ctx!r}")
        if len(hits) > 8:
            print(f"  ... {len(hits) - 8} more")
        return len(hits), len(pages)
    return 0, len(pages)


def main(argv):
    pdfs = [a for a in argv[1:] if not a.startswith("--")]
    if not pdfs:
        pdfs = [os.path.join(REPO, "report.pdf")]
    total, pages = 0, 0
    for p in pdfs:
        if not os.path.exists(p):
            print("SKIP: no built PDF at", p)
            continue
        n, np_ = check(p)
        total += n
        pages += np_
        if n == 0:
            print(f"PASS preview-punctuation {os.path.basename(p)} — {np_} pages, no space before punctuation")
    if total:
        print(f"PREVIEW PUNCTUATION GUARD FAILED — {total} separated punctuation mark(s) across {pages} pages")
        return 1
    print(f"PREVIEW PUNCTUATION GUARD PASSED — {pages} page(s) across {len(pdfs)} document(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
