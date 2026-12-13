"""Measure whether the tag tree follows geometric reading order (top-to-bottom, right-to-left).

The existing `draw-order` gate compares the tree with the *paint* order, which Chrome writes left-to-right
for an Arabic line. That flags correct RTL reading as an inversion. This probe builds the order a reader
actually follows from each MCID's text origin: lines top-to-bottom, words right-to-left inside a line.
"""
import sys
from collections import defaultdict

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import pikepdf

import page_text
import screen_reader as sr

IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
            e * A + f * C + E, e * B + f * D + F)


def apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def positions(pdf):
    """{page: {mcid: (x, y, size)}} — the first text origin of every text-bearing MCID."""
    out = {}
    for pno, page in enumerate(pdf.pages):
        ctm, stack, tm, tstack = IDENT, [], IDENT, []
        mcs, seen, size = [], {}, 12.0
        for ops, op in pikepdf.parse_content_stream(page):
            name = str(op)
            if name == "q":
                stack.append(ctm)
            elif name == "Q":
                ctm = stack.pop() if stack else IDENT
            elif name == "cm" and len(ops) >= 6:
                ctm = mul(tuple(float(v) for v in ops[:6]), ctm)
            elif name == "BT":
                tm = IDENT
            elif name == "Tm" and len(ops) >= 6:
                tm = tuple(float(v) for v in ops[:6])
            elif name in ("Td", "TD") and len(ops) >= 2:
                tm = mul((1, 0, 0, 1, float(ops[0]), float(ops[1])), tm)
            elif name == "T*":
                tm = mul((1, 0, 0, 1, 0, -12), tm)
            elif name == "Tf" and len(ops) >= 2:
                size = abs(float(ops[1]))
            elif name in ("BMC", "BDC"):
                mcid = None
                if name == "BDC" and ops:
                    props = ops[-1]
                    if isinstance(props, pikepdf.Dictionary) and "/MCID" in props:
                        mcid = int(props.MCID)
                mcs.append(mcid)
            elif name == "EMC":
                if mcs:
                    mcs.pop()
            elif name in ("Tj", "TJ", "'", '"'):
                current = next((m for m in reversed(mcs) if m is not None), None)
                if current is not None and current not in seen:
                    x, y = apply(ctm, *apply(tm, 0.0, 0.0))
                    seen[current] = (x, y, size)
        out[pno] = seen
    return out


def reading_order(items):
    """[(mcid, x, y, size)] sorted top-to-bottom, and right-to-left within a line."""
    items = sorted(items, key=lambda item: (-item[2], -item[1]))
    lines, current, last_y = [], [], None
    for item in items:
        tol = max(2.0, item[3] * 0.6)
        if last_y is not None and abs(item[2] - last_y) > tol:
            lines.append(current)
            current = []
        current.append(item)
        last_y = item[2]
    if current:
        lines.append(current)
    order = []
    for line in lines:
        line.sort(key=lambda item: -item[1])
        order.extend(item[0] for item in line)
    return order


if __name__ == "__main__":
    pdf = pikepdf.open(sys.argv[1])
    pos = positions(pdf)
    _draw, spoken, _texts, _art = page_text.read_pages(pdf)
    leaves = sr.struct_leaves(pdf)
    tree = defaultdict(list)
    for page, mcid, role in leaves:
        if page is not None and mcid in spoken.get(page, ()):
            tree[page].append(mcid)

    total = 0
    for page in sorted(tree):
        geo = reading_order([(m, *pos[page][m]) for m in tree[page] if m in pos[page]])
        missing = [m for m in tree[page] if m not in pos[page]]
        if missing:
            print("page", page + 1, "missing positions", missing)
        idx = {m: i for i, m in enumerate(geo)}
        inv = [(a, b) for a, b in zip(tree[page], tree[page][1:])
               if a in idx and b in idx and idx[a] > idx[b]]
        total += len(inv)
        if inv:
            print("page", page + 1, "tree-vs-reading inversions", len(inv), inv[:10])
    print("total inversions", total)
