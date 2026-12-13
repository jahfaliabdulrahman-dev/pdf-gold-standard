"""Point the page ParentTree entry for a span's MCID at the Span's parent, leaving the Span (with its
/ActualText) in the structure tree. Tests whether Acrobat's duplicate reading follows the ParentTree link."""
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
            mcid = int(k["/MCID"]) if isinstance(k, pikepdf.Dictionary) else int(k)
            parent = node.get("/P")
            if parent is not None and arr is not None and mcid < len(arr):
                arr[mcid] = parent
                changed += 1
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    pdf.save(dst)
    print(f"repointed {changed} ParentTree entry(ies) on page {page_no} to the Span's parent")


if __name__ == "__main__":
    main()
