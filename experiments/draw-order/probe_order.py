import sys

import pikepdf

pdf = pikepdf.open(sys.argv[1])
page = pdf.pages[int(sys.argv[2])]
instrs = list(pikepdf.parse_content_stream(page))


def blocks_of(instructions):
    blocks, depth, start, mcid = [], 0, None, None
    for i, (ops, operator) in enumerate(instructions):
        op = str(operator)
        if op in ("BMC", "BDC"):
            if depth == 0:
                start = i
                mcid = None
                if op == "BDC" and ops:
                    props = ops[-1]
                    try:
                        if isinstance(props, pikepdf.Dictionary) and "/MCID" in props:
                            mcid = int(props.MCID)
                    except Exception:
                        mcid = None
            depth += 1
        elif op == "EMC":
            depth = max(0, depth - 1)
            if depth == 0 and start is not None:
                blocks.append((start, i, mcid))
                start, mcid = None, None
    return blocks


blocks = blocks_of(instrs)
for index, (start, end, mcid) in enumerate(blocks):
    print(index, "start", start, "end", end, "mcid", mcid)
