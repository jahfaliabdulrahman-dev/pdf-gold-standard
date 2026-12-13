import sys

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import fitz
import pikepdf

import logical_order
import page_text
import screen_reader as sr

pdf = pikepdf.open(sys.argv[1])
doc = fitz.open(sys.argv[1])
draw, spoken, texts, _art = page_text.read_pages(pdf)
leaves = sr.struct_leaves(pdf)
from collections import defaultdict

by_page = defaultdict(list)
for page, mcid, role in leaves:
    if page is not None:
        by_page[page].append(mcid)
position = {page: {m: i for i, m in enumerate(order)} for page, order in draw.items()}


def anchor(page, mcid):
    raw = texts.get(page, {}).get(mcid, "")
    if not raw.strip():
        return None
    logical, _why = logical_order.invert_verified(raw)
    for candidate in (logical, raw):
        if not candidate:
            continue
        for token in candidate.split():
            token = token.strip("()[]{}،.:;·")
            if len(token) < 2 or token.startswith("PDF") is False and not any(c.isalpha() for c in token):
                continue
            hits = doc[page].search_for(token)
            if hits:
                return hits[0].x0, hits[0].y0, token
    return None


rows = []
for page, seq in by_page.items():
    seq = [m for m in seq if m in spoken.get(page, ())]
    for a, b in zip(seq, seq[1:]):
        pa, pb = position[page].get(a), position[page].get(b)
        if pa is None or pb is None or pa <= pb:
            continue
        aa, bb = anchor(page, a), anchor(page, b)
        rows.append((page + 1, a, b, aa, bb))
print("inversions", len(rows))
rtl = ltr = unknown = vertical = 0
for page, a, b, aa, bb in rows:
    if not aa or not bb:
        unknown += 1
        print("?", page, a, b, aa, bb)
    elif abs(aa[1] - bb[1]) > 2:
        vertical += 1
        print("VERT", page, a, b, aa, bb)
    elif aa[0] > bb[0]:
        rtl += 1
    else:
        ltr += 1
        print("LTR", page, a, b, aa, bb)
print("rtl(before right of after)", rtl, "ltr", ltr, "vertical", vertical, "unknown", unknown)
