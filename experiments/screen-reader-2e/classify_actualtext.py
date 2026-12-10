import sys
import collections

sys.path.insert(0, "scripts")
import screen_reader as sr  # noqa: E402
import logical_order  # noqa: E402
import pikepdf  # noqa: E402

pdf = pikepdf.open("guide-v2-ar.partial.pdf")
_d, _s, texts, _a = sr.read_pages(pdf)
markup = sr.rendered_markup()
dom = sr.words(sr.dom_text(markup))
units = [u for u in sr.struct_units(pdf) if u["source"] == "structure-actualtext"]
counts = collections.Counter()
for unit in units:
    raw = texts.get(unit["page"], {}).get(unit["mcid"], "")
    logical, why = logical_order.invert_verified(raw)
    words = sr.words(logical) if logical else sr.words(raw)
    contiguous = any(dom[s:s + len(words)] == words for s in range(0, len(dom) - len(words) + 1))
    ctrl = bool(__import__("ctrl_chars").violations(raw, arabic_only=True))
    counts[("roundtrip" if logical is None else "logical",
            "contiguous" if contiguous else "noncontiguous",
            "ctrl" if ctrl else "clean")] += 1
print("actualtext units", len(units), "of", len(sr.struct_units(pdf)))
for key, value in sorted(counts.items()):
    print(key, value)
