"""Witness of the 17-MCID disagreement the shared page reader closed.

The old producer decoder is frozen here verbatim from 6383d62:postprocess.py (`_page_mcid_texts`); it is
not imported from the product because the product no longer has it. Run from the repository root:

    env -u PYTHONPATH .venv/bin/python experiments/screen-reader-2e/compare_readers.py [file.pdf]
"""
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)

import pikepdf  # noqa: E402
import screen_reader as sr  # noqa: E402


def old_page_mcid_texts(pdf) -> dict:
    """6383d62: the producer's private decoder, kept as the witness of the disagreement."""
    from fix_text_layer import FontStates

    states = FontStates()
    out = {}
    for pi, page in enumerate(pdf.pages):
        texts = defaultdict(str)
        current, stack = None, [None]
        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "Tf":
                current = str(operands[0])
            elif op == "BDC":
                mcid = stack[-1]
                try:
                    if len(operands) > 1 and "/MCID" in operands[1]:
                        mcid = int(operands[1]["/MCID"])
                except Exception:
                    pass
                stack.append(mcid)
            elif op == "BMC":
                stack.append(stack[-1])
            elif op == "EMC":
                if len(stack) > 1:
                    stack.pop()
            elif op in ("Tj", "TJ"):
                mcid = stack[-1]
                if mcid is None or current is None:
                    continue
                try:
                    state = states(page.obj.Resources.Font[current])

                    def decode(value):
                        hexed = bytes(value).hex()
                        return "".join(state.old.get(int(hexed[i:i + 4], 16), "")
                                       for i in range(0, len(hexed), 4))

                    if op == "Tj":
                        texts[mcid] += decode(operands[0])
                    else:
                        texts[mcid] += "".join(decode(x) for x in operands[0]
                                               if isinstance(x, (bytes, pikepdf.String)))
                except Exception:
                    pass
        out[pi] = dict(texts)
    return out


path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "guide-v2-ar.partial.pdf")
pdf = pikepdf.open(path)
_draw, _spoken, shared, _art = sr.read_pages(pdf)
old = old_page_mcid_texts(pdf)
diffs = []
for page in shared:
    for mcid in set(shared[page]) | set(old.get(page, {})):
        gate = shared[page].get(mcid, "")
        producer = old.get(page, {}).get(mcid, "")
        if gate != producer:
            diffs.append((page + 1, mcid, gate, producer))
print("differing MCIDs:", len(diffs))
for row in diffs[:12]:
    print("p%d mc%d gate=%r old=%r" % (row[0], row[1], row[2][:40], row[3][:40]))
