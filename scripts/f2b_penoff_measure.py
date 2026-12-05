#!/usr/bin/env python3
"""The B4-ب baseline: the copy table with the pen map answered by «the line origin», everything else the same.

    python3 scripts/f2b_penoff_measure.py --samples <sdk>/Data/Samples --json > docs/invoice/f2b/before.json

`pen_offsets` is replaced by a mapping that returns 0 for every show — byte for byte the geometry 0041e93
computed — so the difference between this run and a normal one is the pen and nothing else. (An EMPTY dict is not
the same mutation: the writer now refuses a show it has no pen for instead of guessing the line origin, and that
refusal is the point of the change. A mapping that answers 0 is the honest way to say «pretend the pen never
moved».)

The other half of the pair is the published run:

    python3 scripts/invoice_text_measure.py --samples <sdk>/Data/Samples --json > docs/invoice/f2b/after.json

and `scripts/f2b_fix_review.py` renders both tables.
"""
import os
import sys


class _LineOrigin(dict):
    """Every show answers 0 — the pen never moved from the line origin."""

    def __contains__(self, _key) -> bool:
        return True

    def __getitem__(self, _key) -> float:
        return 0.0

    def get(self, _key, _default=None) -> float:
        return 0.0


def main() -> int:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import fix_text_layer
    import invoice_text_measure

    fix_text_layer.pen_offsets = lambda *_a, **_k: _LineOrigin()
    return invoice_text_measure.main()


if __name__ == "__main__":
    raise SystemExit(main())
