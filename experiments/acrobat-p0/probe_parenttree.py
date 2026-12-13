"""For each /ActualText Span, report whether the page ParentTree entry for its MCID names the Span itself,
its parent, or something else. Acrobat's duplicate reading may follow that link."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text
import structure_repair


def main(path):
    pdf = pikepdf.open(path)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    rows = []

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
        k = node.get("/K")
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            mcid = None
            if isinstance(k, int):
                mcid = int(k)
            elif isinstance(k, pikepdf.Dictionary) and "/MCID" in k:
                mcid = int(k.MCID)
            if mcid is not None:
                arr = structure_repair._parent_array(pdf, pdf.pages[page]) if page is not None else None
                entry = arr[mcid] if arr is not None and mcid < len(arr) else None
                entry_role = str(entry.get("/S", "")) if isinstance(entry, pikepdf.Dictionary) else repr(entry)
                rows.append((page, mcid, entry_role, entry is node, entry == node, entry.objgen == node.objgen))
        rec(k, page)

    rec(st.get("/K"), None)
    rows.sort()
    bad = 0
    for page, mcid, role, same_is, eq, same_obj in rows:
        flag = "SPAN" if same_obj else role
        if not same_obj:
            bad += 1
        print(f"p{page+1} mc{mcid} parenttree={flag}")
    print("entries not naming the span:", bad, "of", len(rows))


if __name__ == "__main__":
    main(sys.argv[1])
