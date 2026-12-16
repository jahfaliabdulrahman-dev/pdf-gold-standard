#!/usr/bin/env python3
"""The five readers' word-sequence ratio for one document — the numbers the text layer's header carries.

The header of `fix_text_layer.py` quotes a before/after table measured on the guide ("word sequence vs
source"): Preview, PDFium, poppler, MuPDF, pdf.js. That table had no committed producer, so it could not be
re-derived — this is that producer. It prints one line per reader, the ratio rounded to one decimal, and the
reader's version, so a number can be traced to the binary that gave it.

    PDF_SPEC default (the guide)  python3 scripts/sequence_ratios.py out.pdf

A reader that cannot run prints `n/a` with the reason, never a number.
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "scripts")]

import verify_pdf as V                     # noqa: E402  (the gate's own tokenisation, so numbers agree)
import spec_loader                         # noqa: E402
from conformance.readers import available, isolate, version_of, why_reason  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    truth = V.truth_words()
    print(f"{os.path.basename(argv[0])} · {len(truth)} source words · spec {V.NS.__name__}")
    ok, missing = available()
    for name in ok:
        try:
            lines, why = isolate.read(name, os.path.abspath(argv[0]))
            if lines is None:
                print(f"{name:10s} n/a           {why_reason(why)}")
                continue
            got = V.source_words("\n".join(lines))
            print(f"{name:10s} {V.sequence_ratio(truth, got):.4f}  {len(got):6d} tokens  {version_of(name)}")
        except Exception as exc:                       # noqa: BLE001 — a reader that cannot run says so
            print(f"{name:10s} n/a           {why_reason(exc)}")
    for name, why in missing.items():
        print(f"{name:10s} n/a           {why_reason(why)}")
    return 0


if __name__ == "__main__":
    _spec, _rest = spec_loader.for_cli()
    V.use_spec(_spec)
    raise SystemExit(main(_rest))
