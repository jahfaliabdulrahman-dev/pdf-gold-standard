#!/usr/bin/env python3
"""Count ActualText punctuation mismatches on a built PDF (the 2f baseline / after-fix witness).

Usage: PDF_PATH=... PDF_SPEC=... python experiments/screen-reader-2e/actualtext_punct_probe.py
"""
import collections
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import pikepdf  # noqa: E402
import screen_reader  # noqa: E402


def main():
    pdf = pikepdf.open(os.environ["PDF_PATH"])
    units = screen_reader.actualtext_units(pdf)
    problems = screen_reader.actualtext_exact_findings(units, screen_reader.dom_text(screen_reader.rendered_markup()))
    print("%d ActualText problem(s) over %d unit(s)" % (len(problems), len(units)))
    print(json.dumps(collections.Counter(p["why"] for p in problems), ensure_ascii=False))
    for problem in problems[:5]:
        print(json.dumps(problem, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
