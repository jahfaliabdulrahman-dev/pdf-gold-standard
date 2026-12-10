#!/usr/bin/env python3
"""What each text consumer actually returns for a built PDF — the baseline behind docs/layers/CONTRACT.md.

Usage: python3 reports/screen-reader-2026-12-10/measure_text.py guide-v2-ar.pdf [--json out.json]

For every reader in the project's declared matrix this measures, per page:

  * the count of every formatting character (U+200B..U+200F, U+202A..U+202E, U+2060..U+2064, U+2066..U+2069),
  * every occurrence of one of those characters BETWEEN two Arabic letters — a word a reader that cuts on
    the character will say as two words,
  * the words that carry such a character (controls removed) so a report can name them.

No normalisation is applied before counting. This is deliberately the opposite of `verify_pdf.source_words`,
which strips U+2060 and the tashkeel before comparing (verify_pdf.py:37-38) — that is why the gate never saw
the 28 broken words this script reports. Measurement only: it prints, it does not judge.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, PROJ)

from conformance import readers  # noqa: E402

# ISO 32000-2 does not name these as one class; the project does: characters that format direction or joining
# and are invisible in print. U+061C (ALM) and U+0640 (tatweel) are not formatting controls but the gate's BIDI
# regex already treats them as invisible, so the inventory keeps them apart from the strict set below.
STRICT = {
    "\u200b": "ZWSP", "\u200c": "ZWNJ", "\u200d": "ZWJ", "\u200e": "LRM", "\u200f": "RLM",
    "\u202a": "LRE", "\u202b": "RLE", "\u202c": "PDF", "\u202d": "LRO", "\u202e": "RLO",
    "\u2060": "WJ", "\u2061": "FA", "\u2062": "IT", "\u2063": "IS", "\u2064": "IP",
    "\u2066": "LRI", "\u2067": "RLI", "\u2068": "FSI", "\u2069": "PDI",
}
OTHER_INVISIBLE = {"\u061c": "ALM", "\u0640": "TATWEEL", "\u200f": "RLM"}

ARABIC = "\u0621-\u064a"
BETWEEN_ARABIC = re.compile("[%s]([%s])[%s]" % (ARABIC, "".join(STRICT), ARABIC))
ANY_WORD = re.compile(r"\S*[%s]\S*" % "".join(STRICT))


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def measure_one(name: str, path: str) -> dict:
    pages = readers.pages_many(name, [path])
    if pages is None:
        text = readers.text_many(name, [path])[0]
        pages = [text]
    else:
        pages = pages[0]
    counts = Counter()
    broken = []
    words = []
    per_page = Counter()
    for page_no, text in enumerate(pages, 1):
        for char in text:
            if char in STRICT:
                counts[STRICT[char]] += 1
                per_page[page_no] += 1
        for match in re.finditer(r"\S*\u2060\S*", text):
            words.append({"page": page_no, "word": match.group(0).replace("\u2060", "")})
        for match in BETWEEN_ARABIC.finditer(text):
            code = match.group(1)
            broken.append({
                "page": page_no,
                "code": "U+%04X" % ord(code),
                "name": STRICT[code],
                "context": text[max(0, match.start() - 18):match.end() + 18].replace("\n", "\\n"),
            })
    return {
        "reader": name,
        "version": readers.version_of(name),
        "pages": len(pages),
        "characters": sum(len(t) for t in pages),
        "controls": dict(sorted(counts.items())),
        "control_total": sum(counts.values()),
        "pages_with_controls": dict(sorted(per_page.items())),
        "broken_words": broken,
        "broken_word_count": len(broken),
        "word_joiner_words": words,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--json", help="write the full measurement here (default: print to stdout)")
    args = ap.parse_args()
    ok, missing = readers.available()
    result = {
        "pdf": os.path.basename(args.pdf),
        "pdf_sha256": sha256(args.pdf),
        "readers_available": {name: readers.version_of(name) for name in ok},
        "readers_missing": missing,
        "readings": [measure_one(name, args.pdf) for name in readers.MATRIX if name in ok],
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
        for row in result["readings"]:
            print("%-9s %-28s U+2060=%d broken=%d controls=%d"
                  % (row["reader"], row["version"], row["controls"].get("WJ", 0),
                     row["broken_word_count"], row["control_total"]))
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
