#!/usr/bin/env python3
"""PR-10 synthetic tests — the proposed merged-segment rule, the gap witness, and the UBA cross-check.

Every case is synthetic; no house PDF is read here (the gate `pr10_diagnose.py` does that). The rule is NOT
shipped: this file proves its four declared cases, the reasons it is rejected, and the shape of the najd
band. The shipped rule's hash is NOT asserted here: a PR-scoped historical hash in a CI test would fail every
future legitimate rule edit (and fetching the base commit in CI is not worth a permanent tripwire). The gate
asserts `working == base == RULE_SHA256` before measuring; the test asserts only the live threshold.

The four cases the task names (ب):
  · a merged line fully reversed ⇒ a position;
  · a merged line in the correct order ⇒ no position;
  · each segment reversed alone with the segment order NOT reversed ⇒ not judged;
  · two segments on different bands ⇒ not merged.
Plus: a band with three segments ⇒ out of scope; a line that already matches ⇒ not a candidate; a REAL column
pair built through `page_reference` (two same-band segments, a measured gutter) ⇒ it fires — the risk it is
rejected for; the najd band's 7-word union against the 2-word key ⇒ no candidate; and a six-word line that
already matches ⇒ no double-count with the precondition, double-count without it.
"""
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from conformance.checks import segment_order                                  # noqa: E402
import pr10_diagnose                                                          # noqa: E402

EXPECTED = 23
passed = 0
failed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}" + (f" — {detail}" if detail else ""))


def box(text: str, x0: float, x1: float, size: float = 10.0) -> dict:
    return {"text": text, "x0": x0, "x1": x1, "y0": 0.0, "y1": size, "size": size, "upright": True}


def group(text: str, x0: float, x1: float, size: float = 10.0) -> dict:
    """A group dict as `band_groups` emits it: first_size and edge_size are the boundary glyph sizes."""
    return {"text": text, "x0": x0, "x1": x1, "edge": x1, "size": size,
            "first_size": size, "edge_size": size}


def main() -> int:
    left = {"words": ("a", "b"), "band": 1, "x0": 100.0}
    right = {"words": ("c", "d"), "band": 1, "x0": 200.0}
    # The merged reference order is RIGHT then LEFT: ("c","d","a","b"). Its exact reverse is ("b","a","d","c").
    check("rule: fully reversed merged line ⇒ a position",
          pr10_diagnose.merged_segment_verdict(("b", "a", "d", "c"), [left, right], 1,
                                               line_has_match=False) == "merged-reverse")
    check("rule: merged line in the correct order ⇒ no position",
          pr10_diagnose.merged_segment_verdict(("c", "d", "a", "b"), [left, right], 1,
                                               line_has_match=False) is None)
    check("rule: each segment reversed alone, segment order NOT reversed ⇒ not judged",
          pr10_diagnose.merged_segment_verdict(("d", "c", "b", "a"), [left, right], 1,
                                               line_has_match=False) is None)
    check("rule: two segments on different bands ⇒ not merged",
          pr10_diagnose.merged_segment_verdict(
              ("b", "a", "d", "c"), [left, {**right, "band": 2}], 1, line_has_match=False) is None)
    check("rule: three segments on one band ⇒ out of scope, no position",
          pr10_diagnose.merged_segment_verdict(
              ("b", "a", "d", "c"), [left, right, {"words": ("e", "f"), "band": 1, "x0": 300.0}], 1,
              line_has_match=False) is None)
    check("rule: a line that already matches ⇒ not a candidate (the caller's precondition)",
          pr10_diagnose.merged_segment_verdict(("c", "d"), [left, right], 1,
                                               line_has_match=True) is None)
    # The real column pair: two same-band segments produced by the SHIPPED reference from a gutter > COLUMN_GAP
    # (word gap 6 pt, column gap 14 pt at 10 pt type). The rule fires — the unsound case it is rejected for.
    gutter_boxes = [box("عند", 0, 5), box("لله", 11, 16), box("الحرف", 30, 35), box("السطر", 41, 46)]
    gutter_ref = segment_order.reference_pages([{"boxes": gutter_boxes, "rotate": 0}])
    gutter_segs = gutter_ref[0]["segments"]
    gutter_merged = (tuple(gutter_segs[1]["words"]) + tuple(gutter_segs[0]["words"])) if len(gutter_segs) == 2 else ()
    check("rule: a real gutter yields two same-band segments",
          len(gutter_segs) == 2 and {s["band"] for s in gutter_segs} == {1},
          f"{len(gutter_segs)} segment(s)")
    check("rule: the real column pair fires — the unsound case",
          len(gutter_merged) == 4
          and pr10_diagnose.merged_segment_verdict(gutter_merged[::-1], gutter_segs, 1,
                                                   line_has_match=False) == "merged-reverse")
    # The najd band 10 shape: two same-band segments (3+4 words), the retired key is 2 words. The rule has no
    # candidate for the SIZE reason, not for an absence of segments.
    najd_left = {"words": ("محقنا", "نسخه", "الملف"), "band": 10, "x0": 334.411}
    najd_right = {"words": ("البوابه", "وكل", "فحص", "يطبع"), "band": 10, "x0": 479.363}
    check("rule: najd band (7-word union) vs the 2-word key ⇒ no candidate",
          pr10_diagnose.merged_segment_verdict(("عند", "مخالفه"), [najd_left, najd_right], 10,
                                               line_has_match=False) is None)
    # A six-word line that already has two judged runs: the precondition prevents a double-count; without it
    # the rule reproduces the old six-word key. The two calls are distinct in the flag, not in the words.
    six_left = {"words": ("a", "b", "c"), "band": 1, "x0": 100.0}
    six_right = {"words": ("d", "e", "f"), "band": 1, "x0": 200.0}
    six_reverse = ("c", "b", "a", "f", "e", "d")
    check("rule: a six-word line that already matches ⇒ no double-count (precondition)",
          pr10_diagnose.merged_segment_verdict(six_reverse, [six_left, six_right], 1,
                                               line_has_match=True) is None)
    check("rule: the same six-word line without the precondition ⇒ double-count",
          pr10_diagnose.merged_segment_verdict(six_reverse, [six_left, six_right], 1,
                                               line_has_match=False) == "merged-reverse")

    # The gap witness: 2.64 pt is a glyph pitch, 10.5 pt is past COLUMN_GAP at 10 pt but NOT at 11.2 pt.
    # The gate must use the rule's own em × boundary size, not a hardcoded 10 pt.
    tight = [box("ا", 0.0, 5.0), box("ب", 7.64, 12.64)]
    wide = [box("ا", 0.0, 5.0), box("ب", 15.5, 20.5)]
    eleven = [box("ا", 0.0, 5.0, 11.2), box("ب", 15.5, 20.5, 11.2)]
    eleven_wide = [box("ا", 0.0, 5.0, 11.2), box("ب", 16.5, 21.5, 11.2)]
    check("gap: a 2.64 pt gap at 10 pt is NOT a column cut",
          len(segment_order._pieces(tight, segment_order.COLUMN_GAP)) == 1)
    check("gap: a 10.5 pt gap at 10 pt IS a column cut",
          len(segment_order._pieces(wide, segment_order.COLUMN_GAP)) == 2)
    check("gap: at 11.2 pt, 10.5 is NOT a cut but 11.5 IS",
          len(segment_order._pieces(eleven, segment_order.COLUMN_GAP)) == 1
          and len(segment_order._pieces(eleven_wide, segment_order.COLUMN_GAP)) == 2)
    check("gap: max_gap uses _edge, the threshold uses the BOUNDARY glyphs, and no_gutter is per-pair",
          pr10_diagnose.max_gap([group("ا", 0.0, 5.0), group("ب", 7.64, 12.64)]) == 2.64
          and pr10_diagnose.min_column_threshold([group("ا", 0.0, 5.0, 11.197),
                                                  group("ب", 15.697, 20.697, 11.197)]) == 11.197
          and pr10_diagnose.no_gutter([group("ا", 0.0, 5.0, 11.197),
                                       group("ب", 15.697, 20.697, 11.197)]))
    check("gap: a 25 pt gap with a 20/10 pt boundary IS a cut; the threshold is 20, not the group max",
          len(segment_order._pieces([box("ا", 0.0, 5.0, 20.0), box("ب", 30.0, 35.0, 10.0)],
                                  segment_order.COLUMN_GAP)) == 2
          and pr10_diagnose.max_gap([group("ا", 0.0, 5.0, 20.0), group("ب", 30.0, 35.0, 10.0)]) == 25.0
          and pr10_diagnose.min_column_threshold([group("ا", 0.0, 5.0, 20.0),
                                                  group("ب", 30.0, 35.0, 10.0)]) == 20.0
          and not pr10_diagnose.no_gutter([group("ا", 0.0, 5.0, 20.0), group("ب", 30.0, 35.0, 10.0)]))

    # A digit group is LTR: `_glyph_text` gives the VISUAL order (right-to-left placement) and the logical
    # field must be the STORED x0-ascending order. This is the `٢٣٫٠` / `٠٫٣٢` distinction; the rule treats
    # digits as transparent, but the evidence table and the reader line must use the same frame.
    digit_page = {"boxes": [box("٠", 0, 5), box("٫", 5, 7), box("٣", 7, 12), box("٢", 12, 17)], "rotate": 0}
    digit_groups = pr10_diagnose.band_groups([digit_page], 1, 1)
    check("digit: the visual text is ٢٣٫٠ and the stored/logical is ٠٫٣٢",
          any(g["text"] == "٢٣٫٠" and g["logical"] == "٠٫٣٢" for g in digit_groups),
          f"{[(g['text'], g['logical']) for g in digit_groups]}")

    # UBA: the page's RTL logical string and the reader's string at level 0 produce the SAME visual string;
    # at level 1 the reader's string differs; the reader is not the exact reverse. This is the maintained
    # algorithm, not a hand-built swap classifier. A missing python-bidi FAILS: it is the `diagnosis` extra,
    # installed by requirements.txt, and a silent skip must never look like a full pass.
    try:
        uba = pr10_diagnose.uba_check("مخالفة في PDF/A-3b عند", "عند PDF/A-3b مخالفة في")
    except SystemExit as exc:
        check("uba: python-bidi is installed (the diagnosis extra)", False, str(exc))
        uba = None
    if uba is not None:
        check("uba: python-bidi is installed (the diagnosis extra)", True)
        check("uba: the reader is the level-0 rendering of the same glyphs", uba["reader_is_level0_rendering"])
        check("uba: at level 1 the same reader differs", uba["reader_differs_at_level1"])
        check("uba: the reader is NOT the exact reverse of the full line", not uba["reader_is_exact_reverse"])

    # The live threshold: the shipped rule is unchanged by this PR (the gate refuses on the rule hash before
    # measuring); the CI-wired test asserts the threshold only, so no future legitimate rule edit trips it.
    with open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8") as handle:
        value = json.load(handle)["values"]["segment_order_min"]["value"]
    check("invariant: segment_order_min is 2", value == pr10_diagnose.SEGMENT_ORDER_MIN == 2, str(value))
    check(f"the suite ran all {EXPECTED} cases", passed + failed + 1 == EXPECTED, f"ran {passed + failed + 1}")

    print(f"\nPR-10 DIAGNOSIS TESTS {'PASSED' if not failed else 'FAILED'} — {passed} check(s), "
          f"{failed} failure(s)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
