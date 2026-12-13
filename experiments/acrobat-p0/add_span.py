"""Wrap one painted MCID in a new /Span /ActualText 'ZZZ', to test whether Acrobat honors structure
ActualText on that page/MCID at all.

Usage: python add_span.py IN.pdf OUT.pdf PAGE MCID
"""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main():
    src, dst, page_no, mcid = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    pdf = pikepdf.open(src)
    page_index = page_no - 1
    page = pdf.pages[page_index]
    arr = structure_repair._parent_array(pdf, page)
    if arr is None or mcid >= len(arr):
        raise SystemExit("no ParentTree entry for this MCID")
    leaf = arr[mcid]
    if not isinstance(leaf, pikepdf.Dictionary):
        raise SystemExit("ParentTree entry is not a dictionary")
    span = pikepdf.Dictionary(
        Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=page.obj,
        ActualText=pikepdf.String("ZZZ"),
        K=pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=mcid),
        P=leaf)
    span = pdf.make_indirect(span)
    k = leaf.get("/K")
    if isinstance(k, int) and k == mcid:
        leaf["/K"] = span
    else:
        raise SystemExit(f"leaf /K is not the bare MCID: {type(k).__name__} {k!r}")
    arr[mcid] = span
    pdf.save(dst)
    print(f"wrapped p{page_no} mc{mcid} in a Span/ActualText ZZZ")


if __name__ == "__main__":
    main()
