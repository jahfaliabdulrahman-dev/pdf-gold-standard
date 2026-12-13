"""Print structure ActualText per page after a mutation, and count repeated sentinels in Acrobat's string."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main(path):
    pdf = pikepdf.open(path)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    out = []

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
        if "/ActualText" in node:
            out.append((page, str(node["/ActualText"])[:30]))
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    for page, text in sorted(out, key=lambda x: (x[0] if x[0] is not None else -1)):
        print(f"p{page+1 if page is not None else '?'} {text!r}")
    words = json.load(open(sys.argv[2]))["2"]
    joined = "".join(words)
    print("SENTINEL occurrences:", joined.count("ZZZSENTINEL") + joined.count("LENITNESZZZ"))


if __name__ == "__main__":
    main(sys.argv[1])
