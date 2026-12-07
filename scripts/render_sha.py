#!/usr/bin/env python3
"""The pixel identity a text-layer change must not break: sha256 of every page's 150 dpi render.

A text-layer rewrite may move no ink. The proof is not a crop someone eyeballed: it is the same page rendered
twice and hashed. `--same` exits 1 the moment one page differs and names the page.

    python3 scripts/render_sha.py out.pdf                          # one line per page
    python3 scripts/render_sha.py --same before.pdf after.pdf      # 0 only if every page is identical
    python3 scripts/render_sha.py --same-tree before/ after/       # every PDF under both trees, paired
    python3 scripts/render_sha.py --same-tree before/ after/ --expect-moved official-Self-billing\\ invoice.pdf
                                                                    # 0 only if THAT pair is the one move

`--same` takes two files, so a claim about a SET of documents (the twelve builds a change must not touch)
had no single command behind it — a loop is not a number a reader can re-run. `--same-tree` pairs the two
trees by relative path, prints one line per pair and one total, and exits 1 when any page moved or a pair
is missing on either side.

`--expect-moved` is the honest form of a DECLARED change: the named pair (repeatable) is allowed to move,
and the exit is 0 only when every other pair is SAME **and** every named pair really moved. A declaration
that is misspelled, an extra move, or a declared move that healed all exit 1 — the claim cannot rot into a
permission slip.

The renderer is PDFium (pypdfium2), at 150 dpi by default: the same engine the invoice gate reads with, so a
page that passes here is one whose glyph positions did not move for the reader that decides the copy.
"""
import argparse
import hashlib
import os
import sys

import pypdfium2 as pdfium


def page_hashes(path: str, dpi: int) -> list[str]:
    doc = pdfium.PdfDocument(path)
    scale = dpi / 72
    return [hashlib.sha256(page.render(scale=scale).to_pil().tobytes()).hexdigest() for page in doc]


def _pdfs_by_relative_path(root: str) -> dict[str, str]:
    """Every PDF under `root`, keyed by its path relative to `root` — the pairing key across two builds."""
    found = {}
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if name.lower().endswith(".pdf"):
                path = os.path.join(dirpath, name)
                found[os.path.relpath(path, root)] = path
    return found


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdfs", nargs="*")
    ap.add_argument("--same", action="store_true", help="exactly two files: refuse unless every page matches")
    ap.add_argument("--same-tree", nargs=2, metavar=("BEFORE", "AFTER"),
                    help="every PDF under both trees, paired by relative path")
    ap.add_argument("--expect-moved", action="append", default=[], metavar="REL",
                    help="with --same-tree: this relative path is ALLOWED to move; every other pair must be "
                         "SAME and this one must really move (repeatable)")
    ap.add_argument("--dpi", type=int, default=150)
    args = ap.parse_args(argv)

    if args.expect_moved and not args.same_tree:
        ap.error("--expect-moved is a --same-tree declaration; it has no meaning for one file")

    if args.same_tree:
        if args.pdfs:
            ap.error("--same-tree pairs two trees by itself; do not also name files")
        before, after = (_pdfs_by_relative_path(root) for root in args.same_tree)
        only = sorted(set(before) ^ set(after))
        pairs = sorted(set(before) & set(after))
        same = 0
        moved: list[str] = []
        for rel in pairs:
            a, b = page_hashes(before[rel], args.dpi), page_hashes(after[rel], args.dpi)
            ok = a == b
            same += ok
            if not ok:
                moved.append(rel)
            worst = ("pages " + " ".join(str(i + 1) for i, (x, y) in enumerate(zip(a, b)) if x != y)
                     if len(a) == len(b) else "page counts")
            print(f"{rel:28} {'SAME' if ok else 'MOVED'} · {len(a)} vs {len(b)} page(s) at {args.dpi} dpi · {worst}")
        declared = sorted(set(args.expect_moved))
        unexpected = sorted(set(moved) - set(declared))
        not_moved = sorted(set(declared) - set(moved))
        print(f"\npixels SAME: {same}/{len(pairs)}" + (f" · unpaired: {only}" if only else ""))
        if declared:
            print(f"declared moves: {len(declared)} · moved: {len(moved)} · "
                  f"unexpected: {unexpected or '—'} · declared-but-not-moved: {not_moved or '—'}")
        if only:
            return 1
        if declared:
            # A declaration is a claim in BOTH directions: an extra move fails, and a declared move that
            # healed fails too (a stale permission is how a gate stops measuring).
            return 0 if not unexpected and not not_moved else 1
        return 0 if same == len(pairs) else 1

    if args.same:
        if len(args.pdfs) != 2:
            ap.error("--same takes exactly two files")
        a, b = (page_hashes(p, args.dpi) for p in args.pdfs)
        worst = "pages " + " ".join(str(i + 1) for i, (x, y) in enumerate(zip(a, b)) if x != y) if len(a) == len(b) else "page counts"
        print(f"{'SAME' if a == b else 'MOVED'} · {len(a)} vs {len(b)} page(s) at {args.dpi} dpi · {worst}")
        return 0 if a == b else 1

    if not args.pdfs:
        ap.error("name at least one PDF, or use --same / --same-tree")
    for path in args.pdfs:
        for no, digest in enumerate(page_hashes(path, args.dpi), 1):
            print(f"{path} {no} {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
