#!/usr/bin/env python3
"""Two cheap answers to the review: how long are the segments we accuse on, and does the corpus SOURCE agree
with the reference on the two mupdf gains?

The eye confirms the display order — the same information the reference reads. The independent witness is the
string the corpus generator was told to render: if the source says [المبلغ, ريال] and the page renders in that
order, the reference is right about the logical order, not merely about the pixels.
"""
import glob
import json
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
from conformance.readers import GEOMETRY_READER, available, isolate, pages_many, text_many   # noqa: E402
from conformance.checks import lexical, segment_order                            # noqa: E402

ok, _ = available()
vocab = lexical.lexicon()
lengths = {}
for path in (sorted(glob.glob(os.path.expanduser("~/.cache/zatca-sdk/**/Data/Samples/PDF-A3/*.pdf"),
                             recursive=True))
             + [p for p in glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")) if "qoyod" in os.path.basename(p)]
             + [os.path.join(REPO, "report.pdf"), os.path.join(REPO, "guide-v2-ar.pdf")]):
    try:
        ref = segment_order.reference_pages(isolate.boxes(GEOMETRY_READER, path))
        texts = {n: text_many(n, [path])[0] for n in ok}
        pages = {n: pages_many(n, [path])[0] for n in ok}
        found, _ = segment_order.evaluate(texts, vocab, ref, pages)
    except Exception:                                                          # noqa: BLE001
        continue
    for rows in found.values():
        for row in rows:
            seg = next((s for s in ref[row["page"] - 1]["segments"] if s["line"] == row["line"]), None)
            n = len(seg["words"]) if seg else 0
            lengths[n] = lengths.get(n, 0) + 1
print("segment length -> positions:", dict(sorted(lengths.items())))
print("two-word share:", f"{lengths.get(2, 0)}/{sum(lengths.values())}")

for name in ("mon-negative-hindi", "num-negative-arab"):
    src = None
    for path in glob.glob(os.path.join(REPO, "case-corpus", "**", f"*{name}*"), recursive=True):
        if path.endswith((".json", ".html", ".md", ".txt")):
            src = path
            break
    if not src:
        print(f"{name}: no source file found")
        continue
    body = open(src, encoding="utf-8", errors="replace").read()
    hits = [m for m in re.findall(r"[^<>\"\n]{0,40}المبلغ[^<>\"\n]{0,40}", body)][:3]
    print(f"{name} source {os.path.basename(src)}: {hits}")
