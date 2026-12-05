#!/usr/bin/env python3
"""Does planting two RLMs change PDFium's LINE decision? Replicate `CFX_BidiChar` and count segments.

Qwen3.8-max's first objection was mechanical: PDFium decides a line's direction by `nR2L > nL2R`
(`core/fxcrt/fx_bidi.cpp:79-91`, verified in the local checkout at `chromium/8149`), so two planted RLM
segments raise `nR2L` by two and can FLIP a line that used to stay left-to-right. This counts the segments
of each real tail line, exactly as `CFX_BidiChar::AppendChar` classifies them, on the text both readers
actually hand back — the string PDFium builds is its char list, and the string PDFKit builds carries the
marks.

Run:  .venv/bin/python experiments/f2d/f2d_bidi_count.py [--json]
"""
from __future__ import annotations

import collections
import json
import os
import sys
import unicodedata

PROJ = "/Users/abdurrahmanjahfali/Projects/pdf-gold-standard"
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

from invoice_text_measure import pdfium_lines, pdfkit_lines  # noqa: E402

PDFS = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdfs")
DOCS = ("standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
        "standard-latin-id", "standard-no-crn", "Standard_Invoice", "Simplified_Invoice")

#: `FX_BidiChar::AppendChar` (core/fxcrt/fx_bidi.cpp:18-49), transcribed: a segment boundary is a change
#: of this class, and only kRight / kLeft are counted (`kLeftWeak` and `kNeutral` are counted by neither).
RIGHT = {"R", "AL"}
LEFT = {"L"}
WEAK = {"AN", "EN", "NSM", "CS", "ES", "ET", "BN"}


def direction(ch: str) -> str:
    cls = unicodedata.bidirectional(ch)
    if cls in RIGHT:
        return "R"
    if cls in LEFT:
        return "L"
    if cls in WEAK:
        return "LW"
    return "N"


def segments(text: str) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for ch in text:
        d = direction(ch)
        if out and out[-1][0] == d:
            out[-1] = (d, out[-1][1] + 1)
        else:
            out.append((d, 1))
    return out


def verdict(text: str) -> dict:
    segs = segments(text)
    r2l = sum(1 for d, _n in segs if d == "R")
    l2r = sum(1 for d, _n in segs if d == "L")
    return {"r_segments": r2l, "l_segments": l2r, "flips": r2l > l2r,
            "shape": "".join(d[0] for d, _n in segs), "rlms": text.count("\u200f")}


def totals(pair: list[str]) -> int:
    """How many U+200F each reader's text layer carries, per document, before and after — one command.

    The table in `docs/invoice/f2d/review.html` §٥ (2 -> 6, 3 -> 7, 0 -> 2 in PDFKit and unchanged in
    PDFium) had no producer: this script read one directory and counted one shape. Passing the two build
    directories measures the writer's effect directly, which is the claim that matters.
    """
    before, after = pair
    missing = 0
    print(f"{'document':23}{'reader':8}{'before':>7}{'after':>7}")
    for name in DOCS:
        for reader, lines_of in (("pdfium", pdfium_lines), ("pdfkit", pdfkit_lines)):
            old = os.path.join(before, name + ".pdf")
            new = os.path.join(after, name + ".pdf")
            if not (os.path.exists(old) and os.path.exists(new)):
                # a wrong directory must not pass as an empty table: this script's whole job is the count
                print(f"MISSING {name}.pdf in {'before' if not os.path.exists(old) else 'after'}", file=sys.stderr)
                missing += 1
                continue
            first = sum(line.count("\u200f") for line in lines_of(old))
            second = sum(line.count("\u200f") for line in lines_of(new))
            print(f"{name:23}{reader:8}{first:7}{second:7}")
    if missing:
        print(f"{missing} file(s) missing — nothing was compared for them", file=sys.stderr)
        return 1
    return 0


def main(as_json: bool, pair: list[str] | None = None) -> int:
    if pair:
        return totals(pair)
    rows = []
    for name in DOCS:
        path = os.path.join(PDFS, name + ".pdf")
        for reader, lines in (("pdfium", pdfium_lines(path)), ("pdfkit", pdfkit_lines(path))):
            for line in lines:
                if line.count("\u060c") < 2 or not any(ch.isdigit() for ch in line):
                    continue
                if any("\u0620" <= ch <= "\u065f" and ch.isalpha() for ch in line):
                    continue
                rows.append({"document": name, "reader": reader,
                             "text": line.replace("\u200f", "<RLM>"), **verdict(line)})
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    print(f"{'document':22}{'reader':8}{'R':>3}{'L':>3}  flips  RLM  shape")
    counts = collections.Counter()
    for row in rows:
        counts[(row["reader"], row["flips"])] += 1
        print(f"{row['document']:22}{row['reader']:8}{row['r_segments']:3}{row['l_segments']:3}  "
              f"{str(row['flips']):5}  {row['rlms']:3}  {row['shape']}   {row['text'][:40]}")
    print()
    for key, value in sorted(counts.items()):
        print(f"  {key[0]:8} flips={key[1]!s:5} {value} line(s)")
    return 0


if __name__ == "__main__":
    arguments = sys.argv[1:]
    pair = None
    if "--totals" in arguments:
        at = arguments.index("--totals")
        pair = arguments[at + 1:at + 3]
    raise SystemExit(main("--json" in arguments, pair))
