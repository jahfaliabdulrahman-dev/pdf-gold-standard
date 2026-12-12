#!/usr/bin/env python3
"""Fetch the vocalised source of the diacritics fixture from api.alquran.cloud.

Why not hand-type: mark ORDER inside a cluster is canonical in the Uthmani edition and a hand-typed
string can look right while shaping wrong (the project's own rule, `arabic-rtl-pdf`). This script writes
`ayat.json`; `make_source.py` reads it and writes `source.html`.

Usage: python3 experiments/diacritics/fetch_ayat.py
Exit 0 and a fresh ayat.json; non-zero if any surah could not be read.
"""
import json
import os
import sys
import urllib.request

SURAHS = (93, 94, 95)
URL = "https://api.alquran.cloud/v1/surah/{n}/quran-uthmani"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ayat.json")

# Tanzil's Uthmani text encodes the following tanween with a normal tanween (the
# standard text has no codepoint for it); api.alquran.cloud's `quran-uthmani`
# additionally emits U+06ED ARABIC SMALL LOW MEEM after it.  See
# https://tanzil.net/docs/uthmani and the Unicode Arabic Extended-A block
# (U+06ED is ARABIC SMALL LOW MEEM).  The document uses Tanzil's convention:
# drop only that extra mark, never a letter or the tanween itself.
U06ED = "\u06ed"


def normalize_uthmani(text: str) -> str:
    """Return the Uthmani text in the convention the documents use.

    Kept here, at the fetch boundary, so a future fetch cannot silently put the
    mark back into the source.  It is deliberately narrow: only U+06ED.
    """
    return text.replace(U06ED, "")


def main() -> int:
    payload = {"source": URL.format(n="{n}"), "edition": "quran-uthmani", "surahs": []}
    for n in SURAHS:
        with urllib.request.urlopen(URL.format(n=n), timeout=60) as r:
            data = json.load(r)
        if data.get("code") != 200:
            print(f"surah {n}: API said {data.get('status')}", file=sys.stderr)
            return 1
        d = data["data"]
        payload["surahs"].append({
            "number": d["number"],
            "name": d["name"],
            "ayahs": [{"numberInSurah": a["numberInSurah"], "text": normalize_uthmani(a["text"])} for a in d["ayahs"]],
        })
        print(f"surah {d['number']}: {len(d['ayahs'])} ayahs")
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, OUT)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
