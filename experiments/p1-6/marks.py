#!/usr/bin/env python3
"""P2-6 probe: where the marks sit, and what a positional reader can see.

For a target word (given as its glyph text, logical order) this prints:
  - the page and line baseline,
  - each glyph of the word in STREAM order with x/advance and whether it is a mark,
  - the JS/BDC context (the `/Span <</ActualText ...>>` owners) cropped around the word,
so the Acrobat word-boundary question is answered by data, not by a guess.

    python3 experiments/p1-6/marks.py guide-v2-ar.pdf ن خ ف ض   # a glyph-text substring, right-to-left
"""
import re
import sys

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import pikepdf  # noqa: E402
import fix_text_layer as F  # noqa: E402

MARKS = set("\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0653\u0654\u0655\u0670\u06E1")


def pages(pdf):
    for index, page in enumerate(pdf.pages, 1):
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        data = b"".join(stream.read_bytes() for stream in streams)
        yield index, page, data


def main():
    path, target = sys.argv[1], sys.argv[2]
    wanted = [ch for ch in target if ch.strip()]
    pdf = pikepdf.open(path)
    for index, page, data in pages(pdf):
        fonts = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
        states = F.FontStates()
        try:
            glyphs = F.stream_glyphs(data, fonts, states)
        except Exception as error:  # a page the writer cannot read: say so, do not shrink
            print(f"page {index}: unreadable ({error})")
            continue
        text = "".join(g[2] for g in glyphs)
        at = text.find("".join(wanted))
        if at < 0:
            at = text.find("".join(wanted)[::-1])
        if at < 0:
            continue
        print(f"== {path} page {index}: glyph text at {at}")
        glyph_index = at
        window = glyphs[max(0, glyph_index - 2):glyph_index + len(wanted) + 2]
        for order, g in enumerate(window):
            tag = "MARK" if g[2] in MARKS else "    "
            print(f"  stream[{order:3}] {g[2]!r:6} {tag} x={g[10]:9.3f} y={g[0]:9.2f} size={g[9]:5.2f}")
        # the BDC spans (ActualText) around the word, by byte position of its first show
        first = window[0][4]
        raw = data.decode("latin-1", errors="ignore")
        start = max(0, first - 900)
        crop = raw[start:first + 200]
        spans = re.findall(r"/Span\s*<<([^>]*)>>\s*BDC|/MCID\s+(\d+)|EMC", crop)
        print("  spans in the 900 bytes before the word:", len(spans))
        for tag, mcid in spans[-8:]:
            print("    ", (tag[:70] if tag else f"MCID {mcid}"))
        return
    print(f"{target!r} not found in {path}")


if __name__ == "__main__":
    main()
