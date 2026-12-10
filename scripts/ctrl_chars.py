"""The project's formatting-character rule — one definition, shared by the gate and the measurement tools.

The rule (docs/layers/CONTRACT.md, L7/R1): no formatting character may sit inside a word in any text that
reaches a consumer. A word character is a Unicode letter or digit; the formatting characters are the set
below. "Inside a word" means the nearest non-formatting character on each side is a word character, so a
run of controls counts every character in it and overlapping pairs are counted once each.

Two verdicts are returned per character:

  * `general` — a word character on both sides (Arabic or Latin or a digit),
  * `arabic`  — an Arabic word character (letter or combining mark) on both sides: the rule the pipeline
                writes down. The mark case is measured: pdfminer's ZWSP often sits between a letter and its
                shadda, and a reader cuts the word there.

They are separate on purpose: poppler and pdfminer SYNTHESISE bidi controls (U+202A..U+202E) around runs,
and those are not in the file. Counting them as document defects would make the check fail on a clean file.
"""
from __future__ import annotations

import unicodedata

FORMATTING = {
    "\u200b": "ZWSP", "\u200c": "ZWNJ", "\u200d": "ZWJ", "\u200e": "LRM", "\u200f": "RLM",
    "\u202a": "LRE", "\u202b": "RLE", "\u202c": "PDF", "\u202d": "LRO", "\u202e": "RLO",
    "\u2060": "WJ", "\u2061": "FA", "\u2062": "IT", "\u2063": "IS", "\u2064": "IP",
    "\u2066": "LRI", "\u2067": "RLI", "\u2068": "FSI", "\u2069": "PDI",
}
OTHER_INVISIBLE = {"\u061c": "ALM", "\u0640": "TATWEEL"}


def is_word_char(char: str) -> bool:
    """A letter, a digit, or a combining mark: a mark belongs to the word it modifies."""
    if not char:
        return False
    return char.isalpha() or char.isdigit() or unicodedata.category(char).startswith("M")


# Arabic word characters: the full letter blocks plus the combining marks. A mark is part of the word —
# a control between a letter and its shadda breaks the word just as surely as one between two letters.
ARABIC_LETTER_RANGES = (
    ("\u0620", "\u064a"), ("\u066e", "\u06d3"), ("\u06d5", "\u06d5"),
    ("\u06fa", "\u06ff"), ("\u0671", "\u0671"),
)
ARABIC_MARK_RANGES = (
    ("\u0610", "\u061a"), ("\u064b", "\u065f"), ("\u0670", "\u0670"), ("\u06d6", "\u06ed"),
)


def _in_ranges(char: str, ranges) -> bool:
    return any(low <= char <= high for low, high in ranges)


def is_arabic_letter(char: str) -> bool:
    return _in_ranges(char, ARABIC_LETTER_RANGES)


def is_arabic_word_char(char: str) -> bool:
    return is_arabic_letter(char) or _in_ranges(char, ARABIC_MARK_RANGES)


def neighbours(text: str, index: int) -> tuple[str, str]:
    """The nearest non-formatting characters on each side of the character at `index`."""
    left = index - 1
    while left >= 0 and text[left] in FORMATTING:
        left -= 1
    right = index + 1
    while right < len(text) and text[right] in FORMATTING:
        right += 1
    return (text[left] if left >= 0 else "", text[right] if right < len(text) else "")


def verdict(text: str, index: int) -> tuple[bool, bool]:
    """(inside any word, between two Arabic word characters) for the character at `index`."""
    left, right = neighbours(text, index)
    return (is_word_char(left) and is_word_char(right),
            is_arabic_word_char(left) and is_arabic_word_char(right))


def violations(text: str, arabic_only: bool = False) -> list[dict]:
    """Every formatting character inside a word, in text order, with its verdict and a small context."""
    found = []
    for index, char in enumerate(text):
        if char not in FORMATTING:
            continue
        general, arabic = verdict(text, index)
        if arabic_only and not arabic:
            continue
        if not general:
            continue
        found.append({
            "index": index,
            "code": "U+%04X" % ord(char),
            "name": FORMATTING[char],
            "arabic": arabic,
            "context": text[max(0, index - 18):index + 18].replace("\n", "\\n"),
        })
    return found


def counts(text: str) -> dict:
    """{code_name: count} for every formatting character in the text (no verdict)."""
    out: dict[str, int] = {}
    for char in text:
        if char in FORMATTING:
            name = FORMATTING[char]
            out[name] = out.get(name, 0) + 1
    return out
