#!/usr/bin/env python3
"""Stage 2 inventory: the 54 blocks at-read cannot place, and the 301 text MCIDs with no semantic parent.

Read-only. Prints one JSON document; no number here is typed by hand.

    python3 reports/screen-reader-2026-12-10/stage2_inventory.py guide-v2-ar.pdf --json out.json
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from html.parser import HTMLParser

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "scripts"))

import logical_order  # noqa: E402
import screen_reader as sr  # noqa: E402

SKIP = {"style", "script", "svg"}


class Tokens(HTMLParser):
    """Words with the nearest open element's tag and class, in DOM order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tokens = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        attributes = dict(attrs)
        self.stack.append((tag, attributes.get("class", "")))

    def handle_startendtag(self, tag, attrs):
        return

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.skip or not self.stack:
            return
        tag, cls = self.stack[-1]
        for word in sr.words(data):
            self.tokens.append({"word": word, "tag": tag, "class": cls})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf")
    parser.add_argument("--json")
    args = parser.parse_args()

    pdf = pikepdf.open(args.pdf)
    markup = sr.rendered_markup()
    _draw, spoken, texts, _artifacts = sr.read_pages(pdf)
    units = sr.struct_units(pdf)
    blocks, bad, controls = sr.blocks_from_units(units, texts)

    noninvertible = []
    dom = sr.dom_words(markup)
    for block in blocks:
        if sr._contiguous(block["words"], dom):
            continue
        page, mcid = block["page"], block["mcid"]
        raw = texts.get(page, {}).get(mcid, "")
        logical, why = logical_order.invert_verified(raw)
        noninvertible.append({
            "page": page + 1, "mcid": mcid, "role": block.get("source"), "raw": raw,
            "logical": logical, "why": why, "words": block["words"],
        })
    round_trip = [row for row in bad if "contiguous" not in row["why"]]

    without = sr.text_without_semantic(pdf, spoken)
    tokenizer = Tokens()
    tokenizer.feed(markup)
    tokens = tokenizer.tokens

    def class_for(words):
        if not words:
            return None
        key = tuple(sorted(words))
        for start in range(len(tokens) - len(words) + 1):
            if tuple(sorted(token["word"] for token in tokens[start:start + len(words)])) == key:
                first = tokens[start]
                return {"tag": first["tag"], "class": first["class"], "start": start}
        return None

    distribution = Counter()
    per_class = defaultdict(list)
    unmatched = []
    for row in without:
        raw = texts.get(row["page"] - 1, {}).get(row["mcid"], "")
        logical, _why = logical_order.invert_verified(raw)
        words = sr.words(logical) if logical else sr.words(raw)
        found = class_for(words)
        if found is None:
            unmatched.append({"page": row["page"], "mcid": row["mcid"], "words": words[:8]})
            distribution["unmatched"] += 1
            continue
        key = found["class"] or found["tag"]
        distribution[key] += 1
        per_class[key].append({"page": row["page"], "mcid": row["mcid"], "tag": found["tag"]})

    result = {
        "pdf": os.path.basename(args.pdf),
        "blocks": len(blocks),
        "contiguous_failures": len(noninvertible),
        "round_trip_failures": len(round_trip),
        "noninvertible": noninvertible,
        "round_trip": round_trip,
        "text_without_semantic": len(without),
        "distribution": dict(distribution.most_common()),
        "per_class_sample": {key: value[:5] for key, value in per_class.items()},
        "unmatched": unmatched[:20],
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print("blocks %d · non-contiguous %d · round-trip %d · no-semantic %d"
          % (len(blocks), len(noninvertible), result["round_trip_failures"], len(without)))
    print("distribution:", dict(distribution.most_common()))
    if unmatched:
        print("unmatched:", len(unmatched), "first", unmatched[:3])
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
