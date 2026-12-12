import sys
import collections

sys.path.insert(0, "scripts")
import screen_reader as sr  # noqa: E402
import pikepdf  # noqa: E402


def numbers(path):
    pdf = pikepdf.open(path)
    draw, spoken, texts, _a = sr.read_pages(pdf)
    leaves = sr.struct_leaves(pdf)
    by = collections.defaultdict(list)
    for page, mcid, role in leaves:
        if page is not None:
            by[page].append((mcid, role))
    position = {page: {mcid: i for i, mcid in enumerate(order)} for page, order in draw.items()}
    text_inv, all_inv = sr.inversions(by, position, spoken)
    return draw, spoken, text_inv, all_inv


d2, s2, t2, a2 = numbers("/tmp/sr-2d/guide-v2-ar.partial.pdf")
d3, s3, t3, a3 = numbers("guide-v2-ar.partial.pdf")
print("2d text/all", len(t2), len(a2), "| 2e text/all", len(t3), len(a3))
key = lambda e: (e["page"], e["before"], e["after"])
print("all-MCID pair sets identical:", {key(e) for e in a2} == {key(e) for e in a3})
print("text pairs gone:", sorted({key(e) for e in t2} - {key(e) for e in t3}))
print("text pairs new:", sorted({key(e) for e in t3} - {key(e) for e in t2}))
print("2d drawn MCIDs", sum(len(o) for o in d2.values()), "| 2e", sum(len(o) for o in d3.values()))
print("2d text MCIDs", sum(len(s) for s in s2.values()), "| 2e", sum(len(s) for s in s3.values()))
