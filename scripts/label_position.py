#!/usr/bin/env python3
"""A list number must not land INSIDE its own sentence in what a reader copies.

The 2026-12-23 tag round made a number and its text one list item; a text-layer pass that reads the tree then
drew the number last, and two readers copied it between two words of its own sentence. No check saw it: every
tag was right, only the copy was wrong. So this measures the COPY.

Source: every list item that declares its label (`data-list-label`). Reader: its text, one page at a time.
The item's sentence is the window of the page's words holding most of the body's words, in their order; the
label is `inside` when that window holds more copies of the label than the body itself does. A sentence that
cannot be located fails. A label is `missing` when its page holds no copy beyond the body's own, or fewer
copies than another required reader finds there. NOT seen: a number lost by every reader alike (the tree and
render checks cover that side), and an item whose sentence breaks across two pages (it fails as unlocated).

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


def rejoin(page, body, label):
    """Join the halves of a word a reader split; True when the label sits between the two halves."""
    need, out, between, i = set(body), [], False, 0
    while i < len(page):
        word = page[i]
        if word not in need:
            if i + 1 < len(page) and word + page[i + 1] in need:
                out.append(word + page[i + 1])
                i += 2
                continue
            if i + 2 < len(page) and page[i + 1] in label and word + page[i + 2] in need:
                between = True
        out.append(word)
        i += 1
    return out, between


def in_order(body, window) -> int:
    """Length of the longest common subsequence: how much of the sentence the window reads in order."""
    row = [0] * (len(window) + 1)
    for word in body:
        diagonal = 0
        for j, other in enumerate(window, 1):
            diagonal, row[j] = row[j], diagonal + 1 if word == other else max(row[j], row[j - 1])
    return row[-1]


def windows(body, page):
    """(body words found, start, end) for every MINIMAL window of `page`: dropping either end word would
    lose a body word. A window reaching into the previous sentence for a word it already holds is not one."""
    need = Counter(body)
    for start, first in enumerate(page):
        if first not in need:
            continue
        have, found = Counter(), 0
        for end in range(start, min(len(page), start + len(body) + SLACK)):
            word = page[end]
            if word in need:
                found += have[word] < need[word]
                have[word] += 1
                if have[first] > need[first]:
                    break                                # the opening word is repeated inside: not needed
                if have[word] <= need[word]:
                    yield found, start, end


def judge(label, body, pages, used=()):
    """(status, page number, (start, end)) for one item in one reader: outside | inside | missing |
    unlocated. `used` holds the windows already given to an item with the SAME sentence."""
    own = Counter(body)
    scored = []
    for number, page in enumerate(pages, 1):
        page, between = rejoin(page, body, label)
        scored += [(found, number, start, end, page, between) for found, start, end in windows(body, page)
                   if not any(n == number and start <= e and end >= s for n, s, e in used)]
    most = max((row[0] for row in scored), default=0)
    if not body or most < MIN_COVERAGE * len(body):
        return "unlocated", (scored[0][1] if scored else 1), None

    def rank(row):
        _found, number, start, end, page, between = row
        window = page[start:end + 1]
        held = between or any(window.count(mark) > own[mark] for mark in label)
        return in_order(body, window), start - end, held, -number, -start

    _found, number, start, end, page, between = max((row for row in scored if row[0] == most), key=rank)
    window = page[start:end + 1]
    if between or any(window.count(mark) > own[mark] for mark in label):
        return "inside", number, (start, end)
    if any(page.count(mark) <= own[mark] for mark in label):
        return "missing", number, (start, end)
    return "outside", number, (start, end)


def labelled_items(markup: str) -> list[dict]:
    """Items that declare a label and have a sentence of their own to land inside."""
    return [item for item in text_contract.list_item_blocks(markup) if item["has_label"] and item["body"]]


def item_name(item) -> str:
    return " ".join(item["body"][:4])


def measure(markup: str, reader_pages: dict) -> list[dict]:
    """One row per (reader, labelled item)."""
    words = {reader: [page_words(page) for page in pages] for reader, pages in sorted(reader_pages.items())}
    rows = []
    for reader, pages in words.items():
        used = {}                                        # sentence -> windows already taken in this reader
        for item in labelled_items(markup):
            label, body = runs(item["label"]), runs(item["body"])
            taken = used.setdefault(tuple(body), [])
            status, page, span = judge(label, body, pages, taken)
            if span:
                taken.append((page,) + span)
            if status == "outside" and any(
                    pages[page - 1].count(mark) < max(other[page - 1].count(mark)
                                                      for other in words.values() if len(other) >= page)
                    for mark in label):
                status = "missing"
            rows.append({"reader": reader, "page": page, "label": " ".join(item["label"]),
                         "item": item_name(item), "status": status})
    return rows


def declared_limits(spec: str) -> list[dict]:
    with open(LIMITS_PATH, encoding="utf-8") as handle:
        return json.load(handle).get(spec, [])


def _key(row):
    return (row["reader"], row["page"], row["label"], row["item"])


def problems(rows: list[dict], limits: list[dict], measured) -> list[str]:
    """New inside positions, stale declarations, and anything that could not be judged.  `measured` names
    the readers that ran — given by the caller, so a source with no labelled item cannot pass silently."""
    name = "%s p%d «%s» before «%s»"
    out = []
    inside = Counter(_key(row) for row in rows if row["status"] == "inside")
    declared = Counter(_key(row) for row in limits)
    for reader, page, label, item in sorted((inside - declared).elements()):
        out.append("number inside its own sentence: " + name % (reader, page, label, item))
    for reader, page, label, item in sorted((declared - inside).elements()):
        why = ("declared position no longer occurs, remove it: " if reader in measured
               else "declared position names a reader that was not measured: ")
        out.append(why + name % (reader, page, label, item))
    for row in rows:
        if row["status"] in ("missing", "unlocated"):
            out.append("%s: " % row["status"] + name % (row["reader"], row["page"], row["label"], row["item"]))
    return out
