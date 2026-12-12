#!/usr/bin/env python3
"""Synthetic guard for scripts/reversed_merge.py (the P-1 writer rule).

Run: .venv/bin/python scripts/test_reversed_merge.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reversed_merge as r  # noqa: E402


def doc(body: bytes, mcid: int = 1) -> bytes:
    return b"/NonStruct << /MCID %d >> BDC\nBT\n" % mcid + body + b"ET\nEMC\n"


REV = (b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\nEMC\n")
REV2 = (b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 120 200 Tm\n<0042> Tj\nEMC\n")

CASES = [
    ("mergeable same MCID/y", doc(REV + REV2), 1),
    ("blocked other MCID", doc(REV, 1) + doc(REV2, 2), 0),
    ("blocked Tj between", doc(REV + b"<0043> Tj\n" + REV2), 0),
    ("blocked q/Q between", doc(REV + b"q\nQ\n" + REV2), 0),
    ("blocked Td second baseline", doc(
        b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\n0 -12 Td\n<0042> Tj\nEMC\n"
        + REV2), 0),
    ("blocked T* second line", doc(
        b"/ReversedChars BMC\n/F1 12 Tf\n12 TL\n1 0 0 -1 100 200 Tm\n<0041> Tj\nT*\n<0042> Tj\nEMC\n"
        + REV2), 0),
    ("mergeable Td x-only", doc(
        b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\n5 0 Td\n<0042> Tj\nEMC\n"
        + REV2), 1),
]


def main() -> int:
    bad = 0
    for name, data, want in CASES:
        _regions, groups = r.analyse(data)
        got = sum(len(g) - 1 for g in groups)
        ok = got == want
        print(f"{'PASS' if ok else 'FAIL'} {name}: boundaries={got} expected={want}")
        bad += not ok

    def region(mcid=1, y=200.0):
        reg = r.Region()
        reg.mcid, reg.y, reg.ys = mcid, y, {y}
        return reg

    RULE_CASES = [
        ("can_merge same MCID/y", region(), region(), [], True),
        ("can_merge different MCID", region(1), region(2), [], False),
        ("can_merge different baseline", region(y=200.0), region(y=212.0), [b"Td"], False),
        ("can_merge Tj between", region(), region(), [b"Tj"], False),
        ("can_merge safe operator", region(), region(), [b"Tf", b"Tm"], True),
    ]
    for name, prev, nxt, ops, want in RULE_CASES:
        got = r.can_merge(prev, nxt, ops)
        ok = got is want
        print(f"{'PASS' if ok else 'FAIL'} {name}: {got} expected {want}")
        bad += not ok

    try:
        r.analyse(doc(b"/ReversedChars BMC\n1 0 0 1 100 Tm\n<0041> Tj\nEMC\n"))
        ok = False
    except ValueError:
        ok = True
    print(f"{'PASS' if ok else 'FAIL'} malformed Tm rejected")
    bad += not ok

    merged, n = r.merge_page(doc(REV + REV2))
    ok = n == 1 and merged.count(b"/ReversedChars") == 1
    print(f"{'PASS' if ok else 'FAIL'} merge_page removes one boundary")
    bad += not ok

    toks = list(r.tokenize(b"/A#20"))
    ok = len(toks) == 1 and toks[0].value == b"A "
    print(f"{'PASS' if ok else 'FAIL'} tokenizer decodes #XX at the end of a name")
    bad += not ok

    toks = list(r.tokenize(b"/A#2"))
    ok = len(toks) == 1 and toks[0].value == b"A#2"
    print(f"{'PASS' if ok else 'FAIL'} tokenizer keeps a half #XX literal")
    bad += not ok

    print("REVERSED-MERGE TESTS PASSED" if not bad else f"REVERSED-MERGE TESTS FAILED — {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
