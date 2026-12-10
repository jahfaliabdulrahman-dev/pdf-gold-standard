"""Who shares the nav annotations? PyMuPDF save(garbage=3) deduplicates identical link dicts.

Builds the same two-page fixture four ways and reports how many annotation objects are shared
between the two pages. Run with the project venv (PyMuPDF/fitz).
"""
import os
import sys
import tempfile

import fitz  # noqa: F401
import pikepdf


def shared_count(path):
    pdf = pikepdf.open(path)
    seen = {}
    for pi, page in enumerate(pdf.pages):
        for a in page.obj.get("/Annots", []):
            seen.setdefault(a.objgen, []).append(pi + 1)
    return sum(1 for pages in seen.values() if len(pages) > 1), len(seen)


def build(path, garbage, set_p):
    doc = fitz.open()
    for _ in range(2):
        doc.new_page(width=300, height=400)
    for i in range(2):
        doc[i].insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(10, 10, 60, 40), "page": 0})
        doc[i].insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(70, 10, 120, 40), "page": 1})
    if set_p:
        for i in range(2):
            for annot in doc[i].annots() or []:
                doc.xref_set_key(annot.xref, "P", "%d 0 R" % doc[i].xref)
    doc.save(path, deflate=True, garbage=garbage)
    doc.close()


def main():
    out = tempfile.mkdtemp(prefix="annot-dedup-")
    for name, garbage, set_p in (("garbage3", 3, False), ("garbage2", 2, False), ("garbage3-p", 3, True)):
        path = os.path.join(out, name + ".pdf")
        build(path, garbage, set_p)
        shared, total = shared_count(path)
        print(f"{name}: {total} annot objects, {shared} shared between pages")
        pdf = pikepdf.open(path)
        for pi, page in enumerate(pdf.pages):
            ann = page.obj.get("/Annots", [])
            print(f"   p{pi+1}: {len(ann)} annots, /P set: {[('/P' in a) for a in ann]}")
    print("fixtures:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
