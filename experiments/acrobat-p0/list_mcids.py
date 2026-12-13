"""List the text-bearing MCIDs of selected pages, with their first words."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text

path = sys.argv[1]
pages = [int(x) for x in sys.argv[2].split(",")]
pdf = pikepdf.open(path)
texts = page_text.read_pages(pdf)[2]
for p in pages:
    print(f"page {p}:")
    for mcid, text in sorted(texts[p - 1].items()):
        print(f"   mc{mcid}: {len(text)} chars: {text[:50]!r}")
