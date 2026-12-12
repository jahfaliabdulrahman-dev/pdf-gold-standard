import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)
import logical_order  # noqa: E402
import page_text  # noqa: E402
import pikepdf  # noqa: E402
import screen_reader as sr  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/sr-2d/guide-v2-ar.partial.pdf"
pdf = pikepdf.open(path)
draw, spoken, texts, _a = sr.read_pages(pdf)
markup = sr.rendered_markup()
needles = [sr.words(text) for text in sr._furniture_texts(markup)]
edges = page_text.edge_mcids(draw, spoken)
for page, edge in edges.items():
    text_order = [m for m in draw[page] if m in spoken.get(page, ())]
    for mcid in sorted(edge):
        raw = texts.get(page, {}).get(mcid, "")
        if not raw.strip():
            continue
        guess, _ = logical_order.invert_verified(raw)
        hay = sr.words(guess if guess else raw)
        if any(hay[i:i + len(n)] == n for n in needles if n for i in range(len(hay) - len(n) + 1)):
            print("edge header", page + 1, mcid, "position", text_order.index(mcid), "of", len(text_order))
