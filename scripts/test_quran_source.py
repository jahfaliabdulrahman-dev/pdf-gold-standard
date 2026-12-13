#!/usr/bin/env python3
"""The source must not carry U+06ED after «خَيْرٌ» (P2-3).

The Quran source (api.alquran.cloud `quran-uthmani`) appends ARABIC SMALL LOW MEEM
(U+06ED) after the tanween; Tanzil's standard text does not.  The document follows
Tanzil, so the mark is removed at the fetch boundary and the source stays clean.

Run: python3 scripts/test_quran_source.py
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "experiments" / "diacritics"))

from fetch_ayat import U06ED, normalize_uthmani  # noqa: E402

SOURCE = ROOT / "report-v1.html"
AYAT = ROOT / "experiments" / "diacritics" / "ayat.json"

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


source = SOURCE.read_text(encoding="utf-8")
check("source has no U+06ED", U06ED not in source, f"{source.count(U06ED)} occurrence(s)")
check("source keeps the tanween", "خَيْرٌ" in source, "the word changed")

fixture = AYAT.read_text(encoding="utf-8")
check("fixture has no U+06ED", U06ED not in fixture, f"{fixture.count(U06ED)} occurrence(s)")

check("fetch normalization drops only U+06ED",
      normalize_uthmani("خَيْرٌ" + U06ED) == "خَيْرٌ", repr(normalize_uthmani("خَيْرٌ" + U06ED)))
check("fetch normalization leaves a normal tanween alone",
      normalize_uthmani("خَيْرٌ") == "خَيْرٌ")

if fails:
    print("QURAN SOURCE TEST FAILED — " + ", ".join(fails))
    raise SystemExit(1)
print("QURAN SOURCE TEST PASSED")
