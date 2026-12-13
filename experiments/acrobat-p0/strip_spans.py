"""Remove structure /ActualText Spans (whole document, a page, or one MCID) and repair the ParentTree.

This is a measurement instrument for the Acrobat P0: it answers which span, on which page, makes Acrobat
read the painted text twice. It is NOT a product path.

Usage:
  python strip_spans.py IN.pdf OUT.pdf [--pages 2,10] [--mcids 3,4]
"""
import argparse
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--pages")
    ap.add_argument("--mcids")
    args = ap.parse_args()
    pages = {int(x) - 1 for x in args.pages.split(",")} if args.pages else None
    mcids = {int(x) for x in args.mcids.split(",")} if args.mcids else None
    pdf = pikepdf.open(args.src)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    removed = []

    def page_of_node(node, page):
        if isinstance(node, pikepdf.Dictionary) and "/Pg" in node:
            try:
                return page_of.get(node["/Pg"].objgen, page)
            except Exception:
                return page
        return page

    def removable(node, page):
        if not (isinstance(node, pikepdf.Dictionary) and str(node.get("/S", "")) == "/Span"
                and "/ActualText" in node and "/K" in node):
            return None
        k = node["/K"]
        if isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
            mcid = int(k["/MCID"])
        elif isinstance(k, int):
            mcid = int(k)
        else:
            return None
        page = page_of_node(node, page)
        if pages is not None and page not in pages:
            return None
        if mcids is not None and mcid not in mcids:
            return None
        return (k, mcid, page)

    def visit(owner, container, page):
        if isinstance(container, pikepdf.Array):
            for i, kid in enumerate(container):
                if not isinstance(kid, pikepdf.Dictionary):
                    continue
                hit = removable(kid, page)
                if hit is not None:
                    child, mcid, pg = hit
                    if isinstance(child, pikepdf.Dictionary) and owner is not None:
                        child["/P"] = owner
                    container[i] = child
                    if pg is not None and owner is not None:
                        arr = structure_repair._parent_array(pdf, pdf.pages[pg])
                        if arr is not None and mcid < len(arr):
                            arr[mcid] = owner
                    removed.append((pg + 1 if pg is not None else None, mcid))
                else:
                    visit(kid, kid.get("/K"), page_of_node(kid, page))
        elif isinstance(container, pikepdf.Dictionary):
            hit = removable(container, page)
            if hit is not None and owner is not None:
                child, mcid, pg = hit
                owner["/K"] = child
                if isinstance(child, pikepdf.Dictionary):
                    child["/P"] = owner
                if pg is not None:
                    arr = structure_repair._parent_array(pdf, pdf.pages[pg])
                    if arr is not None and mcid < len(arr):
                        arr[mcid] = owner
                removed.append((pg + 1 if pg is not None else None, mcid))
            else:
                visit(container, container.get("/K"), page_of_node(container, page))
        elif isinstance(container, int) and owner is not None:
            pass

    visit(st, st.get("/K"), None)

    pdf.save(args.dst)
    print(f"removed {len(removed)} span(s): {removed}")


if __name__ == "__main__":
    main()
