#!/usr/bin/env python3
"""Synthetic guard for the L-2 merge rule: three mergeable cases and six blocked cases.

Run: .venv/bin/python experiments/l2-merge/test_merge_rule.py
Exit 1 on the first failed expectation; prints PASS/FAIL per case.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import merge_reversed as m  # noqa: E402


def stream(body: bytes) -> bytes:
    return (b"/NonStruct << /MCID 1 >> BDC\n" + body + b"EMC\n")


REV = b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\nEMC\n"
REV2 = b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 120 200 Tm\n<0042> Tj\nEMC\n"


CASES = [
    ("mergeable", stream(REV + REV2), 1),
    ("blocked q/Q", stream(REV + b"q\nQ\n" + REV2), 0),
    ("blocked outside Tj", stream(REV + b"BT\n/F1 12 Tf\n1 0 0 -1 110 200 Tm\n<0043> Tj\nET\n" + REV2), 0),
    ("blocked other MCID", stream(REV) + b"/NonStruct << /MCID 2 >> BDC\n" + REV2 + b"EMC\n", 0),
    ("blocked other y", stream(REV + b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 120 201 Tm\n<0042> Tj\nEMC\n"), 0),
    ("blocked multi-line region", stream(
        b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\n2 0 0 2 100 210 Tm\n<0042> Tj\nEMC\n"
        + REV2), 0),
    ("blocked Td two baselines", stream(
        b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\n0 -12 Td\n<0042> Tj\nEMC\n"
        + REV2), 0),
    ("blocked T* second line", stream(
        b"/ReversedChars BMC\n/F1 12 Tf\n12 TL\n1 0 0 -1 100 200 Tm\n<0041> Tj\nT*\n<0042> Tj\nEMC\n"
        + REV2), 0),
    ("mergeable Td x-only", stream(
        b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\n5 0 Td\n<0042> Tj\nEMC\n"
        + REV2), 1),
]


def main():
    bad = 0
    for name, data, want in CASES:
        _regions, groups = m.analyse(data)
        got = len(groups)
        ok = got == want
        print(f"{'PASS' if ok else 'FAIL'} {name}: groups={got} expected={want}")
        bad += not ok

    # A malformed Tm must fail by name, not be ignored.
    try:
        m.analyse(stream(b"/ReversedChars BMC\n1 0 0 1 100 Tm\n<0041> Tj\nEMC\n"))
        ok = False
    except ValueError:
        ok = True
    print(f"{'PASS' if ok else 'FAIL'} malformed Tm (5 operands) rejected")
    bad += not ok

    # marker_only_spans: a marker-only deletion passes; a content deletion does not.
    base = b"BT /F1 12 Tf <0041> Tj EMC /ReversedChars BMC <0042> Tj EMC"
    cand = b"BT /F1 12 Tf <0041> Tj <0042> Tj EMC"
    spans, boundaries, why = m.marker_only_spans(list(m.tokenize(base)), list(m.tokenize(cand)))
    ok = spans is not None and boundaries == 1
    print(f"{'PASS' if ok else 'FAIL'} marker_only_spans accepts marker removal ({why})")
    bad += not ok
    cand2 = b"BT /F1 12 Tf <0042> Tj EMC"
    spans, _b, _w = m.marker_only_spans(list(m.tokenize(base)), list(m.tokenize(cand2)))
    ok = spans is None
    print(f"{'PASS' if ok else 'FAIL'} marker_only_spans rejects content removal")
    bad += not ok

    print("RULE TESTS PASSED" if not bad else f"RULE TESTS FAILED — {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
