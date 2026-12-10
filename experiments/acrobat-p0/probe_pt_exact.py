"""Precise ParentTree linkage check: for each page, print /StructParents, ParentTree length, and whether the
entry for each span MCID resolves to the Span object itself (objgen comparison, not equality)."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main(path):
    pdf = pikepdf.open(path)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    spans = {}

    def rec(node, page):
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
            mcid = int(k["/MCID"]) if isinstance(k, pikepdf.Dictionary) else int(k)
            spans[(page, mcid)] = node
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    for page in sorted({p for p, _ in spans}):
        arr = structure_repair._parent_array(pdf, pdf.pages[page])
        sp = pdf.pages[page].obj.get("/StructParents")
        print(f"page {page+1}: StructParents={sp} parenttree_len={len(arr) if arr is not None else None}")
        for (p, mcid), node in sorted(spans.items()):
            if p != page:
                continue
            entry = arr[mcid] if arr is not None and mcid < len(arr) else None
            egen = entry.objgen if isinstance(entry, pikepdf.Dictionary) else repr(entry)
            print(f"   mc{mcid}: entry_objgen={egen} span_objgen={node.objgen} "
                  f"same={isinstance(entry, pikepdf.Dictionary) and entry.objgen == node.objgen}")


if __name__ == "__main__":
    main(sys.argv[1])
