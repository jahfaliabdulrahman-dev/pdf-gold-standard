import sys

sys.path.insert(0, "scripts")
import screen_reader as sr  # noqa: E402
import postprocess  # noqa: E402
import pikepdf  # noqa: E402

pdf = pikepdf.open("guide-v2-ar.partial.pdf")
_d, _s, texts, _a = sr.read_pages(pdf)
prod = postprocess._page_mcid_texts(pdf)
diffs = []
for page in texts:
    for mcid in set(texts[page]) | set(prod.get(page, {})):
        a = texts[page].get(mcid, "")
        b = prod.get(page, {}).get(mcid, "")
        if a != b:
            diffs.append((page + 1, mcid, a, b))
print("differing MCIDs:", len(diffs))
for row in diffs[:8]:
    print(row[0], "mc", row[1], "gate=", repr(row[2][:40]), "producer=", repr(row[3][:40]))
