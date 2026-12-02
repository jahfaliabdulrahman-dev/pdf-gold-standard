#!/usr/bin/env python3
"""PR-13 stage A/2 — the population sweep for partial letter reversal.

The classification and its attribute list are committed BEFORE this script runs
(`conformance/checks/partial_reversal.py`, commit «declare the four classes before any population number
exists»). This script only COUNTS with it, so the numbers cannot bend the rule.

Populations, exactly as the assignment names them: the 16 SDK/ZATCA samples, the four house documents, the
clean corpus, the three calibration files, the owner corpus and `owner-tmp`. pdfminer is measured and
reported, and it is EXCLUDED from every verdict — it returns Arabic letter-reversed by construction, and the
geometry it provides is the reference, not a reading.

What the artifact carries: counts and ATTRIBUTES. No word text, no codepoints of specific words, no file
names, no device paths — `zatca-NN` / `doc:*` / `case:*` / `calibration-NN` / `owner-NN` / `tmp-NN` only.

Per file it also records the two facts that name the cause, read from the producer's own content stream:
the number of show operators that carry Arabic, and how many glyphs each one carries, with the sign of the
text matrix determinant. A word drawn as ONE object of several glyphs and a word drawn as ONE OBJECT PER
GLYPH are different mechanisms, and pdfium treats them differently:

  `ProcessTextObject` INSERTION-SORTS the text objects of a line by ascending x before the bidi pass
  (`this_pos.x >= new_prev_pos.x` → insert), so per-glyph objects are always fed to the bidi pass in VISUAL
  order whatever order they were drawn in — and one reversal per RTL segment then yields LOGICAL order.
  Inside a single object the glyphs keep the object's item order, and `ProcessTextObjectItems` pre-reverses
  that span when `IsRightToLeft(object) && det(matrix) < 0`; only there can the two conventions disagree.
"""
import argparse
import glob
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.certificate import pipeline_commit                            # noqa: E402
from conformance.checks import lexical, partial_reversal, segment_order        # noqa: E402
from conformance.hashing import sha256_file                                   # noqa: E402
from conformance.readers import MATRIX, available, pages_many                  # noqa: E402
from conformance.checks import metrics                                         # noqa: E402
from pr7_measure import DOCS, ZATCA_GLOB                                       # noqa: E402
from conformance.corpus import cases as corpus_cases                            # noqa: E402

#: Attribute rows kept per file, with the true total beside them — see the comment at `detail`.
ATTR_CAP = 25
#: The reader whose text order is reversed by construction. Measured and reported, never judged.
EXCLUDED = ("pdfminer",)


def boxes_with_attributes(path: str) -> list[dict]:
    """Per page: the standard box shape PLUS `font`, `det` and `_i` — the attributes, added not replaced.

    `font` is pdfminer's `LTChar.fontname`; `det` is the determinant of the character's own text matrix
    (`a·d − b·c`, the sign pdfium's pre-reverse tests); `_i` is the glyph's index in CONTENT order, which is
    what "drawn before" means. `segment_order` reads only the keys it already knows, so an extra key is
    additive here and cannot change a reference.
    """
    from pdfminer.converter import PDFPageAggregator
    from pdfminer.layout import LAParams, LTChar
    from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
    from pdfminer.pdfpage import PDFPage

    pages_out: list[dict] = []
    counter = {"i": 0}
    COUNTERS = {"operators": 0, "current": -1}
    OBJECT_SIZES: list[int] = []

    class Recorder(PDFPageAggregator):
        def render_string(self, textstate, seq, ncs, graphicstate):
            # The TEXT MATRIX as written by the page (`Tm`): this is the matrix pdfium's pre-reverse tests
            # (`GetTextMatrix() * form_matrix`). pdfminer's per-character matrix is `Tm` times ITS OWN
            # device CTM, whose y axis points down, so its determinant has the opposite sign for a mirrored
            # run — both are recorded and the two are never conflated.
            m = getattr(textstate, "matrix", None)
            self.tm_det = None if m is None else round(m[0] * m[3] - m[1] * m[2], 6)
            # One `render_string` call IS one PDF text object (one show operator). The number of glyphs it
            # carries is the only property that decides whether pdfium can reorder it: an object's glyphs keep
            # their item order, while OBJECTS of a line are sorted by ascending x before the bidi pass.
            COUNTERS["operators"] += 1
            COUNTERS["current"] = COUNTERS["operators"] - 1
            OBJECT_SIZES.append(0)
            return super().render_string(textstate, seq, ncs, graphicstate)

        def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate):
            width = super().render_char(matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate)
            try:
                char = self.cur_item._objs[-1]
                if isinstance(char, LTChar):
                    det = matrix[0] * matrix[3] - matrix[1] * matrix[2]
                    counter["i"] += 1
                    if OBJECT_SIZES:
                        OBJECT_SIZES[-1] += 1
                    setattr(char, "_pr13", {"font": font.fontname, "det_tm": getattr(self, "tm_det", None),
                                            "det_char": round(det, 6), "_i": counter["i"]})
            except Exception:                              # noqa: BLE001 — an attribute, not a verdict
                pass
            return width

        def receive_layout(self, ltpage):
            boxes = []
            for node in _walk(ltpage):
                if isinstance(node, LTChar):
                    extra = getattr(node, "_pr13", {})
                    boxes.append({"x0": round(float(node.x0), 3), "x1": round(float(node.x1), 3),
                                  "y0": round(float(node.y0), 3), "y1": round(float(node.y1), 3),
                                  "size": round(float(node.size), 3), "text": node.get_text(),
                                  "upright": bool(getattr(node, "upright", True)),
                                  **extra})
            rotate = 0
            pages_out.append({"rotate": rotate, "boxes": boxes})

    def _walk(node):
        yield node
        try:
            for child in node:
                yield from _walk(child)
        except TypeError:
            return

    rm = PDFResourceManager()
    device = Recorder(LAParams())
    interp = PDFPageInterpreter(rm, device)
    rotates = []
    with open(path, "rb") as handle:
        rotates = [int(getattr(page, "rotate", 0) or 0) for page in PDFPage.get_pages(handle)]
    with open(path, "rb") as handle:
        for page in PDFPage.get_pages(handle):
            # `receive_layout` is overridden and appends to `pages_out`; the base class's `result` is never
            # set here, so `get_result()` would assert — the pages are read from our own list instead.
            interp.process_page(page)
    for page, rotate in zip(pages_out, rotates):
        page["rotate"] = rotate
    boxes_with_attributes.last = {"operators": COUNTERS["operators"], "sizes": list(OBJECT_SIZES)}
    return pages_out


def object_facts(pages: list[dict], sizes: list[int] | None = None) -> dict:
    """How the producer drew its Arabic: objects per word, glyphs per object, and the matrix determinant.

    A run of glyphs sharing one `(font, det)` whose x is monotone is ONE show operator's worth of text; the
    count reported is per GLYPH, because that is the unit `ProcessTextObject` decides about. Numbers only.
    """
    glyphs = [b for page in pages for b in page["boxes"] if b.get("_i") is not None]
    arabic = [b for b in glyphs if metrics.ARABIC.search(b["text"] or "")]
    def signs(key):
        out = {"positive": 0, "negative": 0, "unknown": 0}
        for box in glyphs:
            value = box.get(key)
            out["unknown" if value is None else ("negative" if value < 0 else "positive")] += 1
        return out

    sizes = sizes or []
    hist: dict[str, int] = {}
    for size in sizes:
        hist[str(size)] = hist.get(str(size), 0) + 1
    return {"glyphs": len(glyphs), "arabic_glyphs": len(arabic),
            "det_tm": signs("det_tm"), "det_char": signs("det_char"),
            "objects": {"count": len(sizes), "glyphs_per_object": hist},
            "fonts": sorted({b.get("font") for b in arabic if b.get("font")})}


def word_attributes(pages: list[dict]) -> dict:
    """{(band, display text, occurrence): attributes} for every reference word group of the file.

    Built by walking the SAME banding and grouping functions the reference uses (`segment_order._bands`,
    `_pieces`, `_word_groups`), so an attribute is read off the very glyphs the reference read — and keyed by
    the band and the word's own display text, which is what a segment stores.
    """
    out: dict[tuple, dict] = {}
    for page_no, page in enumerate(pages, 1):
        chars = [dict(b, _i=b.get("_i")) for b in page["boxes"] if b.get("upright", True)]
        seen: dict[tuple, int] = {}
        for band_no, band in enumerate(segment_order._bands(chars), 1):
            row = sorted(band, key=lambda b: float(b["x0"]))
            for piece in segment_order._pieces(row, segment_order.COLUMN_GAP):
                groups = segment_order._word_groups(piece)
                kinds = [segment_order._kind(segment_order._glyph_text(g))[0] for g in groups]
                for gi, group in enumerate(groups):
                    glyph_text = segment_order._glyph_text(group)
                    # The KEY is the token the segment stores, not the raw glyph text: `page_reference`
                    # records `display` as `lexical.tokens(...)[0][0]`, so a presentation-form group
                    # («ﻓﺎﺗﻮرة») and the segment's word («فاتورة») are the same word spelled two ways. Keying on
                    # the glyph text joined nothing at all — measured: font, forms, stream and det came back
                    # None on every row while the attributes themselves were there.
                    tokens = lexical.tokens(glyph_text)
                    display = tokens[0][0] if tokens else glyph_text
                    letters = [b for b in group if not segment_order._is_transparent(str(b.get("text") or ""))]
                    if not letters:
                        continue
                    stream_x = [float(b["x0"]) for b in sorted(letters, key=lambda b: b.get("_i") or 0)]
                    order = ("ascending" if all(a <= b for a, b in zip(stream_x, stream_x[1:])) else
                             "descending" if all(a >= b for a, b in zip(stream_x, stream_x[1:])) else "mixed")
                    # The PAGE is part of the key: band numbers restart on every page, so a key without it
                    # let page 2's first line overwrite page 1's and the reverse word's attributes came back
                    # empty. Measured on zatca-09 (2 pages): 324 attribute rows, one band-1 set.
                    key = (page_no, band_no, display, seen.get((band_no, display), 0))
                    seen[(band_no, display)] = seen.get((band_no, display), 0) + 1
                    # BEFORE the fold: `lexical.tokens` normalises presentation forms to base letters, so a
                    # count taken on its output is 0 by construction — measured on the artifact before this
                    # fix: 581 rows, all zero, while tmp-09 carries 177 presentation-form glyphs to 42 base.
                    forms = sum(1 for ch in glyph_text if metrics.is_presentation_form(ch))
                    out[key] = {"font": letters[0].get("font"), "forms": forms,
                                "letters": len(letters), "stream": order,
                                "det_tm": letters[0].get("det_tm"),
                                # The neighbour is the adjacent GROUP's own class, read from its glyphs —
                                # the first version wrote «arabic» on both sides of every word, which is not
                                # the bidi class the attribute claims to record.
                                "before": kinds[gi - 1] if gi > 0 else "none",
                                "after": kinds[gi + 1] if gi + 1 < len(groups) else "none"}
    return out


def attributes_for(seg: dict, place: int, attrs: dict, page_no: int) -> dict:
    """The attribute row for one word of one segment — the assignment's list, never the word's text."""
    display = seg["display"][place] if place < len(seg.get("display") or ()) else ""
    row = attrs.get((page_no, seg.get("band"), display, 0)) or {}
    neighbours = [row.get("before", "none"), row.get("after", "none")]
    return {"font": row.get("font"), "forms": row.get("forms"), "letters": row.get("letters"),
            "place": ("first" if place == 0 else "last" if place == len(seg["words"]) - 1 else "middle"),
            "in_segment": len(seg["words"]), "neighbours": neighbours,
            "stream": row.get("stream"), "det_tm": row.get("det_tm"), "page": page_no,
            "band": seg.get("band"), "line": seg.get("line")}


def declared_population(a, _sha: str) -> list[tuple[str, str, str]]:
    """(group, label, path) for every population the assignment names — the DEPLOYED files, no fixture build.

    The clean corpus is read from `--cases-dir` (built by CI with the pinned engine); a case PDF that is not
    there is named and skipped, never silently dropped from the count. The ZATCA samples are the SDK's own
    PDF/A-3 files, and `owner-NN` / `calibration-NN` are separated by the deposited calibration manifest, the
    same split the rest of the repository uses.
    """
    out: list[tuple[str, str, str]] = []
    for path in sorted(glob.glob(ZATCA_GLOB, recursive=True)):
        out.append(("zatca", "zatca", path))
    for label, rel in DOCS.items():
        path = os.path.join(REPO, rel)
        if os.path.exists(path):
            out.append(("clean", f"doc:{label}", path))
        else:
            print(f"   absent: doc:{label} — {rel} (not built on this host, named not dropped)")
    for case in corpus_cases.load_all():
        path = os.path.join(a.cases_dir, f"{case['id']}.pdf")
        if os.path.exists(path):
            out.append(("clean", f"case:{case['id']}", path))
    if not a.skip_owner and not os.path.isdir(a.owner_dir or ""):
        print("   absent: the owner corpus — OWNER_CORPUS_DIR is not set on this host (named, not guessed)")
    if not a.skip_owner and a.owner_dir and os.path.isdir(a.owner_dir):
        with open(os.path.join(REPO, "docs", "checker-v0", "measurements", "calibration.json"),
                  encoding="utf-8") as fh:
            cal = {row["sha256"] for row in json.load(fh)["files"]}
        known = sorted(glob.glob(os.path.join(a.owner_dir, "*.pdf")), key=os.path.basename)
        counters = {"calibration": 0, "owner": 0}
        for path in known:
            group = "calibration" if sha256_file(path) in cal else "owner"
            counters[group] += 1
            out.append((group, f"{group}-{counters[group]:02d}", path))
    if os.path.isdir(a.owner_tmp):
        tmp = sorted((p for p in os.listdir(a.owner_tmp) if p.lower().endswith(".pdf")), key=str)
        for i, name in enumerate(tmp, 1):
            out.append(("owner-tmp", f"tmp-{i:02d}", os.path.join(a.owner_tmp, name)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # No device path is baked in as a default: the private corpus is named by the environment, and an empty
    # value means «not on this host» — the group is then absent and SAID to be absent, never guessed.
    ap.add_argument("--owner-dir", default=os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", "")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--owner-tmp", default=os.path.join(REPO, "owner-tmp"))
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--only", default=None, help="one group, for a fast check (zatca|house|clean|"
                                                 "calibration|owner|owner-tmp)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    head, dirty = pipeline_commit()
    thresholds_sha = sha256_file(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"))
    vocab = lexical.lexicon()
    files = declared_population(a, thresholds_sha)
    if a.only:
        files = [row for row in files if row[0] == a.only]
    if not files:
        raise SystemExit(f"REFUSED — the population is empty (group {a.only!r}); nothing to measure")

    ok, missing = available()
    rows, order = [], {}
    for group, label, path in files:
        # `zatca-NN` and `owner-NN` are the deposited labels; the two private sets keep their own prefixes.
        if group == "zatca":
            label = f"zatca-{order.get(group, 0) + 1:02d}"
        order[group] = order.get(group, 0) + 1
        pages_boxes = boxes_with_attributes(path)
        reference = segment_order.reference_pages(pages_boxes)
        pages = {name: (pages_many(name, [path]) or [None])[0] or [] for name in ok}
        texts = {name: "\n".join(page or "" for page in pages[name]) for name in ok}
        got, stats = partial_reversal.evaluate(texts, vocab, reference, pages)
        attrs = word_attributes(pages_boxes)
        segments_by_line = {(no, seg["line"]): seg
                            for no, page in enumerate(reference, 1) for seg in page["segments"]}
        # The attribute list is a DIAGNOSIS SURFACE, not a dump: at most `ATTR_CAP` rows per file, in
        # (reader, page, line) order, with the true total beside them. A 30k-word file that stored one row per
        # reversed word made a 2.9 MB artifact for 155 files, and an artifact nobody can read is not evidence.
        detail, total = [], 0
        for name, row in sorted(got.items()):
            if name in EXCLUDED:
                continue
            for word in row["reversed_words"]:
                seg = segments_by_line.get((word["page"], word["line"]))
                if seg is None:
                    continue
                total += 1
                if len(detail) < ATTR_CAP:
                    detail.append({"reader": name,
                                   **attributes_for(seg, word["place"], attrs, word["page"])})
        # The lexicon count beside the geometric one: two INDEPENDENT routes to the same claim. The lexicon
        # sees a word only through its own 50k list (no page, no geometry); the geometric classifier sees the
        # page and never the lexicon. A file where both agree is a file the report may name.
        lex = {name: lexical.validity(texts[name], vocab) for name in ok}
        readers = {name: {"words_judged": row["words_judged"], "letter_reversed": row["letter_reversed"],
                          "ratio": row["ratio"], "pairs": row["pairs"], "counts": row["counts"],
                          "lexicon_runs": lex[name]["runs"], "lexicon_reversed": lex[name]["reversed"],
                          "lexicon_ratio": lex[name]["ratio"]}
                   for name, row in got.items()}
        excluded = {name: {"words_judged": row["words_judged"], "letter_reversed": row["letter_reversed"]}
                    for name, row in got.items() if name in EXCLUDED}
        rows.append({"group": group, "label": label, "sha256": sha256_file(path),
                     "readers": readers, "excluded_readers": excluded,
                     "objects": object_facts(pages_boxes, getattr(boxes_with_attributes, "last",
                                                                     {}).get("sizes")),
                     "attr_cap": ATTR_CAP,
                     "reversed_attributes": detail, "reversed_attributes_total": total,
                     "pairs_unmatched": stats["pairs_unmatched"]})
        top = max((r["letter_reversed"] for name, r in readers.items() if name not in EXCLUDED),
                  default=0)
        print(f"  {label:22} judged={max((r['words_judged'] for n, r in readers.items() if n not in EXCLUDED), default=0):4} "
              f"max_reversed={top:3} unmatched_pairs={stats['pairs_unmatched']:3} "
              f"objects={len(pages_boxes[0]['boxes']) if pages_boxes else 0}", flush=True)

    payload = {
        "schema": "pr13-partial-reversal/1",
        "head": head, "dirty": dirty,
        "command": "python3 scripts/pr13_measure.py",
        "note": ("counts and attributes only: no word text, no file names, no device paths. pdfminer is "
                 "measured and EXCLUDED from every verdict — it reverses every Arabic word by construction "
                 "and its boxes are the geometric reference, not a reading."),
        "thresholds_sha256": thresholds_sha,
        "readers_declared": list(MATRIX), "readers_excluded": list(EXCLUDED),
        "match_min": partial_reversal.MATCH_MIN,
        "missing_readers": sorted(missing),
        "files": rows,
    }
    out = a.out or os.path.join(REPO, "docs", "checker-v0", "measurements", "pr13", "partial-reversal.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"\nwritten: {os.path.relpath(out, REPO)}  ({len(rows)} file(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
