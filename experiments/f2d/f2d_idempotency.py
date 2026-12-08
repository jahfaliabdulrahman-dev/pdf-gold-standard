#!/usr/bin/env python3
"""Run the writer over a document it already wrote, and prove the text layer does not move.

The rule that plants the address marks must be IDEMPOTENT: the project runs the writer twice in
`scripts/test_fix_text_layer_parity.py`, and a rule that fired on its own output would add a pair of marks
per pass. The property is not obvious — `RLM` is bidi class R, so a rule that tests "does this run carry a
strong RTL letter" cuts at its own mark and never sees it. This script measures the whole consequence:
the content stream and every `/ToUnicode` of a second pass, byte for byte.

It runs on the PRE-CHANGE build's output? No — it needs an ALREADY-MARKED document, i.e. this writer's own
output, which is exactly the input the bug would have shown on. Point it at a built invoice:

    .venv/bin/python experiments/f2d/f2d_idempotency.py <built.pdf> [more.pdf …]

The layer hash is `scripts/layer_sha.py` — the framed one the parity test and the P-1 seal use (page count,
per-page content digest, per-font `/ToUnicode` digest). It is NOT the unframed hash this experiment used
to carry: a digest printed by an older run of this script is not comparable to the digests below, and a
comparison across the two implementations proves nothing.

Default: the eight documents in `~/.hermes/cache/scratch/f2d/pdft-new` when present.
"""
from __future__ import annotations

import contextlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "scripts"))

from layer_sha import layer_hash  # noqa: E402  — the ONE hash: the parity test and the P-1 seal use it

import fix_text_layer  # noqa: E402

DEFAULT = os.path.expanduser("~/.hermes/cache/scratch/f2d/pdft-new")
NAMES = ("standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
         "standard-latin-id", "standard-no-crn", "Standard_Invoice", "Simplified_Invoice")


def main(paths: list[str]) -> int:
    if not paths:
        paths = [os.path.join(DEFAULT, name + ".pdf") for name in NAMES
                 if os.path.exists(os.path.join(DEFAULT, name + ".pdf"))]
    if not paths:
        print("no input: build the invoices first, or pass a path")
        return 2
    failed = []
    for path in paths:
        twice = path[: -len(".pdf")] + "-twice.pdf"
        with contextlib.redirect_stdout(open(os.devnull, "w")):     # the writer narrates every page
            fix_text_layer.process(path, twice)
        before, after = layer_hash(path), layer_hash(twice)
        status = "SAME" if before == after else "MOVED"
        print(f"{os.path.basename(path):24} {status}  {before[:12]} / {after[:12]}")
        if before != after:
            failed.append(path)
    print()
    if failed:
        print(f"FAIL — a second pass moved the layer on {failed}: the tail rule is not idempotent")
        return 1
    print("IDEMPOTENT — a second pass leaves the text layer byte for byte as it was")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
