"""Match each non-contiguous at-read block to a DOM window by CHARACTER multiset (order-free).

The PDF block is painted in visual order and may merge words at line boundaries; the DOM window holds the
same characters in reading order. A unique character-multiset match gives the ActualText: the DOM window's
own text, whitespace collapsed. Read-only.

    env -u PYTHONPATH .venv/bin/python experiments/screen-reader-2e/actualtext_multiset.py \
        /tmp/sr-2d/guide-v2-ar.partial.pdf   # the 2d build: the 54-block population
"""
import sys
import unicodedata
from collections import Counter

import pikepdf

sys.path.insert(0, "scripts")
import logical_order  # noqa: E402
import screen_reader as sr  # noqa: E402

DROP = str.maketrans("", "", " \t\n\r\u00a0\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\ufeff")


def key(text):
    """Letters, digits and marks only: punctuation is layout, and the DOM word join drops it anyway."""
    return Counter("".join(sr.words(unicodedata.normalize("NFC", text))))


def main(path):
    pdf = pikepdf.open(path)
    markup = sr.rendered_markup()
    dom_text = sr.dom_text(markup)
    dom_words = sr.words(dom_text)
    spans = [m.span() for m in sr.WORD_RUN.finditer(unicodedata.normalize("NFC", dom_text))]
    assert len(spans) == len(dom_words)
    draw, spoken, texts, _a = sr.read_pages(pdf)
    units = sr.struct_units(pdf)
    blocks, _bad, _controls = sr.blocks_from_units(units, texts)
    bad = [b for b in blocks if not sr._contiguous(b["words"], dom_words)]
    fixed, ambiguous, none = [], [], []
    for block in bad:
        page, mcid = block["page"], block["mcid"]
        raw = texts.get(page, {}).get(mcid, "")
        logical, _why = logical_order.invert_verified(raw)
        target = key(logical if logical else "".join(block["words"]))
        if not target:
            continue
        hits = []
        lo = max(1, len(block["words"]) - 2)
        for i in range(len(dom_words)):
            for j in range(i + lo, min(len(dom_words), i + len(block["words"]) + 10) + 1):
                if key("".join(dom_words[i:j])) == target:
                    hits.append((i, j))
        if len(hits) == 1:
            i, j = hits[0]
            text = dom_text[spans[i][0]:spans[j - 1][1]]
            fixed.append({"page": page + 1, "mcid": mcid, "words": len(block["words"]),
                          "dom_span": j - i, "text": " ".join(text.split())[:100]})
        elif hits:
            ambiguous.append({"page": page + 1, "mcid": mcid, "hits": hits[:5]})
        else:
            none.append({"page": page + 1, "mcid": mcid, "words": block["words"][:8],
                         "raw": raw[:60]})
    print(f"non-contiguous {len(bad)} · unique {len(fixed)} · ambiguous {len(ambiguous)} · none {len(none)}")
    for row in fixed[:8]:
        print("OK  ", row)
    for row in ambiguous[:4]:
        print("AMB ", row)
    for row in none[:8]:
        print("NONE", row)


if __name__ == "__main__":
    main(sys.argv[1])
