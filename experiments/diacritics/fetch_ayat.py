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
            "ayahs": [{"numberInSurah": a["numberInSurah"], "text": a["text"]} for a in d["ayahs"]],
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
