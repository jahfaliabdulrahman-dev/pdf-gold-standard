#!/usr/bin/env python3
"""Golden: the tag-tree summary of every page whose tags changed in the 2026-12-23 x-ray round.

One line per block-role element, ``ROLE words``, in tree order, for each page the round changed (report
1·5·6·8·9·10·11·13 and guide 5). A page's summary is the printed word sequence of its blocks: it moves
when a label leaves its body, when a card splits, or when a heading is re-ordered.

Usage: python3 scripts/test_tree_golden.py <built.pdf> [--update]
       (`--update` rewrites this document's pages in docs/layers/tree-golden.json for review)
"""
import argparse
import json
import os
import sys
from collections import defaultdict

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)

import spec_loader  # noqa: E402

GOLDEN_PATH = os.path.join(REPO, "docs", "layers", "tree-golden.json")


def words(text):
    return tuple(text.split())


def page_summaries(pdf_path):
    """Per page (1-based): ``ROLE words`` for every block-role structure element, from the gate's own walker."""
    import page_text
    import screen_reader
    out = defaultdict(list)
    with pikepdf.open(pdf_path) as pdf:
        texts = page_text.read_pages(pdf)[2]
        for role, page, text, _node in screen_reader.walk_blocks(pdf, texts):
            value = words(text)
            if value and page is not None:
                out[page + 1].append("%s %s" % (role, " ".join(value)))
    return {str(page): lines for page, lines in sorted(out.items())}


def differences(expected_pages, summaries):
    """[(page, only in the golden, only in the build)] for every listed page that differs."""
    out = []
    for page, expected in expected_pages.items():
        got = summaries.get(page, [])
        if got != expected:
            out.append((page, [x for x in expected if x not in got], [x for x in got if x not in expected]))
    return out


def empty_pages(pages, summaries):
    """Listed pages the build yields nothing for: writing them would make the golden pass on nothing."""
    return [page for page in pages if not summaries.get(page)]


def updated_entry(golden, spec_name, document, summaries):
    """(the new golden entry, []) — or (None, the pages that would be written empty)."""
    pages = golden.get(spec_name, {}).get("pages", list(summaries))
    empty = empty_pages(pages, summaries)
    if empty or not pages:
        return None, empty or ["no page at all"]
    return {"document": document, "pages": {page: summaries[page] for page in pages}}, []


def control_problems(expected_pages, summaries):
    """The judge seen failing, on every run: a tampered golden, a vanished page and an empty update."""
    page = next(iter(expected_pages))
    problems = []
    if not differences({**expected_pages, page: expected_pages[page] + ["/P مزروع"]}, summaries):
        problems.append("a golden with a planted line passed")
    if not differences(expected_pages, {key: value for key, value in summaries.items() if key != page}):
        problems.append("a build missing page %s passed" % page)
    if updated_entry({"doc": {"pages": expected_pages}}, "doc", "x.pdf", {})[0] is not None:
        problems.append("an update from an empty extraction would be written")
    if updated_entry({}, "doc", "x.pdf", {})[0] is not None:
        problems.append("a first golden from an empty extraction would be written")
    return problems


def main() -> int:
    spec_mod, rest = spec_loader.for_cli()
    parser = argparse.ArgumentParser(description="Golden tag-tree summary per changed page.")
    parser.add_argument("pdf")
    parser.add_argument("--update", action="store_true", help="rewrite this document's pages in the golden")
    args = parser.parse_args(rest)
    spec_name = spec_mod.__name__
    summaries = page_summaries(args.pdf)
    with open(GOLDEN_PATH, encoding="utf-8") as handle:
        golden = json.load(handle)
    if args.update:
        entry, empty = updated_entry(golden, spec_name, os.path.basename(args.pdf), summaries)
        if entry is None:
            print("FAIL tree-golden - refusing to write an empty page: %s" % ", ".join(empty))
            return 1
        golden[spec_name] = entry
        with open(GOLDEN_PATH, "w", encoding="utf-8") as handle:
            json.dump(golden, handle, ensure_ascii=False, indent=1)
        print("golden written: %s -> %s (%d page(s))" % (spec_name, GOLDEN_PATH, len(golden[spec_name]["pages"])))
        return 0
    entry = golden.get(spec_name)
    if not entry:
        print("FAIL tree-golden - no golden for %s in %s" % (spec_name, GOLDEN_PATH))
        return 1
    broken = control_problems(entry["pages"], summaries)
    if broken:
        print("FAIL tree-golden - its own controls: %s" % "; ".join(broken))
        return 1
    failures = differences(entry["pages"], summaries)
    for page, only_golden, only_built in failures:
        print("FAIL tree-golden - %s page %s" % (os.path.basename(args.pdf), page))
        for line in only_golden:
            print("   golden %s" % line[:160])
        for line in only_built:
            print("   built  %s" % line[:160])
    if failures:
        print("\nTREE GOLDEN FAILED — %d page(s) differ" % len(failures))
        return 1
    print("PASS tree-golden - %s: %d page summary(ies) unchanged · controls bite" % (os.path.basename(args.pdf),
                                                                                  len(entry["pages"])))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
