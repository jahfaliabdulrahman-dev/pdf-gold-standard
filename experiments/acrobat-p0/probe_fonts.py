"""Per span MCID: fonts used inside it, and whether each font has /ToUnicode and /Encoding."""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.getcwd())

import pikepdf

import structure_repair


def main(path):
    pdf = pikepdf.open(path)
    page_of = structure_repair.page_index(pdf)
    st = pdf.Root["/StructTreeRoot"]
    wanted = defaultdict(set)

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
            wanted[page].add(mcid)
        rec(node.get("/K"), page)

    rec(st.get("/K"), None)
    for page, mcids in sorted(wanted.items()):
        fonts = defaultdict(set)
        current = None
        stack = []
        for operands, operator in pikepdf.parse_content_stream(pdf.pages[page]):
            op = str(operator)
            if op == "BDC":
                entry = stack[-1] if stack else None
                mcid = None
                if len(operands) > 1 and hasattr(operands[1], "get") and "/MCID" in operands[1]:
                    mcid = int(operands[1]["/MCID"])
                stack.append(mcid if mcid is not None else (entry if entry is not None else None))
            elif op == "BMC":
                stack.append(stack[-1] if stack else None)
            elif op == "EMC":
                if len(stack) > 1:
                    stack.pop()
            elif op == "Tf":
                current = str(operands[0])
            elif op in ("Tj", "TJ"):
                m = stack[-1] if stack else None
                if m in mcids and current:
                    fonts[m].add(current)
        print(f"page {page+1}:")
        for mcid in sorted(fonts):
            for name in sorted(fonts[mcid]):
                font = pdf.pages[page].obj.Resources.Font[name]
                print(f"   mc{mcid} font={name} base={font.get('/BaseFont')} "
                      f"ToUnicode={'/ToUnicode' in font} subtype={font.get('/Subtype')} "
                      f"encoding={font.get('/Encoding')}")


if __name__ == "__main__":
    main(sys.argv[1])
