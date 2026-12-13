import sys

import pikepdf

path, page_no, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
pdf = pikepdf.open(path)
instrs = list(pikepdf.parse_content_stream(pdf.pages[page_no]))
for i in range(start, min(end, len(instrs))):
    ops, op = instrs[i]
    print(i, op, [str(x)[:60] for x in ops][:6])
