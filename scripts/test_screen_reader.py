#!/usr/bin/env python3
"""Planted defects for the screen-reader gate — a check never seen failing is unverified.

Usage: python3 scripts/test_screen_reader.py

Each case below is a defect the corresponding check must reject, plus the matching clean case that must
pass. This is the stage-1 counterpart of `gate_selftest.py` for the four new checks: it needs no built
document, so it can run while the base is red by design.
"""
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))

import ctrl_chars  # noqa: E402
import screen_reader as sr  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        FAILED.append(name)


# ---- no-ctrl-in-word: the detector, on planted strings
check("ctrl: clean Arabic word has no violation", not ctrl_chars.violations("بم", arabic_only=True))
check("ctrl: one WJ between Arabic letters is a violation",
      len(ctrl_chars.violations("ب\u2060م", arabic_only=True)) == 1)
check("ctrl: a run of two controls counts both",
      len(ctrl_chars.violations("ب\u2060\u2060م", arabic_only=True)) == 2)
check("ctrl: overlapping pairs count both",
      len(ctrl_chars.violations("ب\u2060م\u2060س", arabic_only=True)) == 2)
check("ctrl: Latin pair is general but not Arabic",
      ctrl_chars.violations("A\u2060B") and not ctrl_chars.violations("A\u2060B", arabic_only=True))
check("ctrl: between a space and a letter is not inside a word",
      not ctrl_chars.violations("ب \u2060م", arabic_only=True))

# ---- draw-order: a planted swap is an inversion; an unpositioned side is not
by_page = {0: [(1, "/P"), (2, "/P"), (3, "/P")]}
position = {0: {1: 0, 2: 1, 3: 2}}
spoken = {0: {1, 2, 3}}
text_inv, all_inv = sr.inversions(by_page, position, spoken)
check("draw-order: ordered tags have no inversion", not text_inv and not all_inv)

swapped = {0: [(2, "/P"), (1, "/P"), (3, "/P")]}
text_inv, _ = sr.inversions(swapped, position, spoken)
check("draw-order: planted swap is one text-bearing inversion", len(text_inv) == 1,
      "found %d" % len(text_inv))

missing = {0: [(1, "/P"), (9, "/P")]}
text_inv, _ = sr.inversions(missing, {0: {1: 0}}, spoken)
check("draw-order: an unpositioned pair is missing, not an inversion", not text_inv)

background = {0: [(1, "/P"), (2, "/Background"), (3, "/P")]}
spoken_text = {0: {1, 3}}
text_inv, all_inv = sr.inversions(background, {0: {1: 0, 2: 1, 3: 2}}, spoken_text)
check("draw-order: a background is excluded from the text-bearing count", not text_inv and len(all_inv) == 0)

# ---- at-read: contiguity and the first-difference report
dom = ["a", "b", "c", "d"]
check("at-read: a contiguous block is accepted", sr._contiguous(["b", "c"], dom))
check("at-read: a swapped block is rejected", not sr._contiguous(["d", "a"], dom))
check("at-read: an identical sequence has no diff", not sr._first_diffs(dom, dom, [(0, 0)] * 4))
check("at-read: a swapped sequence produces a diff",
      bool(sr._first_diffs(dom, ["a", "c", "b", "d"], [(0, 0)] * 4)))

# ---- roles: planted missing role, table without rows, furniture leak
semantic = {"p": 18, "h1": 12, "h2": 5, "h3": 0, "h4": 0, "h5": 0, "h6": 0, "table": 0, "ul": 0, "ol": 0}
roles_ok = Counter({"/P": 18, "/H1": 12, "/H2": 5})
check("roles: matching roles pass", not sr.role_problems(semantic, roles_ok, Counter(), Counter(), 0))

roles_missing_p = Counter({"/P": 17, "/H1": 12, "/H2": 5})
check("roles: a missing /P is rejected",
      any("p 18" in problem for problem in sr.role_problems(semantic, roles_missing_p, Counter(), Counter(), 0)))

semantic_table = dict(semantic, table=1)
roles_table = Counter({"/P": 18, "/H1": 12, "/H2": 5, "/Table": 1})
check("roles: a table without TR is rejected",
      any("without TR" in problem for problem in sr.role_problems(semantic_table, roles_table, Counter(), Counter(), 0)))

check("roles: a running header inside the tree is rejected",
      any("running-header" in problem for problem in sr.role_problems(semantic, roles_ok, Counter(), Counter(), 1)))

if FAILED:
    print("\n%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    raise SystemExit(1)
print("\nall screen-reader check defects were caught")
