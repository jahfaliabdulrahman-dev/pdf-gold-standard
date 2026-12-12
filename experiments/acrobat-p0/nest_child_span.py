"""Insert an inner /Span (no ActualText) between each /ActualText Span and its MCR, and point the ParentTree
at the inner Span. Keeps the ActualText as an ancestor (at-read still sees it) while the MCID's DIRECT owner
has no override — the condition Acrobat's extractor is hypothesized to follow."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main():
    src, dst, page_no = sys.argv[1], sys.argv[2], int(sys.argv[3])
    pdf = pikepdf.open(src)
    page = pdf.pages[page_no - 1]
    arr = structure_repair._parent_array(pdf, page)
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
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span" and page == page_no - 1:
            k = node.get("/K")
            if isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
                mcid = int(k["/MCID"])
                inner = pikepdf.Dictionary(
                    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=page_book(page),
                    K=k, P=node)
                inner = pdf.make_indirect(inner)
                k["/P"] = inner
                node["/K"] = inner
                if arr is not None and mcid < len(arr):
                    arr[mcid] = inner
                changed += 1
        rec(node.get("/K"), page)

    def page_book(page):
        return pdf.pages[page].obj

    rec(st.get("/K"), None)
    pdf.save(dst)
    print(f"nested {changed} inner span(s) on page {page_no}")


if __name__ == "__main__":
    main()
