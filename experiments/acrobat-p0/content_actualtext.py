"""Wrap one MCID's painted content in a content-level /Span /ActualText, or remove such a wrapper.

Usage:
  python content_actualtext.py IN.pdf OUT.pdf PAGE MCID "TEXT"
"""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def actual_text_from(pdf, page_no, mcid):
    page_of = structure_repair.page_index(pdf)
    found = None

    def rec(node, page):
        nonlocal found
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
            m = int(k["/MCID"]) if isinstance(k, pikepdf.Dictionary) else int(k)
            if page == page_no - 1 and m == mcid:
                found = str(node["/ActualText"])
        rec(node.get("/K"), page)

    rec(pdf.Root["/StructTreeRoot"].get("/K"), None)
    return found


def main():
    src, dst, page_no, mcid = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    text = sys.argv[5]
    pdf = pikepdf.open(src)
    if text == "@" and len(sys.argv) > 6:
        text = actual_text_from(pikepdf.open(sys.argv[6]), page_no, mcid)
        if text is None:
            raise SystemExit("no structure /ActualText for that MCID in the source")
    page = pdf.pages[page_no - 1]
    instructions = list(pikepdf.parse_content_stream(page))
    out = []
    depth = 0
    inside = False
    inserted = 0
    for operands, operator in instructions:
        op = str(operator)
        if op in ("BDC", "BMC"):
            is_target = False
            if op == "BDC" and len(operands) > 1 and hasattr(operands[1], "get"):
                if "/MCID" in operands[1] and int(operands[1]["/MCID"]) == mcid:
                    is_target = True
            out.append((operands, operator))
            if is_target:
                inside = True
                depth = 1
                out.append(([pikepdf.Name("/Span"), pikepdf.Dictionary(ActualText=pikepdf.String(text))],
                            pikepdf.Operator("BDC")))
                inserted += 1
            elif inside:
                depth += 1
        elif op == "EMC":
            if inside:
                depth -= 1
                if depth == 0:
                    out.append(([], pikepdf.Operator("EMC")))
                    inside = False
            out.append((operands, operator))
        else:
            out.append((operands, operator))
    data = pikepdf.unparse_content_stream(out)
    contents = page.obj.get("/Contents")
    if isinstance(contents, pikepdf.Array):
        contents[0].write(data)
        for extra in contents[1:]:
            extra.write(b"")
    else:
        contents.write(data)
    pdf.save(dst)
    print(f"inserted {inserted} content ActualText wrapper(s) on page {page_no} mc{mcid}")


if __name__ == "__main__":
    main()
