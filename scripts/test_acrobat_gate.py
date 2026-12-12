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

# P2-9: the diacritised counter pins what a positional reader loses, and must move only by decision.
SOURCE = ["قَلَم", "سليمة", "قَلَم"]
check("a vocalised word read whole is counted per occurrence",
      gate.count_diacritised([["قَلَم", "سليمة", "قَلَم"]], SOURCE)
      == {"words": 2, "distinct": 1, "read_whole": 2})
check("a mark attached to the neighbour is not the word",
      gate.count_diacritised([["قلَم", "سليمة"]], SOURCE)["read_whole"] == 0)
check("one right occurrence of a repeated word is one",
      gate.count_diacritised([["قَلَم"]], SOURCE)["read_whole"] == 1)
check("the baseline triple equal to the measurement passes",
      not gate.diacritised_problems({"words": 1, "distinct": 1, "read_whole": 0},
                                    {"words": 1, "distinct": 1, "read_whole": 0}))
check("an improvement stops the gate for a deliberate re-measure",
      len(gate.diacritised_problems({"words": 1, "distinct": 1, "read_whole": 1},
                                    {"words": 1, "distinct": 1, "read_whole": 0})) == 1)
check("a baseline without the counter is refused",
      len(gate.diacritised_problems({"words": 1, "distinct": 1, "read_whole": 0}, None)) == 1)
check("a baseline entry missing a key is refused",
      len(gate.diacritised_problems({"words": 1, "distinct": 1, "read_whole": 0},
                                    {"words": 1, "read_whole": 0})) == 1)


# L-2: the order_moved counter pins the known moved blocks; either direction is a decision.
BASE_ORDER = [0, 1, 0, 0, 0, 0, 0, 0, 0, 15, 0, 1, 1, 0, 0, 0, 1]
check("order: the accepted counts are accepted", not gate.order_problems(BASE_ORDER, BASE_ORDER))
check("order: a vanished block is an improvement and is rejected",
      any("improved" in problem for problem in gate.order_problems(BASE_ORDER[:1] + [0] + BASE_ORDER[2:],
                                                                  BASE_ORDER)))
check("order: an extra moved block is a regression and is rejected",
      any("regressed" in problem for problem in gate.order_problems(
          BASE_ORDER[:9] + [BASE_ORDER[9] + 1] + BASE_ORDER[10:], BASE_ORDER)))
check("order: a changed page count is rejected",
      any("page count changed" in problem for problem in gate.order_problems(BASE_ORDER[:-1], BASE_ORDER)))
check("order: a missing baseline is rejected by name",
      any("no order_moved counts" in problem for problem in gate.order_problems(BASE_ORDER, None)))

print(f"\n{'all acrobat-gate defects were caught' if not FAILS else str(len(FAILS)) + ' failure(s)'}")
sys.exit(1 if FAILS else 0)
