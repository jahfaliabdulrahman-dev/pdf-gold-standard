#!/usr/bin/env python3
"""PR-10 diagnosis — the three “unreturned” positions measured by boxes, and the proposed rule's verdict.

THE PROPOSED RULE (declared here, in the first commit, BEFORE it was measured — it is measurement code and is
never imported by the checker):

  MERGED-SEGMENT POSITION. A reader line whose words do not match any reference segment is a candidate only
  when its word multiset equals the union of TWO ADJACENT segments on the SAME band. The reference order of
  the merged line is the RIGHT segment's words followed by the LEFT segment's (the page is read right to left),
  and the line is a position only when it is EXACTLY `merged[::-1]`. Two segments only; a band with three or
  more is out of scope and returns nothing. A line that already matches a segment is not a candidate.

THE MEASURED VERDICT (this script asserts it; the README carries the boxes):
  · report / report-print page 8: the band has NO gutter. The widest word-group gap is 2.654 pt and the rule's
    own per-gap threshold is `COLUMN_GAP (1.0 em) × the taller of the boundary glyphs` = 11.197 pt at the
    band's 11.197 pt boundary type. The two “segments” are the two Arabic runs around the Latin word `pdf.js`;
    each pdf.js run already matches its segment as an exact reverse. The rule has no candidate.
  · najd page 8: the line carrying «٣٩» IS judged (the segment is ['البوابه','فحصا'], the run is its exact
    reverse). The line that is actually unjudged is `عند PDF/A-3b مخالفة في`. Its retired 2-word key
    ['عند','مخالفه'] IS an exact reverse at the TOKENIZER level — the tokenizer drops «في» and the Latin — but
    it is a LINE key, not a RUN: the shipped rule judges runs, and this line has no run of >= 2 words because
    the Latin word ends it. On the FULL whitespace sequence (including «في») the reader is a run swap, not a
    reverse; the UBA cross-check shows it is the paragraph-level-0 rendering of the same glyphs.
  · The band 10 has TWO other reference segments (x0 334.411 and 479.363, y0 442.02), but their union is
    SEVEN words while the line's retired key is TWO — the rule has no candidate for the size reason, not for
    an absence of segments. The LEFT cut (the card, x0 84.141–190.095) has no reference segment.
  · Therefore the rule fires on none of the three targets and is NOT shipped. The checker and its threshold
    are unchanged: the gate REFUSES if `segment_order.py` differs from the pinned base commit `d512920`.

WHY THE PRIVATE HELPERS ARE READ (declared): the gate rebuilds the exact bands, cuts and word groups with
`_bands`/`_pieces`/`_word_groups`/`_glyph_text`/`_kind`/`_edge`/`_last_letter`/`_size`/`_same_multiset` — the
same definitions the shipped rule uses. A re-implementation would be a second definition; the base-commit
refusal runs BEFORE any measurement. The gate refuses a rotated page (the reference is silent there).

The UBA cross-check uses python-bidi (LGPL-3.0-or-later; the wrapped Rust `unicode-bidi` crate is MIT/Apache) —
the same algorithm as UAX #9 — instead of a hand-built swap classifier. It is the `diagnosis` extra and a
requirements.txt line, so CI installs it and the test runs instead of skipping.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from conformance.certificate import pipeline_commit                            # noqa: E402
from conformance.checks import lexical, segment_order                       # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate          # noqa: E402
from retired_segment_order import majority_rule                             # noqa: E402

#: The base commit the PR is measured against; the rule hash is read from IT, not from a literal alone.
BASE = "d512920"
#: The recorded digest of that base's rule file (the gate refuses before measuring if it moved).
RULE_SHA256 = "87f71f4436476d668b7c1a48916ff9e65f57fbf61051c5f51abd0b64d2f886f8"
SEGMENT_ORDER_MIN = 2
#: The gate's own denominator. A check that disappears must fail this line, not silently shrink the gate.
EXPECTED_CHECKS = 32
DOCS = {"report": "report.pdf", "print": "report-print.pdf", "najd": "najd.pdf"}
READER = "pdfjs"
READERS = ("pdfjs", "pdfkit", "pdfium", "mupdf", "poppler", "pdfminer")


def _path(name: str) -> str:
    path = os.path.join(REPO, DOCS[name])
    if not os.path.exists(path):
        raise SystemExit(f"REFUSED — {DOCS[name]} is missing; build it first (see README §commands).")
    return path


def base_hash() -> str:
    """The rule file at the PINNED base commit — the anchor the gate compares to, not a pasted constant."""
    got = subprocess.run(["git", "-C", REPO, "show", f"{BASE}:conformance/checks/segment_order.py"],
                         capture_output=True)
    if got.returncode != 0:
        raise SystemExit(f"REFUSED — base {BASE} is not in this clone; fetch the history first")
    return hashlib.sha256(got.stdout).hexdigest()


def _require_upright(pages: list[dict], page: int, name: str) -> None:
    """Refuse a rotated page: the reference is silent there, so a band index would be a second frame."""
    if int(pages[page - 1].get("rotate") or 0):
        raise SystemExit(f"REFUSED — {name} page {page} is rotated; the reference is silent")


def _chosen_band(pages: list[dict], page: int, band: int) -> list[dict]:
    chars = [b for b in pages[page - 1]["boxes"] if b.get("upright", True)]
    for number, candidate in enumerate(segment_order._bands(chars), 1):
        if number == band:
            return candidate
    raise SystemExit(f"band {band} not found on page {page}")


def band_groups(pages: list[dict], page: int, band: int) -> list[dict]:
    """[{text, logical, x0, x1, edge, size, first_size, edge_size, y0, kind, cut}] for one visual band.

    `edge` is the rule's own anchor (`_edge`, the last letter's x1 — never max x1); `first_size`/`edge_size`
    are the sizes of the FIRST glyph and the last LETTER — the two values `_pieces` uses at a boundary; `size`
    is the group's tallest glyph; `logical` reverses the Latin group's glyph text (pdfminer returns it in
    visual order); `cut` is the `_pieces` piece index (0 = the leftmost piece). The caller reads the pages ONCE
    (`isolate.boxes`) and reuses them: a second read is the “second frame” this function refuses.
    """
    chosen = _chosen_band(pages, page, band)
    out = []
    for cut_no, piece in enumerate(segment_order._pieces(
            sorted(chosen, key=lambda b: float(b["x0"])), segment_order.COLUMN_GAP)):
        for group in segment_order._word_groups(piece):
            text = segment_order._glyph_text(group)
            kind = segment_order._kind(text)[0]
            out.append({"text": text,
                        "logical": text[::-1] if kind in ("latin", "digit") else text,
                        "x0": round(min(float(b["x0"]) for b in group), 3),
                        "x1": round(max(float(b["x1"]) for b in group), 3),
                        "edge": round(segment_order._edge(group), 3),
                        "size": round(max(segment_order._size(b) for b in group), 3),
                        "first_size": round(segment_order._size(group[0]), 3),
                        "edge_size": round(segment_order._size(segment_order._last_letter(group)), 3),
                        "y0": round(min(float(b["y0"]) for b in group), 3),
                        "kind": kind, "cut": cut_no})
    return out


def band_glyphs(pages: list[dict], page: int, band: int) -> list[dict]:
    """Every glyph of one visual band: text, codepoint(s), x0, x1, y0, size and the `_pieces` piece.

    The task asks for the FULL strip, not the word groups; this is the raw evidence the groups are built from.
    """
    chosen = _chosen_band(pages, page, band)
    out = []
    for cut_no, piece in enumerate(segment_order._pieces(
            sorted(chosen, key=lambda b: float(b["x0"])), segment_order.COLUMN_GAP)):
        for box in sorted(piece, key=lambda b: float(b["x0"])):
            text = str(box.get("text") or "")
            out.append({"text": text,
                        "codepoint": " ".join(f"U+{ord(ch):04X}" for ch in text),
                        "x0": round(float(box["x0"]), 3),
                        "x1": round(float(box["x1"]), 3),
                        "y0": round(float(box["y0"]), 3),
                        "size": round(segment_order._size(box), 3),
                        "cut": cut_no})
    return out


def gap_pairs(groups: list[dict]) -> list[dict]:
    """Each adjacent word pair's gap and the rule's own threshold at that boundary."""
    ordered = sorted(groups, key=lambda g: g["x0"])
    return [{"left": a["text"], "right": b["text"],
             "gap": round(float(b["x0"]) - float(a["edge"]), 3),
             "threshold": round(segment_order.COLUMN_GAP * max(float(a["edge_size"]), float(b["first_size"])), 3)}
            for a, b in zip(ordered, ordered[1:])]


def max_gap(groups: list[dict]) -> float:
    return max((float(p["gap"]) for p in gap_pairs(groups)), default=0.0)


def min_column_threshold(groups: list[dict]) -> float:
    pairs = gap_pairs(groups)
    return min((float(p["threshold"]) for p in pairs), default=0.0)


def no_gutter(groups: list[dict]) -> bool:
    """The rule's own comparison: no pair's gap exceeds ITS boundary threshold (not a min/max proxy)."""
    return all(float(p["gap"]) <= float(p["threshold"]) for p in gap_pairs(groups))


def uba_check(page_logical_rtl: str, reader_logical: str) -> dict:
    """Run the maintained UBA at both paragraph levels; the same glyphs fit both, so geometry cannot choose.

    `get_display` maps LOGICAL text to VISUAL text. If the page's RTL logical string and the reader's string
    at base_dir='L' produce the SAME visual string, the reader's order is the level-0 rendering of the page.
    The exact-reverse test is on whitespace tokens, with the Latin token kept in both strings.
    """
    try:
        from bidi.algorithm import get_display
    except ImportError as exc:                                                  # pragma: no cover - env guard
        raise SystemExit("PR-10 needs python-bidi for the UBA cross-check: "
                         ".venv/bin/pip install python-bidi==0.6.7") from exc
    page_rtl = get_display(page_logical_rtl, base_dir="R")
    reader_ltr = get_display(reader_logical, base_dir="L")
    reader_rtl = get_display(reader_logical, base_dir="R")
    return {
        "page_logical_rtl": page_logical_rtl,
        "reader_logical": reader_logical,
        "page_visual_at_R": page_rtl,
        "reader_visual_at_L": reader_ltr,
        "reader_visual_at_R": reader_rtl,
        "reader_is_level0_rendering": page_rtl == reader_ltr,
        "reader_differs_at_level1": page_rtl != reader_rtl,
        "reader_is_exact_reverse": reader_logical.split() == page_logical_rtl.split()[::-1],
    }


def merged_segment_verdict(run_words, segments: list[dict], band: int,
                           line_has_match: bool) -> str | None:
    """The proposed rule, exactly as declared in the module docstring. Measurement-only; returns None or the
    string `merged-reverse`.

    `line_has_match` is REQUIRED: the caller reads it from the SHIPPED rule's match (does any run of the
    reader's line already equal a reference segment?). It is not re-derived here: `verdict` also matches a
    shorter segment as a BLOCK, and that would make the rule dead on exactly the merged lines it exists for.
    The `segments` must all belong to ONE page's band; the callers pass `reference_pages(...)[page - 1]`.
    The function checks the declared shape: exactly two segments on the band, the multiset equal to their
    union, and the run exactly `right + left` reversed — the last two through the shipped `verdict`, not a
    second copy of the comparison."""
    if line_has_match:
        return None
    run = tuple(run_words)
    pairs = [seg for seg in segments if seg.get("band") == band]
    if len(pairs) != 2:
        return None
    pairs.sort(key=lambda seg: float(seg["x0"]))
    left, right = pairs[0], pairs[1]                 # x0 ascending: the left segment first
    merged = tuple(right["words"]) + tuple(left["words"])
    if len(merged) != len(run):
        return None
    return "merged-reverse" if segment_order.verdict(run, merged) == "reverse" else None


def read_all(path: str) -> tuple[dict, dict]:
    """({reader: text}, {reader: [page text]}) — the six declared readers, read once for the retired rule."""
    ok, why = available()
    missing = [name for name in READERS if name not in ok]
    if missing:
        raise SystemExit(f"REFUSED — readers unavailable: {', '.join(missing)} — {why}")
    texts, pages = {}, {}
    for name in READERS:
        got_pages, text = isolate.read(name, path)
        pages[name] = got_pages or []
        texts[name] = "\n".join(got_pages) if got_pages else text
    return texts, pages


def _check(checks: list[dict], name: str, ok: bool, detail: str = "") -> None:
    checks.append({"name": name, "ok": bool(ok), "detail": detail})


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--hash-only", action="store_true",
                    help="check segment_order.py against the pinned base and the threshold; no PDFs needed")
    args = ap.parse_args()
    with open(os.path.join(REPO, "conformance", "checks", "segment_order.py"), "rb") as handle:
        rule_hash = hashlib.sha256(handle.read()).hexdigest()
    base = base_hash()
    if not (rule_hash == base == RULE_SHA256):
        raise SystemExit(f"REFUSED — segment_order.py {rule_hash} != base {BASE} {base} != expected {RULE_SHA256}")

    with open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8") as handle:
        threshold_value = json.load(handle)["values"]["segment_order_min"]["value"]
    if threshold_value != SEGMENT_ORDER_MIN:
        raise SystemExit(f"REFUSED — segment_order_min {threshold_value} != {SEGMENT_ORDER_MIN}")
    if args.hash_only:
        # The CI guard: the house PDFs (najd.pdf especially) are not built in CI, so the full 32-fact gate
        # cannot run there. This checks the one invariant CI can check without them.
        print(f"OK — segment_order.py {rule_hash} == {BASE} == expected; "
              f"segment_order_min == {SEGMENT_ORDER_MIN}")
        return 0

    vocab = lexical.lexicon()
    checks: list[dict] = []
    _head, _dirty = pipeline_commit()
    out: dict = {"head": _head, "dirty": _dirty,
                 "base": BASE,
                 "rule": "the proposed two-merged-segment rule, declared before measurement; "
                         "measurement-only, never imported by the checker",
                 "rule_sha256": rule_hash, "base_rule_sha256": base,
                 "expected_rule_sha256": RULE_SHA256,
                 "segment_order_min": threshold_value,
                 "expected_segment_order_min": SEGMENT_ORDER_MIN}

    # 1) najd page 8 — the ٣٩ line is judged; the PDF/A-3b line is the unjudged one.
    najd = _path("najd")
    najd_boxes = isolate.boxes(GEOMETRY_READER, najd)
    _require_upright(najd_boxes, 8, "najd.pdf")
    najd_ref = segment_order.reference_pages(najd_boxes)
    najd_texts, najd_pages = read_all(najd)
    najd_found, najd_stats = segment_order.evaluate(najd_texts, vocab, najd_ref, najd_pages)
    najd_before, _ = majority_rule(najd_texts, vocab, najd_pages)
    najd_after = najd_found.get(READER) or []
    najd_before_rows = najd_before.get(READER) or []
    lines8 = najd_pages[READER][7].splitlines() if len(najd_pages.get(READER) or []) > 7 else []
    band2 = next((s for s in najd_ref[7]["segments"] if s["band"] == 2 and s["run"] == 1), None)
    pos2 = [p for p in najd_after if p["page"] == 8 and p.get("band") == 2]
    cut0 = [g for g in band_groups(najd_boxes, 8, 10) if g["cut"] == 0]
    cut0_max = max((float(g["x1"]) for g in cut0), default=0.0)
    by_x = sorted(cut0, key=lambda g: float(g["x0"]), reverse=True)
    page_rtl = " ".join(g["logical"] for g in by_x)
    reader_line = lines8[14] if len(lines8) > 14 else ""
    band10_segments = [s for s in najd_ref[7]["segments"] if s.get("band") == 10]
    left_segments = [s for s in band10_segments if float(s["x0"]) < cut0_max]
    sorted10 = sorted(band10_segments, key=lambda s: float(s["x0"]))
    union10 = tuple(sorted10[1]["words"]) + tuple(sorted10[0]["words"]) if len(sorted10) == 2 else ()
    key10 = tuple(najd_before_rows[1]["words"]) if len(najd_before_rows) > 1 else ()
    uba = uba_check(page_rtl, reader_line)
    page_tokens = [name for _word, name in lexical.tokens(page_rtl)]
    reader_tokens = [name for _word, name in lexical.tokens(reader_line)]
    page_runs = segment_order.runs(najd_pages[READER][7], vocab) if len(najd_pages.get(READER) or []) > 7 else []
    line_runs = [r for r in page_runs if r["line"] == 15]
    out["najd"] = {
        "stats": najd_stats,
        "retired_positions": [{"page": p.get("page"), "words": list(p.get("words") or [])}
                              for p in najd_before_rows],
        "geometry_positions": [{"page": p["page"], "band": p.get("band"), "run": p.get("run"),
                                "words": list(p["words"]), "reversed_of": list(p["reversed_of"])}
                               for p in najd_after],
        "band2": {"segment": list(band2["words"]) if band2 else None,
                  "groups": band_groups(najd_boxes, 8, 2),
                  "glyphs": band_glyphs(najd_boxes, 8, 2),
                  "reader_line": (lines8[pos2[0]["reader_line"] - 1]
                                  if pos2 and 0 < pos2[0]["reader_line"] <= len(lines8) else None),
                  "position": [{"words": list(p["words"]), "reversed_of": list(p["reversed_of"])}
                               for p in pos2]},
        "band10": {"groups": band_groups(najd_boxes, 8, 10),
                   "glyphs": band_glyphs(najd_boxes, 8, 10),
                   "left_cut_groups": cut0, "reference_segments": len(band10_segments),
                   "segments": [{"x0": s["x0"], "words": list(s["words"])} for s in band10_segments],
                   "left_cut_reference_segments": len(left_segments),
                   "union": list(union10), "union_len": len(union10),
                   "run": list(key10),
                   "page_logical_rtl": page_rtl, "reader_line": reader_line,
                   "line_runs": [list(r["words"]) for r in line_runs],
                   "uba": uba,
                   "token_key": {"page": page_tokens, "reader": reader_tokens,
                                 "reader_is_token_reverse": reader_tokens == page_tokens[::-1]},
                   "merged_rule_all": merged_segment_verdict(
                       key10, band10_segments, 10, line_has_match=False)},
    }
    _check(checks, "najd: band 2 run 1 exists", band2 is not None)
    _check(checks, "najd: the ٣٩ line is a judged exact reverse",
           len(pos2) == 1 and band2 is not None
           and tuple(pos2[0]["reversed_of"]) == tuple(band2["words"]))
    _check(checks, "najd: the retired rule had two 2-word keys, the geometric rule one",
           len(najd_before_rows) == 2 and len(najd_after) == 1)
    _check(checks, "najd: the actually unjudged line is the PDF/A-3b line",
           reader_line == "عند PDF/A-3b مخالفة في"
           and not any(segment_order.verdict(("عند", "مخالفه"), s["words"]) is not None
                       for s in najd_ref[7]["segments"]))
    _check(checks, "najd: reader is the level-0 rendering of the same glyphs",
           uba["reader_is_level0_rendering"] and uba["reader_differs_at_level1"])
    _check(checks, "najd: the FULL whitespace line is not an exact reverse (it is a run swap)",
           not uba["reader_is_exact_reverse"])
    _check(checks, "najd: the retired 2-word key IS an exact reverse at the token level (unit change)",
           out["najd"]["band10"]["token_key"]["reader_is_token_reverse"])
    _check(checks, "najd: the LEFT cut (the card) has no reference segment", len(left_segments) == 0)
    _check(checks, "najd: the band has the two other reference segments", len(band10_segments) == 2)
    _check(checks, "najd: the retired key is the measured ['عند','مخالفه']",
           key10 == ("عند", "مخالفه"), str(key10))
    _check(checks, "najd: the proposed rule has no candidate — union is 7 words, the key is 2",
           len(union10) == 7 and len(key10) == 2
           and out["najd"]["band10"]["merged_rule_all"] is None)
    _check(checks, "najd: the line has no run of >= 2 words (the Latin word ends it)",
           not out["najd"]["band10"]["line_runs"],
           f"runs on the line: {out['najd']['band10']['line_runs']}")

    # 2) report / print page 8 — one continuous line, two runs around the Latin, no gutter.
    for name in ("report", "print"):
        path = _path(name)
        boxes = isolate.boxes(GEOMETRY_READER, path)
        _require_upright(boxes, 8, DOCS[name])
        ref = segment_order.reference_pages(boxes)
        texts, pages = read_all(path)
        found, stats = segment_order.evaluate(texts, vocab, ref, pages)
        before, _ = majority_rule(texts, vocab, pages)
        after = [p for p in (found.get(READER) or []) if p["page"] == 8]
        before8 = [p for p in (before.get(READER) or []) if p["page"] == 8]
        segs = [s for s in ref[7]["segments"] if s["band"] == 18]
        groups = band_groups(boxes, 8, 18)
        pairs = gap_pairs(groups)
        gap = max_gap(groups)
        threshold = min_column_threshold(groups)
        band_size = max(float(g["size"]) for g in groups)
        rows = segment_order.runs(pages[READER][7], vocab)   # page 8 alone: positions are page-local
        target_runs = [r for r in rows
                       if any(segment_order._same_multiset(tuple(r["words"]), tuple(s["words"]))
                              for s in segs)]
        line_number = target_runs[0]["line"] if target_runs else None
        line_runs = [r for r in rows if r["line"] == line_number]
        line_has_match = bool(line_number is not None and any(
            segment_order._same_multiset(tuple(r["words"]), tuple(s["words"]))
            or segment_order.verdict(tuple(r["words"]), tuple(s["words"])) is not None
            for r in line_runs for s in segs))
        other_runs = [r for r in rows if r not in target_runs]
        by_x = sorted(segs, key=lambda s: float(s["x0"]))
        old_six = (tuple(by_x[1]["words"]) + tuple(by_x[0]["words"]))[::-1] if len(by_x) == 2 else ()
        out[f"{name}_band18"] = {
            "stats": stats, "groups": groups, "gaps": pairs, "glyphs": band_glyphs(boxes, 8, 18),
            "max_gap_pt": gap, "min_threshold_pt": threshold, "band_size_pt": round(band_size, 3),
            "no_gutter": no_gutter(groups),
            "segments": [{"x0": s["x0"], "words": list(s["words"])} for s in by_x],
            "retired_page8": [{"words": list(p.get("words") or [])} for p in before8],
            "geometry_page8": [{"band": p.get("band"), "run": p.get("run"), "words": list(p["words"]),
                                "reversed_of": list(p["reversed_of"])} for p in after],
            "old_six_word_key": list(old_six),
            "actual_runs": [list(r["words"]) for r in target_runs],
            "other_runs": [list(r["words"]) for r in other_runs],
            "other_rule": [merged_segment_verdict(r["words"], segs, 18, line_has_match=False)
                           for r in other_runs],
            "line_has_match": line_has_match,
            "reader_line": (pages[READER][7].splitlines()[target_runs[0]["line"] - 1]
                            if target_runs and 0 < target_runs[0]["line"] <= len(pages[READER][7].splitlines())
                            else None),
            "merged_rule_on_each_run": [merged_segment_verdict(r["words"], segs, 18,
                                                               line_has_match=line_has_match)
                                        for r in target_runs],
            "merged_rule_on_old_six": merged_segment_verdict(old_six, segs, 18,
                                                             line_has_match=line_has_match),
            "merged_rule_on_old_six_if_no_match": merged_segment_verdict(
                old_six, segs, 18, line_has_match=False),
        }
        _check(checks, f"{name}: band 18 has 10 groups, 40 glyphs and 2 segments",
               len(groups) == 10 and len(out[f"{name}_band18"]["glyphs"]) == 40 and len(segs) == 2,
               f"{len(groups)} groups / {len(out[f'{name}_band18']['glyphs'])} glyphs / {len(segs)} segments")
        _check(checks, f"{name}: the rule has no candidate on the NON-matching runs",
               len(other_runs) == 8 and all(v is None for v in out[f"{name}_band18"]["other_rule"]),
               f"{len(other_runs)} non-matching run(s)")
        _check(checks, f"{name}: band 18 has no gutter (every gap <= the rule's own boundary threshold)",
               no_gutter(groups), f"max gap {gap} pt vs min threshold {threshold} pt at {band_size} pt type")
        _check(checks, f"{name}: the retired page-8 key is the six-word reverse of right+left",
               len(before8) == 1 and tuple(before8[0]["words"]) == old_six)
        _check(checks, f"{name}: the geometric rule emits the two exact reverses",
               len(after) == 2 and {tuple(p["reversed_of"]) for p in after}
               == {tuple(s["words"]) for s in segs})
        _check(checks, f"{name}: the reader's line really has matched runs", line_has_match)
        _check(checks, f"{name}: the proposed rule has no candidate on the actual runs",
               len(out[f"{name}_band18"]["actual_runs"]) == 2
               and all(v is None for v in out[f"{name}_band18"]["merged_rule_on_each_run"]))
        _check(checks, f"{name}: the proposed rule does NOT double-count the old six-word line",
               out[f"{name}_band18"]["merged_rule_on_old_six"] is None)
        _check(checks, f"{name}: ignoring the precondition WOULD double-count the line",
               out[f"{name}_band18"]["merged_rule_on_old_six_if_no_match"] == "merged-reverse")

    # 3) the threshold and the gate's denominator; the rule hash was already refused above.
    _check(checks, "segment_order_min is 2", out["segment_order_min"] == SEGMENT_ORDER_MIN,
           str(out["segment_order_min"]))
    _check(checks, f"the gate ran all {EXPECTED_CHECKS} facts", len(checks) + 1 == EXPECTED_CHECKS,
           f"ran {len(checks) + 1}")
    out["checks"] = checks
    out["ok"] = all(item["ok"] for item in checks)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
