#!/usr/bin/env python3
"""F2D · item 3 stream read — what the FILE draws for the `(700)` line, before and after our writer.

Run after `f2d_phasea.py` (it reuses the two files that run produced). Prints, per show operator:
the decoded text, the text matrix, and the marked-content tag in force — enough to tell a mirrored
bracket from a moved glyph without opening the pixels.

Run:  .venv/bin/python experiments/f2d/f2d_stream.py
"""
from __future__ import annotations

import json
import os
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "experiments", "f2d"), os.path.join(PROJ, "scripts")]

from f2d_phasea import stream_blocks  # noqa: E402

WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")


def show(label: str, pdf: str, needle: str) -> list[dict]:
    print(f"\n===== {label}: {pdf}")
    blocks = stream_blocks(pdf, needle)
    print(f"blocks: {len(blocks)}")
    for index, block in enumerate(blocks):
        print(f"--- block {index}: {block['text']!r}")
        for entry in block["ops"]:
            if entry["op"] in ("Tj", "TJ"):
                print(f"    {entry['op']:2} {entry.get('text','')!r}")
            elif entry["op"] in ("Tm", "Td", "TD", "Tr"):
                print(f"    {entry['op']:2} {' '.join(entry.get('operands', []))}")
            elif entry["op"] in ("BDC", "BMC"):
                print(f"    {entry['op']:3} {entry.get('tag','')}")
    return blocks


def main() -> int:
    raw = None
    items_path = os.path.join(PROJ, "experiments", "f2d", "phaseA-items.json")
    if os.path.exists(items_path):
        with open(items_path, encoding="utf-8") as fh:
            raw = (json.load(fh)["items"]["3"].get("stream") or {}).get("raw_pdf")
    built = os.path.join(WORK, "standard-no-crn.pdf")
    if raw and os.path.exists(raw):
        show("RAW Chrome (before fix_text_layer)", raw, "7001234567")
        show("RAW Chrome — the label alone", raw, "الموحد")
    if os.path.exists(built):
        show("BUILT (after fix_text_layer)", built, "7001234567")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
