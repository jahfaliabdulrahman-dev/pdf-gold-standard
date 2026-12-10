import sys

sys.path.insert(0, "scripts")
import screen_reader as sr  # noqa: E402
import logical_order  # noqa: E402
import pikepdf  # noqa: E402

pdf = pikepdf.open("/tmp/sr-2d/guide-v2-ar.partial.pdf")
draw, spoken, texts, _a = sr.read_pages(pdf)
markup = sr.rendered_markup()
needles = [sr.words(text) for text in sr._furniture_texts(markup)]
for page, order in draw.items():
    text_order = [m for m in order if m in spoken.get(page, ())]
    edge = set(text_order[:3] + text_order[-2:])
    for mcid in sorted(edge):
        raw = texts.get(page, {}).get(mcid, "")
        if not raw.strip():
            continue
        guess, _ = logical_order.invert_verified(raw)
        hay = sr.words(guess if guess else raw)
        if any(hay[i:i + len(n)] == n for n in needles if n for i in range(len(hay) - len(n) + 1)):
            print("edge header", page + 1, mcid, "position", text_order.index(mcid), "of", len(text_order))
