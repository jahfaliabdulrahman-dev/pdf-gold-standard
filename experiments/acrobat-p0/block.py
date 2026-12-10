"""Print the first/last bytes of the marked-content block for a given page/MCID, in two PDFs."""
import os
import sys

sys.path.insert(0, os.getcwd())

import pikepdf


def block_text(path, page_no, mcid):
    pdf = pikepdf.open(path)
    page = pdf.pages[page_no - 1]
    data = page.obj.Contents.read_bytes() if not isinstance(page.obj.Contents, pikepdf.Array) else \
        b"".join(c.read_bytes() for c in page.obj.Contents)
    # find 'BDC' whose property dict carries /MCID N, then matching EMC by brute scan of BDC/BMC/EMC
    import re
    positions = []
    for m in re.finditer(rb'/(\w+)\s*(<<.*?>>)\s*BDC', data, re.S):
        if re.search(rb'/MCID\s+%d\b' % mcid, m.group(2)):
            positions.append(m.start())
    if not positions:
        return None
    start = positions[0]
    depth = 0
    i = start
    while i < len(data):
        m = re.compile(rb'/(\w+)\s*(?:<<.*?>>)?\s*(BDC|BMC)|EMC', re.S).search(data, i)
        if not m:
            break
        if m.group(0) == b'EMC':
            depth -= 1
            if depth == 0:
                return data[start:m.end()]
        else:
            depth += 1
        i = m.end()
    return data[start:]


def main():
    path, page_no, mcid = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    blk = block_text(path, page_no, mcid)
    if blk is None:
        print("not found")
        return
    print(f"len={len(blk)}")
    print("HEAD:", blk[:600].decode("latin-1"))
    print("TAIL:", blk[-400:].decode("latin-1"))


if __name__ == "__main__":
    main()
