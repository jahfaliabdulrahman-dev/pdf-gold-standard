import sys

import pikepdf

path, want = sys.argv[1], int(sys.argv[2])
pdf = pikepdf.open(path)
for pno, page in enumerate(pdf.pages):
    instrs = list(pikepdf.parse_content_stream(page))
    for i, (ops, op) in enumerate(instrs):
        if str(op) != "BDC":
            continue
        props = ops[-1] if ops else None
        if not isinstance(props, pikepdf.Dictionary) or "/MCID" not in props:
            continue
        if int(props.MCID) != want:
            continue
        print("page", pno + 1, "start", i)
        for j in range(i, min(i + 35, len(instrs))):
            oo, o2 = instrs[j]
            print(j, o2, [str(x)[:60] for x in oo][:6])
            if str(o2) == "EMC":
                break
