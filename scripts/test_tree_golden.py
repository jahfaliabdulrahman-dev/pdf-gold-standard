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

import logical_order  # noqa: E402
import spec_loader  # noqa: E402

BLOCK_ROLES = ("/P", "/LI", "/Lbl", "/LBody", "/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/TH", "/TD")
GOLDEN_PATH = os.path.join(REPO, "docs", "layers", "tree-golden.json")


def words(text):
    return tuple(text.split())


def page_summaries(pdf_path):
    """Per page (1-based): ``ROLE words`` for every block-role structure element, in tree order."""
    import page_text
    import screen_reader
    pdf = pikepdf.open(pdf_path)
    texts = page_text.read_pages(pdf)[2]
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: index for index, page in enumerate(pages)}
    out = defaultdict(list)

    def walk(node, page, stack):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, stack)
            return
        if isinstance(node, int):
            if stack:
                raw = texts.get(page, {}).get(int(node), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer, _p in stack:
                        buffer.append(logical if logical is not None else raw)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/OBJR":
            return
        if kind == "/MCR":
            if "/MCID" in node and stack:
                raw = texts.get(page, {}).get(int(node.MCID), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer, _p in stack:
                        buffer.append(logical if logical is not None else raw)
            return
        role = str(node["/S"]) if "/S" in node else None
        opened = role in BLOCK_ROLES
        if opened:
            stack.append(([], page))
        actual = screen_reader._text_value(node["/ActualText"]) if "/ActualText" in node else None
        if actual is not None:
            for buffer, _p in stack:
                buffer.append(actual)
        else:
            if "/MCID" in node and stack:
                raw = texts.get(page, {}).get(int(node.MCID), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer, _p in stack:
                        buffer.append(logical if logical is not None else raw)
            if "/K" in node:
                walk(node["/K"], page, stack)
        if opened:
            buffer, opened_page = stack.pop()
            value = words(" ".join(buffer))
            if value and opened_page is not None:
                out[opened_page + 1].append("%s %s" % (role, " ".join(value)))

    walk(pdf.Root.StructTreeRoot["/K"], None, [])
    return {str(page): lines for page, lines in sorted(out.items())}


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
        pages = golden.get(spec_name, {}).get("pages", list(summaries))
        golden[spec_name] = {"document": os.path.basename(args.pdf),
                             "pages": {page: summaries.get(page, []) for page in pages}}
        with open(GOLDEN_PATH, "w", encoding="utf-8") as handle:
            json.dump(golden, handle, ensure_ascii=False, indent=1)
        print("golden written: %s -> %s (%d page(s))" % (spec_name, GOLDEN_PATH, len(golden[spec_name]["pages"])))
        return 0
    entry = golden.get(spec_name)
    if not entry:
        print("FAIL tree-golden - no golden for %s in %s" % (spec_name, GOLDEN_PATH))
        return 1
    bad = 0
    for page, expected in entry["pages"].items():
        got = summaries.get(page, [])
        if got != expected:
            bad += 1
            print("FAIL tree-golden - %s page %s" % (os.path.basename(args.pdf), page))
            for line in expected:
                if line not in got:
                    print("   golden %s" % line[:160])
            for line in got:
                if line not in expected:
                    print("   built  %s" % line[:160])
    if bad:
        print("\nTREE GOLDEN FAILED — %d page(s) differ" % bad)
        return 1
    print("PASS tree-golden - %s: %d page summary(ies) unchanged" % (os.path.basename(args.pdf), len(entry["pages"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
