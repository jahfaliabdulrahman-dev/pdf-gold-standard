"""Mutate the /ActualText Spans of one page, to find which property Acrobat chokes on.

Modes:
  drop-actualtext  remove /ActualText from the Span (the structure stays)
  actualtext-raw   set /ActualText to the painted glyph text of the MCID
  bare-int         replace the MCR dictionary with a bare MCID integer
  drop-pg          remove /Pg from the Span
  drop-k-pg        remove /Pg from the MCR
  move-to-parent   move /ActualText onto the Span's parent element and dissolve the Span

Usage:
  python mutate_span.py IN.pdf OUT.pdf --page 2 --mode actualtext-raw
"""
import argparse
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text
import structure_repair


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--mode", required=True)
    args = ap.parse_args()
    pdf = pikepdf.open(args.src)
    page_of = structure_repair.page_index(pdf)
    texts = page_text.read_pages(pdf)[2]
    target = args.page - 1
    st = pdf.Root["/StructTreeRoot"]
    spans = []

    def rec(node, page, parent):
        if isinstance(node, pikepdf.Array):
            for kid in node:
                rec(kid, page, parent)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            spans.append((node, parent, page, node.get("/K")))
        rec(node.get("/K"), page, node)

    rec(st.get("/K"), None, st)
    count = 0
    for node, parent, page, k in spans:
        if page != target:
            continue
        mcid = int(k["/MCID"]) if isinstance(k, pikepdf.Dictionary) else int(k)
        if args.mode == "drop-actualtext":
            del node["/ActualText"]
        elif args.mode == "actualtext-raw":
            node["/ActualText"] = pikepdf.String(texts.get(target, {}).get(mcid, ""))
        elif args.mode == "bare-int":
            node["/K"] = mcid
        elif args.mode == "drop-pg":
            if "/Pg" in node:
                del node["/Pg"]
        elif args.mode == "drop-k-pg":
            if isinstance(k, pikepdf.Dictionary) and "/Pg" in k:
                del k["/Pg"]
        elif args.mode == "sentinel":
            node["/ActualText"] = pikepdf.String("ZZZSENTINEL")
        elif args.mode == "move-to-parent":
            parent["/ActualText"] = node["/ActualText"]
            parent["/K"] = k
            if isinstance(k, pikepdf.Dictionary):
                k["/P"] = parent
            arr = structure_repair._parent_array(pdf, pdf.pages[page])
            if arr is not None and mcid < len(arr):
                arr[mcid] = parent
        else:
            raise SystemExit(f"unknown mode {args.mode}")
        count += 1
    pdf.save(args.dst)
    print(f"{args.mode}: mutated {count} span(s) on page {args.page}")


if __name__ == "__main__":
    main()
