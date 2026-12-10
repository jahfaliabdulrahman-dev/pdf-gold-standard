"""Compare each span's painted text (reversed) with its /ActualText, ignoring spaces and controls."""
import os
import sys
import unicodedata
from difflib import SequenceMatcher

sys.path.insert(0, os.getcwd())

import pikepdf

import page_text
import structure_repair


def norm(s):
    return "".join(c for c in s if not c.isspace() and unicodedata.category(c) not in ("Cf", "Cc"))


def main(path):
    pdf = pikepdf.open(path)
    texts = page_text.read_pages(pdf)[2]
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
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            k = node.get("/K")
            mcid = int(k["/MCID"]) if isinstance(k, pikepdf.Dictionary) else int(k)
            raw = texts.get(page, {}).get(mcid, "")
            actual = str(node["/ActualText"])
            a, b = norm(raw)[::-1], norm(actual)
            ratio = SequenceMatcher(None, a, b).ratio()
            rows.append((page, mcid, len(raw), len(actual), ratio, a == b))
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    for page, mcid, lr, la, ratio, eq in sorted(rows):
        print(f"p{page+1:>2} mc{mcid:>3} raw={lr:>3} actual={la:>3} ratio={ratio:.3f} eq={eq}")


if __name__ == "__main__":
    main(sys.argv[1])
