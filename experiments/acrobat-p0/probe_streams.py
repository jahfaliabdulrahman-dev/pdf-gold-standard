"""Per page: content stream count, XObject /Do usage, text-operator counts in the page stream."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf


def main(path):
    pdf = pikepdf.open(path)
    for i, page in enumerate(pdf.pages):
        c = page.obj.get("/Contents")
        nstreams = len(c) if isinstance(c, pikepdf.Array) else (1 if c is not None else 0)
        dos, tjs, bts, mcids = [], 0, 0, []
        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "Do":
                dos.append(str(operands[0]))
            elif op in ("Tj", "TJ"):
                tjs += 1
            elif op == "BT":
                bts += 1
            elif op == "BDC" and len(operands) > 1 and hasattr(operands[1], "get") and "/MCID" in operands[1]:
                mcids.append(int(operands[1]["/MCID"]))
        xo = page.obj.get("/Resources", {}).get("/XObject", {})
        print(f"p{i+1:>2}: streams={nstreams} Do={dos[:6]} xobjects={len(xo)} Tj={tjs} BT={bts} mcids={len(mcids)} max={max(mcids) if mcids else '-'}")


if __name__ == "__main__":
    main(sys.argv[1])
