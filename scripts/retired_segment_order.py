#!/usr/bin/env python3
"""The RETIRED `segment-order` rule, kept for measurement only — never imported by the shipped checker.

Two pieces of history live here, and nowhere else in the tree:

  · `segments(text, vocab)` — the old unit: one row per TEXT LINE with >= 2 Arabic words. The geometric rule
    compares maximal RUNS instead (`conformance/checks/segment_order.py:runs`), because a line is not a run.
  · `majority_rule(...)` — `origin/main`'s shipped rule verbatim: readers grouped by sorted word multiset, one
    vote per reader, at least three voters, a strict majority, no palindrome.

They are separated from the shipped module on purpose. `conformance/checks/segment_order.py` declares "NO
MAJORITY ANYWHERE", and an exported unit whose only consumer re-runs the vote makes that claim false at the
file level even while the runtime path is clean. A reader of the shipped module should not have to grep the
scripts to check it. Nothing here is imported by `arabic_pdf_check`; the import graph is one-way, and
`scripts/pr8_verify.py` asserts it.
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))

from conformance.checks import lexical                                              # noqa: E402


def segments(text: str, vocab: frozenset[str]) -> list[dict]:
    """One row per LINE with >= 2 Arabic words — the retired rule's unit, verbatim.

    ONE tokenisation pipeline: `lexical.tokens` returns each word DISPLAYED (presentation forms folded to base
    letters, marks stripped) and its normalised form (the comparison key). A second tokeniser here would be a
    second definition of an Arabic run, free to drift from `lexical.words`.
    """
    out = []
    for line in (text or "").splitlines():
        pairs = lexical.tokens(line)
        if len(pairs) < 2:
            continue
        canonical, raw, reversed_count = [], [], 0
        for word, n in pairs:
            if n in vocab:
                canonical.append(n)
            elif n[::-1] in vocab:
                canonical.append(n[::-1])
                reversed_count += 1
            else:
                canonical.append(n)
            raw.append(word)
        out.append({"words": tuple(canonical), "display": tuple(raw), "letter_reversed": reversed_count})
    return out


def majority_rule(texts: dict[str, str], vocab: frozenset[str],
                  pages: dict[str, list[str]] | None = None) -> tuple[dict, set[tuple[str, tuple]]]:
    """(positions, {(reader, words)} the majority judged) — `origin/main`'s shipped rule, unchanged.

    Grouping by the sorted word multiset, one vote per reader (a reader whose readings of one multiset differ
    abstains), at least three voters, a strict majority, no palindrome. A reading is "judged by the majority"
    when its multiset reached a majority — that is condition و's denominator. The page of a position is
    recovered the old way (searching the reader's own pages for the line), because the retired rule had no
    other way to name one.
    """
    per_reader: dict[str, list[dict]] = {}
    for name, text in (texts or {}).items():
        reader_pages = (pages or {}).get(name) or []
        if reader_pages:
            rows = [dict(row, page=no) for no, page in enumerate(reader_pages, 1)
                    for row in segments(page, vocab)]
        else:
            rows = [dict(row, page=None) for row in segments(text, vocab)]
        per_reader[name] = rows
    groups: dict[tuple[str, ...], dict[str, list[dict]]] = {}
    for name, rows in per_reader.items():
        for row in rows:
            if row["letter_reversed"]:
                continue
            groups.setdefault(tuple(sorted(row["words"])), {}).setdefault(name, []).append(row)
    out: dict[str, list[dict]] = {}
    judged: set[tuple[str, tuple]] = set()
    for by_reader in groups.values():
        votes: dict[str, dict] = {}
        for name, rows in by_reader.items():
            sequences = {row["words"] for row in rows}
            if len(sequences) != 1:
                continue
            votes[name] = rows[0]
        if len(votes) < 3:
            continue
        counts: dict[tuple[str, ...], int] = {}
        for row in votes.values():
            counts[row["words"]] = counts.get(row["words"], 0) + 1
        majority = max(counts, key=lambda seq: counts[seq])
        if counts[majority] < len(votes) // 2 + 1:
            continue
        if majority == majority[::-1]:
            continue
        for name, row in votes.items():
            judged.add((name, row["words"]))
        for name, row in votes.items():
            if row["words"] == majority[::-1]:
                out.setdefault(name, []).append({
                    "words": list(row["words"]), "display": list(row["display"]),
                    "reversed_of": list(majority), "page": row.get("page")})
    return out, judged
