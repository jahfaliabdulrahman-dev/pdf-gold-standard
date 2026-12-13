#!/usr/bin/env python3
"""One-off probe: wrap the MCID of one gap word in a structure /Span with /ActualText.

Measured result (2026-12-10): PDFium, PDFKit, MuPDF, poppler and pdfminer keep reading the
U+2060 inside the word; the structure ActualText is not consulted by the text-extraction
engines. at-read sees it because it walks the tree. This is why the gate cannot use
ActualText as a substitute for fixing the text layer.

    python3 stage2_actualtext_probe.py guide-v2-ar.pdf out.pdf
"""
import sys

import pikepdf
from pikepdf import Dictionary, Name, String

src, dst = sys.argv[1], sys.argv[2]
pdf = pikepdf.open(src)
pages = list(pdf.pages)
page_index = {page.obj.objgen: i for i, page in enumerate(pages)}
MCID = 1
PAGE = 2  # zero-based: printed page 3, the word «خريطة»


def find(node, parent=None, page=None):
    if isinstance(node, pikepdf.Array):
        for child in node:
            found = find(child, parent, page)
            if found is not None:
                return found
        return None
    if isinstance(node, int):
        return (node, parent) if node == MCID and page == PAGE else None
    if not isinstance(node, pikepdf.Dictionary):
        return None
    if "/Pg" in node:
        try:
            page = page_index.get(node["/Pg"].objgen, page)
        except Exception:
            pass
    if "/MCID" in node and int(node.MCID) == MCID and page == PAGE:
        return node, parent
    if "/K" in node:
        return find(node["/K"], node, page)
    return None


def replace_k(parent, old, new):
    kids = parent["/K"]
    if isinstance(kids, pikepdf.Array):
        for index, kid in enumerate(kids):
            if kid == old:
                kids[index] = new
                return
    elif kids == old:
        parent["/K"] = new


found = find(pdf.Root.StructTreeRoot["/K"])
if found is None:
    raise SystemExit("MCID not found")
leaf, parent = found
page = pages[PAGE].obj

if isinstance(leaf, int):
    mcr = pdf.make_indirect(Dictionary(Type=Name("/MCR"), Pg=page, MCID=leaf))
    span = pdf.make_indirect(Dictionary(Type=Name("/StructElem"), S=Name("/Span"), P=parent, Pg=page,
                                        ActualText=String("خريطة الدليل"), K=mcr))
    replace_k(parent, leaf, span)
elif str(leaf.get("/Type")) == "/MCR":
    span = pdf.make_indirect(Dictionary(Type=Name("/StructElem"), S=Name("/Span"), P=parent, Pg=page,
                                        ActualText=String("خريطة الدليل"), K=leaf))
    replace_k(parent, leaf, span)
elif "/MCID" in leaf:
    mcr = pdf.make_indirect(Dictionary(Type=Name("/MCR"), Pg=leaf.get("/Pg", page), MCID=leaf.MCID))
    del leaf["/MCID"]
    span = pdf.make_indirect(Dictionary(Type=Name("/StructElem"), S=Name("/Span"), P=leaf, Pg=page,
                                        ActualText=String("خريطة الدليل"), K=mcr))
    leaf["/K"] = span
else:
    raise SystemExit("unhandled leaf")

st = pdf.Root.StructTreeRoot
if "/ParentTree" in st:
    def update_nums(nums):
        for index in range(0, len(nums), 2):
            if int(nums[index]) == MCID:
                nums[index + 1] = span
    tree = st.ParentTree
    if "/Nums" in tree:
        update_nums(tree["/Nums"])
    if "/Kids" in tree:
        for kid in tree["/Kids"]:
            if "/Nums" in kid:
                update_nums(kid["/Nums"])

pdf.save(dst)
print("saved", dst)
