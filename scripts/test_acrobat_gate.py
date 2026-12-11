#!/usr/bin/env python3
"""Defects the Acrobat gate must catch, without Acrobat (pure functions only).

The full gate needs macOS + Acrobat; these four checks are the logic that decides PASS/FAIL from words that
the AppleScript layer already decoded, so they can be attacked in CI on any platform.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import acrobat_gate as gate  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" — " + detail) if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


DOM = "الوثيقة العربية سليمة. لا نصلح قارئا على حساب قارئ آخر: كل بناء يمر على مصفوفة."
DOM_WORDS = DOM.split()

check("word_only strips diacritics and punctuation",
      gate.word_only("خَريطَة،") == "خريطة")

check("a word read backwards is caught",
      len(gate.find_reversals([["ةيبرعلا", "سليمة"]], DOM_WORDS)) == 1)

check("a split 3-letter fragment is not called reversed",
      not gate.find_reversals([["ال"]], DOM_WORDS))

check("a duplicated source sentence is caught",
      len(gate.find_repetitions([["لا نصلح قارئا على حساب قارئ آخر."],
                                 ["لا نصلح قارئا على حساب قارئ آخر."]], DOM)) == 1)

check("one occurrence of the sentence is not flagged",
      not gate.find_repetitions([["لا نصلح قارئا على حساب قارئ آخر."]], DOM))

check("a split join word is caught",
      len(gate.find_split_joins([["خمس", "ين"]], ["خمسين", "ألف"])) == 1)

check("a merged join word is caught",
      len(gate.find_split_joins([["منخمسين", "ألف"]], ["خمسين", "ألف"])) == 1)
check("a whole join word is accepted",
      not gate.find_split_joins([["خمسين", "ألف"]], ["خمسين", "ألف"]))

check("a word above baseline is caught",
      len(gate.count_problems([3], [2])) == 1)
check("a vanished word is caught",
      len(gate.count_problems([1], [2])) == 1)
check("equal page counts pass",
      not gate.count_problems([2, 3], [2, 3]))

check("a missing join word is caught",
      len(gate.find_split_joins([["ألف"]], ["خمسين", "ألف"])) == 1)

print(f"\n{'all acrobat-gate defects were caught' if not FAILS else str(len(FAILS)) + ' failure(s)'}")
sys.exit(1 if FAILS else 0)
