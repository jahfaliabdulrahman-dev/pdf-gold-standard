#!/usr/bin/env python3
"""Which MCIDs carry U+200F/U+200E on page 2 (and all pages) of the C1 build."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import page_text  # noqa: E402
import pikepdf  # noqa: E402


def main():
    pdf = pikepdf.open(os.environ["PDF_PATH"])
    _draw, _spoken, texts, _arts = page_text.read_pages(pdf)
    for page, per in texts.items():
        hits = [(mcid, text) for mcid, text in per.items() if "\u200f" in text or "\u200e" in text]
        if hits:
            print("page", page + 1, "hits", len(hits))
            for mcid, text in hits[:5]:
                i = min([text.find(c) for c in ("\u200f", "\u200e") if c in text])
                print("  mc%d %r" % (mcid, text[max(0, i - 18):i + 18]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
