#!/usr/bin/env python3
"""Prove the guide's derived printed claims can fail by name.

`gate_selftest.py` carries the 64 document mutations every CI-built document must exercise. The claim
mutations are guide-only (the report, print copy and najd have no invoice or certificate page), so they
live here instead of being declared n/a in a document CI builds — the same rule that keeps a CI document
from carrying an exemption. Each case changes the expected value the build read; `gate-claims` must be
among the failing checks.

Usage: python3 scripts/test_guide_claims.py guide-v2-ar.pdf
"""
import contextlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import spec_loader  # noqa: E402
import verify_pdf as G  # noqa: E402

NS = spec_loader.load()
if NS.__name__ != "nav_spec":
    raise SystemExit(f"this check is for the guide; PDF_SPEC selected {NS.__name__}")

CASES = []


def case(name, apply, restore):
    CASES.append((name, apply, restore))


def _set(attr, value):
    old = getattr(NS, attr)
    return lambda: setattr(NS, attr, value), lambda: setattr(NS, attr, old)


apply, restore = _set("INVOICE_GATE_CHECKS", NS.INVOICE_GATE_CHECKS + 1)
case("wrong_invoice_count", apply, restore)

apply, restore = _set("BUG_REPORTS", NS.BUG_REPORTS[:-1])
case("wrong_report_count", apply, restore)

apply, restore = _set("INVOICE_TYPE_CODES", NS.INVOICE_TYPE_CODES + ("389",))
case("wrong_invoice_types", apply, restore)

apply, restore = _set("COPY_EXACT", NS.COPY_EXACT + 1)
case("wrong_copy_claim", apply, restore)


def run(pdf: str) -> int:
    failures = []
    with contextlib.redirect_stdout(io.StringIO()):
        base = G.gate(G.open_for_gate(pdf))
    if base:
        print(f"BASELINE FAILED — {base}")
        return 1
    print("baseline: PASS")
    for name, apply, restore in CASES:
        try:
            apply()
            with contextlib.redirect_stdout(io.StringIO()):
                bad = G.gate(G.open_for_gate(pdf))
        finally:
            restore()
        caught = "gate-claims" in bad
        print(f">>> {name:24s} expect FAIL gate-claims -> "
              f"{'CAUGHT' if caught else 'MISSED'} {bad}")
        if not caught:
            failures.append(name)
    if failures:
        print(f"GUIDE CLAIM MUTATIONS FAILED — {failures}")
        return 1
    print(f"GUIDE CLAIM MUTATIONS PASSED — {len(CASES)} cases, gate-claims caught each")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 scripts/test_guide_claims.py guide-v2-ar.pdf")
    raise SystemExit(run(sys.argv[1]))
