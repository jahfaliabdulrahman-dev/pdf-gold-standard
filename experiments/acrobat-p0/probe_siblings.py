"""For each /ActualText Span: parent role, whether the Span is the parent's only /K child, and sibling count."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main(path):
    pdf = pikepdf.open(path)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    rows = []

    def find(node, page, parent, chain):
        if isinstance(node, pikepdf.Array):
            for kid in node:
                find(kid, page, parent, chain)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        role = str(node.get("/S", ""))
        if "/ActualText" in node and role == "/Span" and parent is not None:
            k = parent.get("/K")
            kids = list(k) if isinstance(k, pikepdf.Array) else [k]
            only = len(kids) == 1 and isinstance(k, pikepdf.Dictionary) and k.objgen == node.objgen
            rows.append((page, int(node["/K"]["/MCID"]) if isinstance(node["/K"], pikepdf.Dictionary) else int(node["/K"]),
                         str(parent.get("/S", "")), only, len(kids), "/".join(chain[-2:])))
        find(node.get("/K"), page, node, chain + [role])

    find(st.get("/K"), None, None, [])
    for page, mcid, prole, only, nsib, chain in sorted(rows):
        print(f"p{page+1:>2} mc{mcid:>3} parent={prole:<10} only_child={only!s:<5} siblings={nsib:<2} chain={chain}")


if __name__ == "__main__":
    main(sys.argv[1])
