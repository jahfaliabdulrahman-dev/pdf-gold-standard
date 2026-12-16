#!/usr/bin/env python3
"""Inventory tiling patterns that paint a raster image — the construction Chrome emits for a CSS
gradient it cannot keep vector (a Type-1 pattern whose cell draws an image XObject).

Usage: python3 scripts/tiled_gradient_inventory.py <pdf> [--json out.json]

Zero rows is the delivery gate's floor and the only passing inventory. Nothing here is a name list:
Chrome renumbers its patterns every build, so the rule reads the structure.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pikepdf  # noqa: E402

from conformance import pdfops  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("--json", help="write every row to this JSON file")
    args = ap.parse_args()

    try:
        pdf = pikepdf.open(args.pdf)
    except Exception as exc:
        print(f"REFUSED - unreadable PDF: {type(exc).__name__}: {exc}")
        return 2

    rows = pdfops.tiled_pattern_images(pdf)
    pages = sorted({r["page"] for r in rows})
    print(f"{len(rows)} tiling pattern(s) that paint a raster image, on {len(pages)} page(s) "
          f"of {len(pdf.pages)}")
    for r in rows:
        bbox = "[" + ", ".join(f"{v:g}" for v in r["bbox"]) + "]"
        print(f"  p{r['page']:02d} {r['name']} bbox={bbox} step={r['xstep']:g}x{r['ystep']:g} "
              f"images={' '.join(r['images'])}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        print("json:", args.json)

    return 1 if rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
