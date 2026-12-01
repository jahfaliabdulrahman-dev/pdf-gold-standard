#!/usr/bin/env python3
"""How many `segment-order` positions sit on a reader line that carries a hidden bidi control?

A control (LRM, RLM, LRI/RLI/FSI/PDI) leaves no glyph, so the page shows an order the geometry can read but
whose cause it cannot see: `w1 LRM w2` in an LTR paragraph displays w1 on the LEFT. If such lines carry
accusations, they are the class where a correct reader could be wrongly accused. Measured here, not assumed.
"""
import glob
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))
from conformance.readers import pages_many, text_many, available                     # noqa: E402
from conformance.checks import lexical, segment_order                                # noqa: E402

CONTROLS = set("\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c")
ok, _ = available()
vocab = lexical.lexicon()
targets = (sorted(glob.glob(os.path.expanduser("~/.cache/zatca-sdk/**/Data/Samples/PDF-A3/*.pdf"),
                           recursive=True))[:3]
           + [os.path.join(REPO, "report.pdf"), os.path.join(REPO, "guide-v2-ar.pdf")]
           + [p for p in glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")) if "qoyod" in os.path.basename(p)]
           + [os.path.join(REPO, "case-corpus", "mix-numbers-ltr.pdf")])
total = with_control = 0
for path in targets:
    if not os.path.exists(path):
        continue
    try:
        from conformance.checks.segment_order import reference_pages
        from conformance.readers import GEOMETRY_READER, isolate
        ref = reference_pages(isolate.boxes(GEOMETRY_READER, path))
        texts = {n: text_many(n, [path])[0] for n in ok}
        pages = {n: pages_many(n, [path])[0] for n in ok}
        found, _stats = segment_order.evaluate(texts, vocab, ref, pages)
    except Exception as exc:                                   # noqa: BLE001 — a probe, not a gate
        print(f"skip {os.path.basename(path)}: {exc}")
        continue
    lines = {n: (texts[n] or "").splitlines() for n in texts}
    for reader, rows in found.items():
        for row in rows:
            total += 1
            # `reader_line`, not `line`: `line` is the reference segment's encoded band*1000+run and is not a
            # text line. Indexing the reader's text with it read an arbitrary line (or nothing) and answered
            # "no" by construction — the first version of this probe did exactly that.
            index = (row.get("reader_line") or 0) - 1
            line = lines[reader][index] if 0 <= index < len(lines[reader]) else ""
            if any(ch in CONTROLS for ch in line):
                with_control += 1
                print(f"  control on {os.path.basename(path)} {reader} line {row['reader_line']}")
print(f"positions {total}; on a line with a hidden bidi control {with_control}")
