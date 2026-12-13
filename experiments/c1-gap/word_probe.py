#!/usr/bin/env python3
"""C1 witness: how six readers see the word «خريطة» on page 3, and U+2060 counts."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from conformance.readers import available, pages_many, text_many

PDF = sys.argv[1] if len(sys.argv) > 1 else "/tmp/c1-guide.pdf"
WORD = "خريطة"
BROKEN = "خري\u2060طة"


def page_texts(name):
    pages = pages_many(name, [PDF])
    if pages is None:
        return None
    return pages[0]


def main():
    ok, missing = available()
    print("available:", ", ".join(ok), "| missing:", ", ".join(missing) or "-")
    for name in ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer", "pdfjs"):
        if name not in ok:
            print("%-8s n/a  %s" % (name, missing.get(name, "")))
            continue
        pages = page_texts(name)
        if pages is None:
            text = text_many(name, [PDF])[0]
            p3 = text
        else:
            p3 = pages[2] if len(pages) > 2 else ""
        words = p3.split()
        total_u2060 = sum(page.count("\u2060") for page in pages) if pages is not None else p3.count("\u2060")
        print("%-8s exact=%d broken=%d spaced=%d u2060=%d all_pages_u2060=%d"
              % (name, p3.count(WORD), p3.count(BROKEN),
                 sum(1 for i, w in enumerate(words) if w == "خري" and i + 1 < len(words) and words[i + 1].startswith("طة")),
                 p3.count("\u2060"), total_u2060))


if __name__ == "__main__":
    main()
