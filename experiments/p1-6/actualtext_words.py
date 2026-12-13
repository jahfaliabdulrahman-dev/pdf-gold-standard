#!/usr/bin/env python3
"""P2-6 / (د2) — content-level `/Span <</ActualText>>` around each vocalised word. An EXPERIMENT.

**REJECTED BY MEASUREMENT (2026-12-11) — KEEP AS A NEGATIVE PROBE; DO NOT CALL IT FROM THE PRODUCT.** It reads
the words whole in Acrobat (89/96 in the report, 6 in the guide) but breaks the same words in PDFium, MuPDF and
poppler: ActualText is written in reading order while the line is drawn in visual order, so those engines
reverse the line after the substitution and the replacement word itself flips (PDFium repeats it too). The
measurement and the source of each example are in `reports/p2-6-vocalised-2026-12-11/REPORT.md` §7; the
declared limit is in `docs/layers/CONTRACT.md` (L2), and `scripts/acrobat_gate.py` pins the counter.

ISO 32000-1 §14.9.4 gives ActualText two homes: a structure element's dictionary, or "a property list
attached to the marked-content sequence with a Span tag". This script uses the second one — the mechanism
of the spec's own EXAMPLE ("Druk-" read as "Drucker") — nested inside the sequence that already carries
the MCID, with no MCID of its own (Tagged PDF Best Practice Guide §5.5.3, Example A).

ONE span per WORD, not per show: the BDC opens before the word's first glyph and the EMC closes after its
last, so every show between them stays inside one sequence. A span per show repeats the word once per Tj
(the P0 failure mode, and the first draft's measured mistake: 18/96 words read whole, 2 words lost on the
guide's basmala page).

No position changes: a show that carries a whole word is wrapped in place; a show that carries part of a
word is CUT at the word's edge (the same CIDs in the same order as consecutive `Tj`s — the writer's own
`single` rewrite), so every glyph keeps its advance and its place. A marked-content sequence draws nothing.

    python3 experiments/p1-6/actualtext_words.py report.pdf /tmp/report-d2.pdf report_spec
"""
import re
import sys
import unicodedata

sys.path.insert(0, "scripts")
sys.path.insert(0, ".")
import pikepdf  # noqa: E402
import spec_loader  # noqa: E402
import text_contract  # noqa: E402
import fix_text_layer as F  # noqa: E402


def has_mark(word):
    return any(unicodedata.category(ch).startswith("M") for ch in word)


def spans_for_page(data, fonts):
    """The page's shows: byte range `<...> Tj` and the glyph indices it carries (field 4 = first digit)."""
    glyphs = F.stream_glyphs(data, fonts, F.FontStates())
    by_show = {}
    for index, g in enumerate(glyphs):
        by_show.setdefault(g[4], []).append(index)
    shows = {}
    for first_digit, indices in by_show.items():
        gt = data.find(b">", first_digit)               # the show's closing bracket
        hexdigits = re.sub(r"\s+", "", data[first_digit:gt].decode())
        shows[first_digit] = {"hex": hexdigits, "indices": indices,
                              "start": first_digit - 1, "after_tj": glyphs[indices[0]][7]}
    return glyphs, shows


def main():
    source, destination, spec = sys.argv[1], sys.argv[2], sys.argv[3]
    NS = spec_loader.load(spec)
    dom = text_contract.words(text_contract.dom_text(open(NS.SOURCE_HTML, encoding="utf-8").read()))
    wanted = sorted({w for w in dom if has_mark(w)}, key=len, reverse=True)

    pdf = pikepdf.open(source)
    edited = {}
    hit_words = []
    for page_no, page in enumerate(pdf.pages):
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        data = b"".join(s.read_bytes() for s in streams)
        fonts = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
        glyphs, shows = spans_for_page(data, fonts)
        lines = {}
        for index, g in enumerate(glyphs):
            lines.setdefault(g[0], []).append(index)
        word_ranges = []
        for y in sorted(lines):
            indices = lines[y]
            logical = indices[::-1]
            text = "".join(glyphs[i][2] for i in logical)
            taken = []
            candidates = []
            for word in wanted:
                at = text.find(word)
                while at >= 0:
                    candidates.append((at, at + len(word), word))
                    at = text.find(word, at + 1)
            for at, end, word in sorted(candidates, key=lambda c: (-(c[1] - c[0]), c[0])):
                if any(not (end <= s or at >= e) for s, e in taken):
                    continue
                stream_indices = sorted(logical[at:end])
                if stream_indices != list(range(stream_indices[0], stream_indices[-1] + 1)):
                    print(f"  page {page_no + 1}: {word!r} glyphs are not contiguous; skipped")
                    continue
                taken.append((at, end))
                word_ranges.append((stream_indices[0], stream_indices[-1], word))
        if not word_ranges:
            continue
        hit_words.extend(word for _, _, word in word_ranges)
        show_edits = []
        for start, info in shows.items():
            indices = info["indices"]
            base = indices[0]
            cids = [info["hex"][i:i + 4] for i in range(0, len(info["hex"]), 4)]
            occupied = []
            for first, last, word in word_ranges:
                lo = max(first, base) - base
                hi = min(last, indices[-1]) - base
                if lo <= hi:
                    occupied.append((lo, hi, first, last, word))
            occupied.sort()
            segments = []
            cursor = 0
            for lo, hi, first, last, word in occupied:
                if lo > cursor:
                    segments.append((cursor, lo, None, None, None))
                segments.append((lo, hi + 1, first, last, word))
                cursor = hi + 1
            if cursor < len(cids):
                segments.append((cursor, len(cids), None, None, None))
            if all(word is None for *_, word in segments):
                continue
            rebuilt = []
            for lo, hi, first, last, word in segments:
                hexpart = "".join(cids[lo:hi])
                if word is None:
                    rebuilt.append(f"<{hexpart}> Tj")
                    continue
                piece = f"<{hexpart}> Tj"
                if base + lo == first:          # the word's first glyph: open its one span here
                    encoded = "FEFF" + "".join(f"{ord(c):04X}" for c in word)
                    piece = f"/Span << /ActualText <{encoded}> >> BDC {piece}"
                if base + hi - 1 == last:       # the word's last glyph: close it here
                    piece = piece + " EMC"
                rebuilt.append(piece)
            show_edits.append((info["start"], info["after_tj"], "\n".join(rebuilt)))
        for start, end, replacement in sorted(show_edits, reverse=True):
            data = data[:start] + replacement.encode() + data[end:]
        edited[page_no] = data
    for page_no, data in edited.items():
        page = pdf.pages[page_no]
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        if len(streams) != 1:
            raise SystemExit(f"page {page_no + 1}: {len(streams)} content streams, the experiment edits one")
        streams[0].write(data)
    pdf.save(destination)
    print(f"{source} -> {destination}: {len(hit_words)} word(s) wrapped "
          f"({len(set(hit_words))} distinct), {len(edited)} page(s) edited")


if __name__ == "__main__":
    main()
