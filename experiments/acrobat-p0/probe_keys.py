"""Dump the full key/value shape of every /ActualText Span (types, lengths), grouped by page."""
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

    def show(node, page, depth, chain):
        if isinstance(node, pikepdf.Array):
            for kid in node:
                show(kid, page, depth, chain)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        role = str(node.get("/S", ""))
        if "/ActualText" in node:
            keys = []
            for key in node.keys():
                val = node[key]
                if key == "/ActualText":
                    keys.append(f"{key}=str({len(str(val))})")
                elif isinstance(val, pikepdf.Dictionary):
                    keys.append(f"{key}=dict{list(val.keys())}")
                elif isinstance(val, pikepdf.Array):
                    keys.append(f"{key}=array({len(val)})")
                elif isinstance(val, pikepdf.Name):
                    keys.append(f"{key}={val}")
                else:
                    keys.append(f"{key}={type(val).__name__}")
            print(f"p{page+1:>2} role={role} chain={'/'.join(chain[-2:])} {' '.join(keys)}")
        show(node.get("/K"), page, depth + 1, chain + [role])

    show(st.get("/K"), None, 0, [])


if __name__ == "__main__":
    main(sys.argv[1])
