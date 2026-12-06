#!/usr/bin/env python3
"""F2D · item 3 stream read — what the FILE stores for the `(700)` line, before and after the writer.

Prints, per show operator, the decoded text and the text matrix — enough to tell a bracket the file
stores from a bracket a reader invents, without opening the pixels.

The needles are `7001234567` and `(`: the Arabic label is stored in PRESENTATION FORMS (`ﺪﺣﻮﻤﻟا`),
so searching for `الموحد` in a raw Chrome stream is a guaranteed zero — the earlier version did
exactly that and printed `blocks: 0` with no explanation.

Run after `f2d_phasea.py` (it reuses the files that run produced):
    .venv/bin/python experiments/f2d/f2d_stream.py
In:   experiments/f2d/phaseA-items.json   (for the raw file's directory name)
      ~/.hermes/cache/scratch/f2d-work/   (both PDFs)
"""
from __future__ import annotations

import glob
import json
import os
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "experiments", "f2d"), os.path.join(PROJ, "scripts")]

from f2d_phasea import stream_blocks  # noqa: E402

WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")


def show(label: str, pdf: str, needle: str) -> None:
    print(f"\n===== {label}: {os.path.basename(pdf)} — needle {needle!r}")
    blocks = stream_blocks(pdf, needle)
    if not blocks:
        print("  NO BLOCK CARRIES THIS NEEDLE — the file does not store it as one string")
        return
    for index, block in enumerate(blocks):
        print(f"--- block {index}: {block['text']!r}")
        for entry in block["ops"]:
            if entry["op"] in ("Tj", "TJ"):
                print(f"    {entry['op']:2} {entry.get('text', '')!r}")
            elif entry["op"] in ("Tm", "Td", "TD", "Tr"):
                print(f"    {entry['op']:2} {' '.join(entry.get('operands', []))}")
            elif entry["op"] in ("BDC", "BMC"):
                print(f"    {entry['op']:3} {entry.get('tag', '')}")


def main() -> int:
    candidates = sorted(glob.glob(os.path.join(WORK, "f2d-raw-*", "standard-no-crn.raw.pdf")))
    if not candidates:
        print(f"NO RAW FILE under {WORK}/f2d-raw-*/ — run f2d_phasea.py first "
              f"(and note: the scratch cache is pruned after 24h idle)", file=sys.stderr)
        return 1
    raw = candidates[-1]
    built = os.path.join(WORK, "standard-no-crn.pdf")
    if not os.path.exists(built):
        print(f"NO BUILT FILE at {built} — run f2d_phasea.py first", file=sys.stderr)
        return 1

    for needle in ("7001234567", "("):
        show("RAW Chrome (before fix_text_layer)", raw, needle)
        show("BUILT (after fix_text_layer)", built, needle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
