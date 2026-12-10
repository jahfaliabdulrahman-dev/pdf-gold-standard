#!/usr/bin/env python3
"""What each text consumer actually returns for a built PDF — the baseline behind docs/layers/CONTRACT.md.

Usage: python3 reports/screen-reader-2026-12-10/measure_text.py guide-v2-ar.pdf [--json out.json]

For every reader in the project's declared matrix this measures, per page:

  * the count of every formatting character (U+200B..U+200F, U+202A..U+202E, U+2060..U+2064, U+2066..U+2069),
  * every occurrence of such a character INSIDE A WORD — a word character (Unicode letter or digit) on
    both sides once the other formatting characters are skipped, so `ب WJ WJ م` and `ب WJ م WJ س` are
    both counted. A reader that cuts at the character says the word as two,
  * the words that carry U+2060 (the gap joiner this pipeline writes), controls removed.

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

# The project's formatting-character set (ISO 32000-2 does not name one class; this is our declared set).
# U+061C (ALM) and U+0640 (tatweel) are invisible too but are not joiners/direction controls; they are
# counted apart so a reader can see them without mixing them into the word-break class.
STRICT = {
    "\u200b": "ZWSP", "\u200c": "ZWNJ", "\u200d": "ZWJ", "\u200e": "LRM", "\u200f": "RLM",
    "\u202a": "LRE", "\u202b": "RLE", "\u202c": "PDF", "\u202d": "LRO", "\u202e": "RLO",
    "\u2060": "WJ", "\u2061": "FA", "\u2062": "IT", "\u2063": "IS", "\u2064": "IP",
    "\u2066": "LRI", "\u2067": "RLI", "\u2068": "FSI", "\u2069": "PDI",
}
OTHER_INVISIBLE = {"\u061c": "ALM", "\u0640": "TATWEEL"}


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_state() -> dict:
    """The tool that produced the reading, by hash — a number measured by an unnamed build is not reproducible."""
    return {"tool_sha256": sha256(os.path.abspath(__file__))}


def is_word_char(char: str) -> bool:
    return char.isalpha() or char.isdigit()


def is_arabic_letter(char: str) -> bool:
    return "\u0621" <= char <= "\u064a"


def neighbours(text: str, index: int):
    """The nearest non-formatting characters on each side of the character at `index`."""
    left = index - 1
    while left >= 0 and text[left] in STRICT:
        left -= 1
    right = index + 1
    while right < len(text) and text[right] in STRICT:
        right += 1
    return (text[left] if left >= 0 else "", text[right] if right < len(text) else "")


def in_word(text: str, index: int):
    """(inside any word, between two Arabic letters) for the formatting character at `index`.

    Other formatting characters are skipped on both sides, so a run of controls inside a word counts every
    one of them, and adjacent pairs overlap correctly (`ب WJ م WJ س` has two). The Arabic pair is the rule
    the project writes down; the general pair also covers Latin identifiers, and is reported apart because
    poppler and pdfminer SYNTHESISE bidi controls of their own around runs that are not in the file.
    """
    left, right = neighbours(text, index)
    general = is_word_char(left) and is_word_char(right)
    arabic = is_arabic_letter(left) and is_arabic_letter(right)
    return general, arabic


def measure_one(name: str, path: str) -> dict:
    pages = readers.pages_many(name, [path])
    if pages is None:
        pages = [readers.text_many(name, [path])[0]]
        page_numbers = [None]
    else:
        pages = pages[0]
        page_numbers = list(range(1, len(pages) + 1))
    counts = Counter()
    counts_in_word = Counter()
    counts_between_arabic = Counter()
    others = Counter()
    broken = []
    words = []
    per_page = Counter()
    for page_no, text in zip(page_numbers, pages):
        for index, char in enumerate(text):
            if char in STRICT:
                counts[STRICT[char]] += 1
                if page_no is not None:
                    per_page[page_no] += 1
                general, arabic = in_word(text, index)
                if general:
                    counts_in_word[STRICT[char]] += 1
                if arabic:
                    counts_between_arabic[STRICT[char]] += 1
                if general:
                    broken.append({
                        "page": page_no,
                        "code": "U+%04X" % ord(char),
                        "name": STRICT[char],
                        "between_arabic": arabic,
                        "context": text[max(0, index - 18):index + 18].replace("\n", "\\n"),
                    })
            elif char in OTHER_INVISIBLE:
                others[OTHER_INVISIBLE[char]] += 1
        for match in re.finditer(r"\S*\u2060\S*", text):
            words.append({"page": page_no, "word": match.group(0).replace("\u2060", "")})
    return {
        "reader": name,
        "version": readers.version_of(name),
        "pages": len(pages),
        "characters": sum(len(t) for t in pages),
        "controls": dict(sorted(counts.items())),
        "control_total": sum(counts.values()),
        "controls_in_word": dict(sorted(counts_in_word.items())),
        "controls_in_word_total": sum(counts_in_word.values()),
        "controls_between_arabic": dict(sorted(counts_between_arabic.items())),
        "between_arabic_count": sum(counts_between_arabic.values()),
        "other_invisible": dict(sorted(others.items())),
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
        "repo": repo_state(),
        "readers_available": {name: readers.version_of(name) for name in ok},
        "readers_missing": missing,
        "readings": [],
    }
    for name in readers.MATRIX:
        if name not in ok:
            continue
        try:
            result["readings"].append(measure_one(name, args.pdf))
        except Exception as exc:                       # one broken adapter must not hide the other five
            result["readings"].append({"reader": name, "version": readers.version_of(name),
                                       "error": "%s: %s" % (type(exc).__name__, exc)})
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            fh.write(payload + "\n")
        for row in result["readings"]:
            if "error" in row:
                print("%-9s ERROR %s" % (row["reader"], row["error"]))
            else:
                print("%-9s %-28s U+2060=%d between-arabic=%d in-word=%d controls=%d"
                      % (row["reader"], row["version"], row["controls"].get("WJ", 0),
                         row["between_arabic_count"], row["broken_word_count"], row["control_total"]))
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
