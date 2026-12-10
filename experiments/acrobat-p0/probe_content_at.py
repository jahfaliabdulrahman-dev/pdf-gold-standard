"""Count content-stream /ActualText and /ReversedChars per page, with the ActualText values."""
import os
import re
import sys

sys.path.insert(0, os.getcwd())

import pikepdf


def data_of(page):
    c = page.obj.get("/Contents")
    if c is None:
        return b""
    if isinstance(c, pikepdf.Array):
        return b"\n".join(x.read_bytes() for x in c)
    return c.read_bytes()


def main(path):
    pdf = pikepdf.open(path)
    for i, page in enumerate(pdf.pages):
        data = data_of(page)
        ats = re.findall(rb"/ActualText\s*(<[^>]*>|\([^)]*\))", data)
        print(f"p{i+1}: ActualText={len(ats)} ReversedChars={data.count(b'/ReversedChars')} "
              f"values={[a[:40] for a in ats[:4]]}")


if __name__ == "__main__":
    main(sys.argv[1])
