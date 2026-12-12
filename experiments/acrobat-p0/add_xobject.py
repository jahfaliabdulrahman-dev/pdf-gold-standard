"""Add an invisible Form XObject (/Do with empty content) to a page, to test whether Acrobat's
structure-ActualText handling depends on the page having an XObject."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf


def main():
    src, dst, page_no = sys.argv[1], sys.argv[2], int(sys.argv[3])
    pdf = pikepdf.open(src)
    page = pdf.pages[page_no - 1]
    form = pikepdf.Stream(pdf, b"")
    form["/Type"] = pikepdf.Name("/XObject")
    form["/Subtype"] = pikepdf.Name("/Form")
    form["/BBox"] = pikepdf.Array([0, 0, 1, 1])
    ref = pdf.make_indirect(form)
    resources = page.obj.get("/Resources")
    if resources is None:
        resources = pikepdf.Dictionary()
        page.obj["/Resources"] = resources
    xo = resources.get("/XObject")
    if xo is None:
        xo = pikepdf.Dictionary()
        resources["/XObject"] = xo
    xo["/XTest"] = ref
    contents = page.obj.get("/Contents")
    if isinstance(contents, pikepdf.Array):
        last = contents[-1]
        last.write(last.read_bytes() + b"\nq /XTest Do Q\n")
    else:
        contents.write(contents.read_bytes() + b"\nq /XTest Do Q\n")
    pdf.save(dst)
    print("added /XTest to page", page_no)


if __name__ == "__main__":
    main()
