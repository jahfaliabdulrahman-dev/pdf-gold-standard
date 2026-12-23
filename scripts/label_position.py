#!/usr/bin/env python3
"""A list number must not land INSIDE its own sentence in what a reader copies.

The 2026-12-23 tag round made a number and its text one list item; a text-layer pass that reads the tree then
drew the number last, and two readers copied it between two words of its own sentence. No check saw it: every
tag was right, only the copy was wrong. So this measures the COPY.

Source: every list item that declares its label (`data-list-label`). Reader: its text, one page at a time.
The item's sentence is the shortest window of the page's words holding most of the body's words; the label is
`inside` when that window holds more copies of the label than the body itself does. A sentence that cannot be
located and a number that vanished are failures too — neither is allowed to read as a pass.

Positions that are inside today and may not be repaired yet are declared ONE BY ONE, by name, in
`docs/layers/label-position-limits.json`. A declared position that no longer occurs is refused as well, so the
list cannot hold a slot open for a new defect.
"""
import json
import os
import re
from collections import Counter

import text_contract

HERE = os.path.dirname(os.path.abspath(__file__))
LIMITS_PATH = os.path.join(HERE, "..", "docs", "layers", "label-position-limits.json")

BIDI = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
#: how many words beyond the body's own length a window may hold (the label, a word a reader split)
SLACK = 6
#: share of the body's words that must be in the window before the sentence counts as located
MIN_COVERAGE = 0.7
#: a reader glues a list number, or a Latin name, to the Arabic word beside it («١تسلسل», «وبياناتsRGB»), so a
#: word is compared as its runs of one script — the same split on the source side and on the reader side
SCRIPT_RUN = re.compile("[\u0660-\u0669]+|[0-9]+|[A-Za-z]+|[^\u0660-\u06690-9A-Za-z]+")


def runs(words) -> list[str]:
    return [part for word in words for part in SCRIPT_RUN.findall(word)]


def page_words(page: str) -> list[str]:
    return runs(text_contract.words(BIDI.sub("", page)))


def locate(body, page):
    """(found, start, end) of the best window of `page`: most body words, then the shortest."""
    need = Counter(body)
    best = (0, 0, 0, 0)                                  # found, -length, start, end
    for start, first in enumerate(page):
        if first not in need:
            continue
        have, found = Counter(), 0
        for end in range(start, min(len(page), start + len(body) + SLACK)):
            word = page[end]
            if word not in need:
                continue
            if have[word] < need[word]:
                found += 1
            have[word] += 1
            key = (found, start - end)
            if key > best[:2]:
                best = (found, start - end, start, end)
    return best[0], best[2], best[3]


def judge(label, body, pages):
    """(status, page number) for one item in one reader: outside | inside | missing | unlocated."""
    scored = [(locate(body, words), number, words) for number, words in enumerate(pages, 1)]
    (found, start, end), number, words = max(scored, key=lambda row: (row[0][0], -row[1]))
    if not body or found < MIN_COVERAGE * len(body):
        return "unlocated", number
    window = words[start:end + 1]
    own = Counter(body)
    if any(words.count(mark) <= own[mark] for mark in label):
        return "missing", number
    if any(window.count(mark) > own[mark] for mark in label):
        return "inside", number
    return "outside", number


def labelled_items(markup: str) -> list[dict]:
    return [item for item in text_contract.list_item_blocks(markup) if item["has_label"]]


def item_name(item) -> str:
    return " ".join(item["body"][:4])


def measure(markup: str, reader_pages: dict) -> list[dict]:
    """One row per (reader, labelled item)."""
    rows = []
    for reader, pages in sorted(reader_pages.items()):
        words = [page_words(page) for page in pages]
        for item in labelled_items(markup):
            status, page = judge(runs(item["label"]), runs(item["body"]), words)
            rows.append({"reader": reader, "page": page, "label": " ".join(item["label"]),
                         "item": item_name(item), "status": status})
    return rows


def declared_limits(spec: str) -> list[dict]:
    with open(LIMITS_PATH, encoding="utf-8") as handle:
        return json.load(handle).get(spec, [])


def _key(row):
    return (row["reader"], row["page"], row["label"], row["item"])


def problems(rows: list[dict], limits: list[dict]) -> list[str]:
    """New inside positions, stale declarations, and anything that could not be judged."""
    name = "%s p%d «%s» before «%s»"
    out = []
    inside = Counter(_key(row) for row in rows if row["status"] == "inside")
    declared = Counter(_key(row) for row in limits)
    for reader, page, label, item in sorted((inside - declared).elements()):
        out.append("number inside its own sentence: " + name % (reader, page, label, item))
    measured = {row["reader"] for row in rows}
    for reader, page, label, item in sorted((declared - inside).elements()):
        if reader in measured:
            out.append("declared position no longer occurs, remove it: " + name % (reader, page, label, item))
    for row in rows:
        if row["status"] in ("missing", "unlocated"):
            out.append("%s: " % row["status"] + name % (row["reader"], row["page"], row["label"], row["item"]))
    return out
