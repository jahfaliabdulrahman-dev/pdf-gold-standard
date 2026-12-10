"""Nest EVERY /ActualText Span over a plain inner Span (all pages). Measurement variant for the P0-1 fix."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main():
    src, dst = sys.argv[1], sys.argv[2]
    pdf = pikepdf.open(src)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    changed = 0

    def rec(node, page):
        nonlocal changed
        if isinstance(node, pikepdf.Array):
            for kid in node:
                rec(kid, page)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            k = node.get("/K")
            if isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
                mcid = int(k["/MCID"])
                inner = pikepdf.Dictionary(
                    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"),
                    Pg=pdf.pages[page].obj, K=k, P=node)
                inner = pdf.make_indirect(inner)
                k["/P"] = inner
                node["/K"] = inner
                arr = structure_repair._parent_array(pdf, pdf.pages[page])
                if arr is not None and mcid < len(arr):
                    arr[mcid] = inner
                changed += 1
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    pdf.save(dst)
    print(f"nested {changed} inner span(s)")


if __name__ == "__main__":
    main()
