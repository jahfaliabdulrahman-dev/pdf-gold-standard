#!/usr/bin/env python3
"""Mutation test for the type-4 gate guard (scripts/raised_short.py, wired into verify_pdf's line-order).

The fixture is synthetic and geometric: a long line unit plus a short mixed-baseline unit beside it.
  · merge disabled (raw fixture)  -> raised_short_violations() MUST report the split (mutation caught);
  · merge enabled  (apply pass)  -> the same guard MUST report nothing.
No guide words, page number or class name is used. Run: python3 scripts/test_raised_short_guard.py
"""
import os
import sys
import tempfile

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from raised_short import raised_short_violations  # noqa: E402
from fix_text_layer import merge_raised_short_blocks  # noqa: E402

CONTENT = b"""
/NonStruct << /MCID 0 >> BDC
BT /F1 12 Tf 1 0 0 1 100 700 Tm (one) Tj 10 0 Td (two) Tj 10 0 Td (three) Tj 10 0 Td (four) Tj ET
EMC
/NonStruct << /MCID 1 >> BDC
BT /F1 12 Tf 1 0 0 1 150 700 Tm ( ) Tj 1 0 0 1 156 701.5 Tm (x) Tj ET
EMC
"""


def make_fixture(path):
    pdf = pikepdf.Pdf.new()
    font = pikepdf.Dictionary({"/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type1"),
                               "/BaseFont": pikepdf.Name("/Helvetica")})
    page = pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"),
        "/MediaBox": pikepdf.Array([0, 0, 600, 800]),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": pdf.make_indirect(font)})}),
    })
    pdf.pages.append(pikepdf.Page(page))
    page.Contents = pdf.make_stream(CONTENT)
    pdf.save(path)


def main():
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, "raw.pdf")
        merged = os.path.join(td, "merged.pdf")
        make_fixture(raw)
        with pikepdf.open(raw) as pdf:
            before = raised_short_violations(pdf)
        if not before:
            print("FAIL mutation: guard passed the unmerged fixture (no split detected)")
            return 1
        print("PASS mutation: merge disabled -> guard reports: " + before[0])
        stats = merge_raised_short_blocks(raw, merged)
        if stats.get("groups_merged") != 1:
            print(f"FAIL restore: expected one merged group, got {stats}")
            return 1
        with pikepdf.open(merged) as pdf:
            after = raised_short_violations(pdf)
        if after:
            print("FAIL restore: guard still reports: " + "; ".join(after[:2]))
            return 1
        print("PASS restore: merge enabled -> guard reports nothing")
    print("RAISED-SHORT GUARD MUTATION PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
