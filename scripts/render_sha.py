#!/usr/bin/env python3
"""The pixel identity a text-layer change must not break: sha256 of every page's 150 dpi render.

A text-layer rewrite may move no ink. The proof is not a crop someone eyeballed: it is the same page rendered
twice and hashed. `--same` exits 1 the moment one page differs and names the page.

    python3 scripts/render_sha.py out.pdf                          # one line per page
    python3 scripts/render_sha.py --same before.pdf after.pdf      # 0 only if every page is identical
    python3 scripts/render_sha.py --same-tree before/ after/       # every PDF under both trees, paired

`--same` takes two files, so a claim about a SET of documents (the twelve builds a change must not touch)
had no single command behind it — a loop is not a number a reader can re-run. `--same-tree` pairs the two
trees by relative path, prints one line per pair and one total, and exits 1 when any page moved or a pair
is missing on either side.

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
    ap.add_argument("--dpi", type=int, default=150)
    args = ap.parse_args(argv)

    if args.same_tree:
        if args.pdfs:
            ap.error("--same-tree pairs two trees by itself; do not also name files")
        before, after = (_pdfs_by_relative_path(root) for root in args.same_tree)
        only = sorted(set(before) ^ set(after))
        pairs = sorted(set(before) & set(after))
        same = 0
        for rel in pairs:
            a, b = page_hashes(before[rel], args.dpi), page_hashes(after[rel], args.dpi)
            ok = a == b
            same += ok
            worst = ("pages " + " ".join(str(i + 1) for i, (x, y) in enumerate(zip(a, b)) if x != y)
                     if len(a) == len(b) else "page counts")
            print(f"{rel:28} {'SAME' if ok else 'MOVED'} · {len(a)} vs {len(b)} page(s) at {args.dpi} dpi · {worst}")
        print(f"\npixels SAME: {same}/{len(pairs)}" + (f" · unpaired: {only}" if only else ""))
        return 0 if same == len(pairs) and not only else 1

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
