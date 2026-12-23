#!/usr/bin/env python3
"""Planted defects for the screen-reader gate — a check never seen failing is unverified.

Usage: python3 scripts/test_screen_reader.py

Each case below is a defect the corresponding check must reject, plus the matching clean case that must
pass. This is the stage-1 counterpart of `gate_selftest.py` for the five new checks: it needs no built
document, so it can run while the base is red by design.
"""
import json
import os
import random
import sys
from collections import Counter

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))

import ctrl_chars  # noqa: E402
import page_text  # noqa: E402
import screen_reader as sr  # noqa: E402
import structure_repair  # noqa: E402
from conformance import readers as readers_module  # noqa: E402
import verify_pdf  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + detail if detail else ""))
    if not ok:
        FAILED.append(name)


# ---- no-ctrl-in-word: the detector, on planted strings
check("ctrl: clean Arabic word has no violation", not ctrl_chars.violations("بم", arabic_only=True))
check("ctrl: one WJ between Arabic letters is a violation",
      len(ctrl_chars.violations("ب\u2060م", arabic_only=True)) == 1)
check("ctrl: a run of two controls counts both",
      len(ctrl_chars.violations("ب\u2060\u2060م", arabic_only=True)) == 2)
check("ctrl: overlapping pairs count both",
      len(ctrl_chars.violations("ب\u2060م\u2060س", arabic_only=True)) == 2)
check("ctrl: Latin pair is general but not Arabic",
      ctrl_chars.violations("A\u2060B") and not ctrl_chars.violations("A\u2060B", arabic_only=True))
check("ctrl: between a space and a letter is not inside a word",
      not ctrl_chars.violations("ب \u2060م", arabic_only=True))
check("ctrl: a control between a letter and its shadda is inside the word",
      len(ctrl_chars.violations("ر\u200bّج", arabic_only=True)) == 1)
check("ctrl: alef wasla is an Arabic word character",
      len(ctrl_chars.violations("ٱ\u2060ل", arabic_only=True)) == 1)
check("at-read: vocalised words stay whole",
      sr.words("التدرّج صوراً بِسْمِ ٱللَّهِ") == ["التدرّج", "صوراً", "بِسْمِ", "ٱللَّهِ"])

# ---- no-ctrl-in-word: a required reader that cannot load is a failure, not n/a
check("no-ctrl: all required readers clean pass", not sr.missing_reader_problems({}))
check("no-ctrl: a missing required reader fails",
      any("pdfjs" in problem for problem in sr.missing_reader_problems({"pdfjs": "not installed"})))

# ---- draw-order: a planted swap is an inversion; an unpositioned side is not
by_page = {0: [(1, "/P"), (2, "/P"), (3, "/P")]}
position = {0: {1: 0, 2: 1, 3: 2}}
spoken = {0: {1, 2, 3}}
text_inv, all_inv = sr.inversions(by_page, position, spoken)
check("draw-order: ordered tags have no inversion", not text_inv and not all_inv)

swapped = {0: [(2, "/P"), (1, "/P"), (3, "/P")]}
text_inv, _ = sr.inversions(swapped, position, spoken)
check("draw-order: planted swap is one text-bearing inversion", len(text_inv) == 1,
      "found %d" % len(text_inv))

missing = {0: [(1, "/P"), (9, "/P")]}
text_inv, _ = sr.inversions(missing, {0: {1: 0}}, spoken)
check("draw-order: an unpositioned pair is missing, not an inversion", not text_inv)

background = {0: [(1, "/P"), (2, "/Background"), (3, "/P")]}
spoken_text = {0: {1, 3}}
text_inv, all_inv = sr.inversions(background, {0: {1: 0, 2: 1, 3: 2}}, spoken_text)
check("draw-order: a background is excluded from the text-bearing count", not text_inv and len(all_inv) == 0)

# ---- draw-order: the split by glyph position — hard defects vs the declared RTL paint class
tree_2_1 = {0: [(2, "/P"), (1, "/P")]}
paint_1_2 = {0: {1: 0, 2: 1}}          # Chrome paints 1 first, the tree reads 2 first
paint_2_1 = {0: {2: 0, 1: 1}}
spoken_two = {0: {1, 2}}
rtl = {0: {2: (100.0, 500.0, 10.0), 1: (50.0, 500.0, 10.0)}}
hard, declared, unplaced = sr.classify_draw_order(tree_2_1, paint_1_2, spoken_two, rtl)
check("draw-order: same-line RTL is the declared class, not a hard defect",
      not hard and len(declared) == 1 and not unplaced, "hard %d declared %d" % (len(hard), len(declared)))

ltr = {0: {1: (50.0, 500.0, 10.0), 2: (100.0, 500.0, 10.0)}}
hard, declared, unplaced = sr.classify_draw_order({0: [(1, "/P"), (2, "/P")]}, paint_2_1, spoken_two, ltr)
check("draw-order: same-line left-to-right is a hard defect",
      len(hard) == 1 and hard[0]["kind"] == "same-line-ltr" and not declared,
      "hard %r" % [row["kind"] for row in hard])

below = {0: {2: (100.0, 400.0, 10.0), 1: (50.0, 500.0, 10.0)}}
hard, declared, unplaced = sr.classify_draw_order(tree_2_1, paint_1_2, spoken_two, below)
check("draw-order: a lower line read before a higher line is a hard defect",
      len(hard) == 1 and hard[0]["kind"] == "cross-line" and not declared,
      "hard %r" % [row["kind"] for row in hard])

above = {0: {2: (100.0, 500.0, 10.0), 1: (50.0, 400.0, 10.0)}}
hard, declared, unplaced = sr.classify_draw_order(tree_2_1, paint_1_2, spoken_two, above)
check("draw-order: a higher line read before a lower line is correct",
      not hard and not declared and not unplaced)

hard, declared, unplaced = sr.classify_draw_order(tree_2_1, paint_1_2, spoken_two, {0: {}})
check("draw-order: an inversion without a glyph origin is unplaced, not clean",
      not hard and not declared and len(unplaced) == 1)

# ---- draw-order baseline: the cap is pinned to the source hash and its seat history
OLD, CUR = "b" * 64, "a" * 64
def _prob(entry, **kwargs):
    return sr.draw_order_baseline_problems(entry, base=None, **kwargs)

bound = {"same_line_rtl": 78, "source_sha256": CUR,
         "previous": {"source_sha256": OLD, "same_line_rtl": 51},
         "history": [{"source_sha256": OLD, "same_line_rtl": 51},
                     {"source_sha256": CUR, "same_line_rtl": 78}]}
check("draw-order baseline: matching source hash and history accepts the re-seat",
      not _prob(bound, current_sha=CUR))
check("draw-order baseline: a missing source_sha256 fails",
      any("no valid source_sha256" in p
          for p in _prob({"same_line_rtl": 78}, current_sha=CUR)))
check("draw-order baseline: a stale source_sha256 fails",
      any("does not match current" in p for p in _prob(bound, current_sha="c" * 64)))
check("draw-order baseline: a missing previous fails",
      any("no valid previous" in p for p in _prob(dict(bound, previous=None), current_sha=CUR)))
check("draw-order baseline: a non-dict previous fails",
      any("no valid previous" in p for p in _prob(dict(bound, previous="ee7f"), current_sha=CUR)))
check("draw-order baseline: a fabricated previous fails",
      any("previous seat does not match" in p
          for p in _prob(dict(bound, previous={"source_sha256": "d" * 64, "same_line_rtl": 1}),
                         current_sha=CUR)))
check("draw-order baseline: a cap edited without a history seat fails",
      any("does not match the last history seat" in p
          for p in _prob(dict(bound, same_line_rtl=999), current_sha=CUR)))
check("draw-order baseline: a declared count different from the cap fails",
      any("declared 78 does not equal" in p for p in _prob(dict(bound, same_line_rtl=79),
                                                           current_sha=CUR, declared=78)))
same_source_rise = {"same_line_rtl": 78, "source_sha256": CUR,
                    "previous": {"source_sha256": CUR, "same_line_rtl": 51},
                    "history": [{"source_sha256": CUR, "same_line_rtl": 51},
                                {"source_sha256": CUR, "same_line_rtl": 78}]}
check("draw-order baseline: a cap rise on an unchanged source hash fails",
      any("cap rises" in p for p in _prob(same_source_rise, current_sha=CUR)))
lowered = {"same_line_rtl": 50, "source_sha256": CUR,
           "previous": {"source_sha256": CUR, "same_line_rtl": 51},
           "history": [{"source_sha256": CUR, "same_line_rtl": 51},
                       {"source_sha256": CUR, "same_line_rtl": 50}]}
check("draw-order baseline: lowering the cap on the same source is allowed",
      not _prob(lowered, current_sha=CUR))
check("draw-order baseline: missing anchor spec fails closed", bool(sr.committed_draw_order_base("no_such_spec")[1]))
_orig_git_show = sr._git_show_bytes
sr._git_show_bytes = lambda refpath: (b"{}" if refpath == "origin/main:docs/layers/draw-order-baseline.json"
                                      else _orig_git_show(refpath))
try:
    _declared_absent, _declared_absent_err = sr.committed_draw_order_base("najd_gift_spec")
    _unknown_absent, _unknown_absent_err = sr.committed_draw_order_base("no_such_spec")
finally:
    sr._git_show_bytes = _orig_git_show
check("draw-order baseline: a spec this branch declares but origin/main lacks opens a new seat",
      _declared_absent_err is None and isinstance(_declared_absent, dict)
      and _declared_absent.get("absent") is True)
check("draw-order baseline: an undeclared spec still fails closed against an empty origin/main baseline",
      _unknown_absent is None and bool(_unknown_absent_err))
_absent_entry = {"same_line_rtl": 13, "source_sha256": "ab" * 32,
                 "previous": {"source_sha256": "ab" * 32, "same_line_rtl": 13},
                 "history": [{"source_sha256": "ab" * 32, "same_line_rtl": 13}]}
check("draw-order baseline: an absent anchor still requires the measured count",
      any("absent from origin/main" in p for p in sr.draw_order_baseline_problems(
          _absent_entry, current_sha="ab" * 32, base={"absent": True, "history": []})))
check("draw-order baseline: an absent anchor accepts the seat verified by the measured count",
      not sr.draw_order_baseline_problems(_absent_entry, current_sha="ab" * 32,
                                          base={"absent": True, "history": []}, declared=13))
_committed_path = os.path.join(os.path.dirname(sr.__file__), "..", "docs", "layers", "draw-order-baseline.json")
_caps = json.load(open(_committed_path, encoding="utf-8"))
_committed = _caps["nav_spec"]
_nav_cap = _committed["same_line_rtl"]
_report_cap = _caps["report_spec"]["same_line_rtl"]
for _env_spec, _target, _cap in (("nav_spec", "report_spec", _report_cap), ("report_spec", "nav_spec", _nav_cap)):
    _old_env = os.environ.get("PDF_SPEC")
    os.environ["PDF_SPEC"] = _env_spec
    try:
        _problems = sr.draw_order_limit(_target, declared=_cap)[2]
    finally:
        if _old_env is None:
            os.environ.pop("PDF_SPEC", None)
        else:
            os.environ["PDF_SPEC"] = _old_env
    check(f"draw-order baseline: {_target} ignores ambient PDF_SPEC={_env_spec}", not _problems,
          repr(_problems[:2]))

# The committed nav baseline is anchored through origin/main (history prefix + source binding).
_nav_sha = sr.current_source_sha256("nav_spec")
_base, _base_err = sr.committed_draw_order_base("nav_spec")
check("draw-order baseline: origin/main anchor is bound", _base is not None and not _base_err,
      str(_base_err))
check("draw-order baseline: the committed entry passes against the anchor",
      not sr.draw_order_baseline_problems(_committed, current_sha=_nav_sha, base=_base, declared=_nav_cap))
_lockstep = json.loads(json.dumps(_committed))
_lockstep["same_line_rtl"] += 1
_lockstep["history"][-1]["same_line_rtl"] += 1
_merged_base = {"source_sha256": _committed["source_sha256"], "same_line_rtl": _nav_cap,
                "history": [{"source_sha256": item["source_sha256"],
                             "same_line_rtl": item["same_line_rtl"]} for item in _committed["history"]]}
_future_sha = "f" * 64
_future_seat = {
    "same_line_rtl": _nav_cap + 1,
    "source_sha256": _future_sha,
    "previous": {"source_sha256": _committed["source_sha256"], "same_line_rtl": _nav_cap},
    "history": _merged_base["history"] + [{"source_sha256": _future_sha, "same_line_rtl": _nav_cap + 1}],
}
check("draw-order baseline: a new-source seat without the measured count fails",
      any("new-source seat must be verified" in p
          for p in sr.draw_order_baseline_problems(_future_seat, current_sha=_future_sha, base=_merged_base)))
check("draw-order baseline: a new-source seat with the matching measured count passes",
      not sr.draw_order_baseline_problems(_future_seat, current_sha=_future_sha, base=_merged_base,
                                          declared=_nav_cap + 1))
check("draw-order baseline: a lockstep cap+history edit is refused by the measured pin",
      any(f"declared {_nav_cap} does not equal" in p
          for p in sr.draw_order_baseline_problems(_lockstep, current_sha=_nav_sha, base=_merged_base,
                                                   declared=_nav_cap)))
check("draw-order baseline: a lockstep cap edit against a same-source committed seat fails",
      any("cap rises" in p
          for p in sr.draw_order_baseline_problems(_lockstep, current_sha=_nav_sha, base=_merged_base)))
_erased = json.loads(json.dumps(_committed))
_erased["history"] = [{"source_sha256": _committed["source_sha256"], "same_line_rtl": _nav_cap}]
_erased["previous"] = {"source_sha256": _committed["source_sha256"], "same_line_rtl": _nav_cap}
check("draw-order baseline: erasing the old seat fails the origin/main history prefix",
      any("prefix" in p
          for p in sr.draw_order_baseline_problems(_erased, current_sha=_nav_sha, base=_merged_base)))
_new_seat = {"same_line_rtl": 200, "source_sha256": "e" * 64,
             "previous": {"source_sha256": "e" * 64, "same_line_rtl": 200},
             "history": [{"source_sha256": "e" * 64, "same_line_rtl": 200}]}
check("draw-order baseline: a new-source seat that drops the old history fails the prefix",
      any("prefix" in p
          for p in sr.draw_order_baseline_problems(_new_seat, current_sha="e" * 64, base=_merged_base)))

# ---- at-read: contiguity and the first-difference report
dom = ["a", "b", "c", "d"]
check("at-read: a contiguous block is accepted", sr._contiguous(["b", "c"], dom))
check("at-read: a swapped block is rejected", not sr._contiguous(["d", "a"], dom))
check("at-read: an identical sequence has no diff", not sr._first_diffs(dom, dom, [(0, 0)] * 4))
check("at-read: a swapped sequence produces a diff",
      bool(sr._first_diffs(dom, ["a", "c", "b", "d"], [(0, 0)] * 4)))

# ---- roles: planted missing role, table without rows, furniture leak
semantic = {"p": 18, "h1": 12, "h2": 5, "h3": 0, "h4": 0, "h5": 0, "h6": 0, "table": 0, "ul": 0, "ol": 0}
roles_ok = Counter({"/P": 18, "/H1": 12, "/H2": 5})
check("roles: matching roles pass", not sr.role_problems(semantic, roles_ok, Counter(), Counter(), 0))

roles_missing_p = Counter({"/P": 17, "/H1": 12, "/H2": 5})
check("roles: a missing /P is rejected",
      any("p 18 vs /P 17" in problem
          for problem in sr.role_problems(semantic, roles_missing_p, Counter(), Counter(), 0)))
check("roles: a paragraph with different text is rejected",
      bool(sr.paragraph_text_problems([("a", "b")], [("a", "c")])))
check("roles: equal paragraph texts pass",
      not sr.paragraph_text_problems([("a", "b"), ("c",)], [("c",), ("a", "b")]))
LIMIT = {"source": ["٥", "المطابقة", "PDF", "A", "3b", "١٣"],
         "tree": ["٥", "PDF", "A", "3b", "ةقباطملا", "١٣"], "why": "planted"}
check("roles: a reversed mixed paragraph is rejected without a declared limit",
      bool(sr.paragraph_text_problems([tuple(LIMIT["source"])], [tuple(LIMIT["tree"])])))
check("roles: the declared paragraph limit is the only exception",
      not sr.paragraph_text_problems([tuple(LIMIT["source"])], [tuple(LIMIT["tree"])], [LIMIT]))
check("roles: a different word is rejected even with the limit in place",
      bool(sr.paragraph_text_problems([("٥", "المطابقة", "PDF")], [("٥", "القياس", "PDF")], [LIMIT])))
check("roles: a pure-Arabic paragraph keeps its strict word order",
      bool(sr.paragraph_text_problems([("أ", "ب")], [("ب", "أ")])))

# ---- P1-9: the declared at-read blocks and no-ctrl counts are a ceiling, not a blanket pass
AT = {"blocks": 10, "sequence": "0.980", "controls": 0,
      "bad": [{"page": 3, "mcid": 5, "why": "does not round-trip"}]}
check("at-read baseline: the measured state passes",
      not sr.at_read_baseline_problems(AT, dict(AT, bad=list(AT["bad"]))))
check("at-read baseline: a new broken block is rejected",
      any("new broken" in problem for problem in
          sr.at_read_baseline_problems(dict(AT, bad=AT["bad"] + [{"page": 9, "mcid": 1, "why": "x"}]), AT)))
check("at-read baseline: a fixed block stops for a deliberate re-measure",
      any("fixed" in problem for problem in sr.at_read_baseline_problems(dict(AT, bad=[]), AT)))
check("at-read baseline: a changed block count is rejected",
      any("block count" in problem for problem in sr.at_read_baseline_problems(dict(AT, blocks=9), AT)))
check("at-read baseline: a missing baseline is refused by name",
      any("no at-read baseline" in problem for problem in sr.at_read_baseline_problems(AT, {})))

NO = {"readers": {name: {"in_word": 0, "version": "x"} for name in sr.REQUIRED_READERS}, "at_read": 0}
NO["readers"]["poppler"]["in_word"] = 1
NO_BASE = {"readers": {name: 0 for name in sr.REQUIRED_READERS}, "at_read": 0}
NO_BASE["readers"]["poppler"] = 1
check("no-ctrl baseline: the measured counts pass", not sr.no_ctrl_baseline_problems(NO, NO_BASE))
check("no-ctrl baseline: a higher count is rejected",
      any("poppler in-word 2" in problem and "higher" in problem
          for problem in sr.no_ctrl_baseline_problems(
              {"readers": dict(NO["readers"], poppler={"in_word": 2, "version": "x"}), "at_read": 0}, NO_BASE)))
check("no-ctrl baseline: a lower count stops for a deliberate re-measure",
      any("lower" in problem for problem in sr.no_ctrl_baseline_problems(
          {"readers": dict(NO["readers"], poppler={"in_word": 0, "version": "x"}), "at_read": 0}, NO_BASE)))
check("no-ctrl baseline: a missing baseline is refused by name",
      any("no no-ctrl baseline" in problem for problem in sr.no_ctrl_baseline_problems(NO, {})))

semantic_table = dict(semantic, table=1)
roles_table = Counter({"/P": 18, "/H1": 12, "/H2": 5, "/Table": 1})
check("roles: a table without TR is rejected",
      any("without TR" in problem for problem in sr.role_problems(semantic_table, roles_table, Counter(), Counter(), 0)))

check("roles: a running header inside the tree is rejected",
      any("running-header" in problem for problem in sr.role_problems(semantic, roles_ok, Counter(), Counter(), 1)))
check("roles: a div-only visual table is rejected",
      any("visual tables 1" in problem for problem in sr.role_problems(dict(semantic, ztable=1), roles_ok, Counter(), Counter(), 0)))
check("roles: a table declared by role alone is not a defect",
      not sr.role_problems(dict(semantic, table=1), Counter({"/P": 18, "/H1": 12, "/H2": 5, "/Table": 1}),
                           Counter({"with_rows": 1, "with_cells": 1}), Counter(), 0))
semantic_table = dict(semantic, table=1, ztable=1)
roles_table = Counter({"/P": 18, "/H1": 12, "/H2": 5, "/Table": 1})
check("roles: a table without cells is rejected",
      any("without TH/TD" in problem for problem in sr.role_problems(
          semantic_table, roles_table, Counter({"with_rows": 1, "with_cells": 0}), Counter(), 0)))
check("roles: a complete table passes",
      not sr.role_problems(semantic_table, roles_table,
                           Counter({"with_rows": 1, "with_cells": 1}), Counter(), 0))
check("roles: text with no semantic ancestor is rejected",
      any("without a semantic ancestor" in problem for problem in
          sr.role_problems(semantic, roles_ok, Counter(), Counter(), 0, 3)))


# ---- at-read: structure /ActualText replaces its MCIDs; the reader's text is what is compared
def structure_pdf():
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(200, 200))
    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    doc = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
    paragraph = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P")))
    mcr0 = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=0)
    span = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=page.obj,
        ActualText=pikepdf.String("السلام عليكم")))
    mcr1 = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=1)
    span["/K"] = mcr1
    paragraph["/K"] = [mcr0, span]
    nonstruct = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/NonStruct"), Pg=page.obj))
    mcr2 = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=2)
    nonstruct["/K"] = mcr2
    doc["/K"] = [paragraph, nonstruct]
    root["/K"] = [doc]
    pdf.Root.StructTreeRoot = root
    return pdf


structure = structure_pdf()
units = sr.struct_units(structure)
override_units = [unit for unit in units if unit["source"] == "structure-actualtext"]
check("at-read: a structure ActualText is one unit",
      len(override_units) == 1 and override_units[0]["text"] == "السلام عليكم")
check("at-read: the MCID under ActualText is not a second unit",
      not any(unit["source"] == "mcid" and unit["mcid"] == 1 for unit in units))
override_blocks, _bad, _controls = sr.blocks_from_units(override_units, {})
check("at-read: an override is logical as written",
      bool(override_blocks) and override_blocks[0]["words"] == ["السلام", "عليكم"])
wrong_units = [dict(override_units[0], text="الخطأ")]
wrong_blocks, _bad, _controls = sr.blocks_from_units(wrong_units, {})
check("at-read: a wrong override is a sequence difference",
      bool(sr._first_diffs(["السلام", "عليكم"],
                           [word for block in wrong_blocks for word in block["words"]], [(0, 1)])))
reverse_blocks, _bad, _controls = sr.blocks_from_units(override_units, {0: {1: "مكيلع مالسلا"}})
check("at-read: a correct override wins over a visual-order MCID",
      bool(reverse_blocks) and reverse_blocks[0]["words"] == ["السلام", "عليكم"])
no_semantic = sr.text_without_semantic(structure, {0: {0, 1, 2}})
check("roles: a NonStruct-only MCID has no semantic ancestor",
      len(no_semantic) == 1 and no_semantic[0]["mcid"] == 2)

# ---- roles: a heading inside a paragraph is the S2 defect (one /P cannot carry a title and a sentence)
def paragraph_heading_pdf():
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(200, 200))
    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    doc = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
    paragraph = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P")))
    heading = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/H2"), P=paragraph))
    heading["/K"] = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=0)
    body = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=1)
    paragraph["/K"] = [heading, body]
    doc["/K"] = paragraph
    root["/K"] = [doc]
    pdf.Root.StructTreeRoot = root
    return pdf, paragraph, body


heading_pdf, heading_paragraph, heading_body = paragraph_heading_pdf()
heading_problems = sr.paragraph_heading_problems(heading_pdf)
check("roles: a heading inside a /P is rejected",
      len(heading_problems) == 1 and heading_problems[0]["headings"] == ["/H2"],
      repr(heading_problems[:1]))
check("roles: the planted heading is named by the pure rule",
      any("1 paragraph(s) contain a heading" in problem
          for problem in sr.role_problems(semantic, roles_ok, Counter(), Counter(), 0,
                                          paragraph_headings=1)))
heading_paragraph["/K"] = heading_body
check("roles: a paragraph without a heading passes", not sr.paragraph_heading_problems(heading_pdf))


# ---- parent-tree: moving integers into /LBody must move their ParentTree entries too
def parent_tree_pdf():
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(200, 200))
    page.obj["/StructParents"] = 0
    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    doc = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
    lst = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/L"), P=doc))
    item = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/LI"), P=lst))
    body = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/LBody"),
                                                P=item, Pg=page.obj))
    body["/K"] = 0  # Chrome's bare-integer child
    item["/K"] = body
    lst["/K"] = item
    doc["/K"] = lst
    root["/K"] = [doc]
    array = pdf.make_indirect(pikepdf.Array([item]))  # the 2c defect: entry points at /LI, not /LBody
    root["/ParentTree"] = pdf.make_indirect(pikepdf.Dictionary(Nums=pikepdf.Array([0, array])))
    pdf.Root.StructTreeRoot = root
    return pdf, array, body, item


parent_pdf, parent_array, parent_body, parent_item = parent_tree_pdf()
wrong_parent = sr.parent_tree_problems(parent_pdf)
check("parent-tree: an integer's entry pointing at /LI is a mismatch",
      len(wrong_parent) == 1 and wrong_parent[0]["expected"] == "/LBody" and wrong_parent[0]["actual"] == "/LI",
      repr(wrong_parent[:1]))
parent_array[0] = parent_body
check("parent-tree: pointing the same entry at /LBody passes", not sr.parent_tree_problems(parent_pdf))
parent_array[0] = parent_item
check("parent-tree: the check bites by name through check_parent_tree",
      not sr.check_parent_tree(parent_pdf)["ok"] and "1 ParentTree mismatch" in sr.check_parent_tree(parent_pdf)["detail"])


def parent_tree_objr_pdf():
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(200, 200))
    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    doc = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
    link = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Link"), P=doc))
    annot = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/Annot"), Subtype=pikepdf.Name("/Link"),
                                                 Rect=pikepdf.Array([0, 0, 1, 1]), StructParent=1))
    objr = pikepdf.Dictionary(Type=pikepdf.Name("/OBJR"), Obj=annot)
    link["/K"] = objr
    doc["/K"] = [link]
    root["/K"] = [doc]
    root["/ParentTree"] = pdf.make_indirect(pikepdf.Dictionary(Nums=pikepdf.Array([1, link])))
    pdf.Root.StructTreeRoot = root
    return pdf, link, root


objr_pdf, objr_link, objr_root = parent_tree_objr_pdf()
check("parent-tree: an OBJR entry at its /Link element passes",
      not sr.parent_tree_problems(objr_pdf))
objr_other = objr_pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P")))
objr_root.ParentTree.Nums[1] = objr_other
objr_wrong = sr.parent_tree_problems(objr_pdf)
check("parent-tree: an OBJR entry pointing at another element is a mismatch",
      len(objr_wrong) == 1 and objr_wrong[0]["expected"] == "/Link" and objr_wrong[0]["actual"] == "/P",
      repr(objr_wrong[:1]))

# ---- annot-shared: §12.5.2 is one page per annotation; /P naming it is our project rule
def annotation_pdf(shared=False, with_p=True, p_page=0):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(200, 200))
    pdf.add_blank_page(page_size=(200, 200))
    annot = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/Annot"), Subtype=pikepdf.Name("/Link"),
        Rect=pikepdf.Array([10, 10, 60, 40]), F=4))
    if with_p:
        annot["/P"] = pdf.pages[p_page].obj
    if shared:
        pdf.pages[0].obj["/Annots"] = pikepdf.Array([annot])
        pdf.pages[1].obj["/Annots"] = pikepdf.Array([annot])
    else:
        for page in pdf.pages:
            own = pdf.make_indirect(pikepdf.Dictionary())
            for name, value in annot.items():
                own[name] = value
            if with_p:
                own["/P"] = page.obj
            page.obj["/Annots"] = pikepdf.Array([own])
    return pdf


clean_annots = annotation_pdf()
check("annot-shared: one object per page with its own /P passes",
      not sr.annotation_sharing_problems(clean_annots))
shared_annots = annotation_pdf(shared=True)
shared_problems = sr.annotation_sharing_problems(shared_annots)
check("annot-shared: one dictionary on two pages is rejected",
      len([row for row in shared_problems if row["kind"] == "shared"]) == 1,
      repr(shared_problems[:1]))
missing_p = annotation_pdf(with_p=False)
missing_problems = sr.annotation_sharing_problems(missing_p)
check("annot-shared: an annotation without /P is rejected",
      len([row for row in missing_problems if row["kind"] == "no-P"]) == 2, repr(missing_problems[:1]))
misstamped = annotation_pdf(shared=False, with_p=True, p_page=0)
misstamped.pages[1].obj["/Annots"][0]["/P"] = misstamped.pages[0].obj
wrong = [row for row in sr.annotation_sharing_problems(misstamped) if row["kind"] == "wrong-P"]
check("annot-shared: /P naming another page is rejected", len(wrong) == 1, repr(wrong))
check("annot-shared: the check bites by name through check_annotation_sharing",
      not sr.check_annotation_sharing(shared_annots)["ok"]
      and "shared annotation" in sr.check_annotation_sharing(shared_annots)["detail"])

# ---- actualtext-exact: the replacement carries the glyphs' punctuation and is a contiguous source segment
good_unit = {"actual": "وأن تؤرشف دهورا بغير خلل.", "painted": "وأن تؤرشف دهورا بغير خلل.",
             "page": 2, "mcid": 3}
check("actualtext-exact: matching punctuation and source passes",
      not sr.actualtext_exact_findings([good_unit], "… وأن تؤرشف دهورا بغير خلل. …"))
check("actualtext-exact: a dropped full stop is rejected",
      any(row["why"] == "punctuation differs" for row in
          sr.actualtext_exact_findings([{"actual": "… بغير خلل", "painted": "… بغير خلل.",
                                         "page": 2, "mcid": 3}], "… بغير خلل.")))
check("actualtext-exact: a dropped closing parenthesis is rejected",
      any(row["why"] == "punctuation differs" for row in
          sr.actualtext_exact_findings([{"actual": "… ٣٨٨", "painted": "… ٣٨٨)",
                                         "page": 12, "mcid": 42}], "… ٣٨٨)")))
check("actualtext-exact: an equal-punctuation string absent from the source is rejected",
      any(row["why"] == "not a contiguous source segment" for row in
          sr.actualtext_exact_findings([{"actual": "نص غير موجود", "painted": "نص غير موجود",
                                         "page": 3, "mcid": 7}], "نص آخر تمامًا")))
check("actualtext-exact: two spans claiming the same source comma are rejected",
      any(row["why"] == "overlaps the previous ActualText" for row in
          sr.actualtext_exact_findings(
              [{"actual": "كلمة،", "painted": "كلمة،", "page": 1, "mcid": 1},
               {"actual": "، كلمة", "painted": "، كلمة", "page": 1, "mcid": 2}],
              "كلمة، كلمة")))

# ---- header-artifact: the running header is a Pagination/Header artifact, never tagged text
header = "القسم الأول · الجذور والهوية"
other = "القسم الثاني · هندسة الخط"
clean_want = [header, header]
clean_got = [header, header]
check("header-artifact: painted Header artifacts matching the DOM pass",
      not sr.header_artifact_findings(clean_want, clean_got, []))
check("header-artifact: a missing Header artifact is rejected",
      any("not found as a Header artifact" in problem
          for problem in sr.header_artifact_findings(clean_want, [header], [])))
check("header-artifact: a Header artifact with the wrong words is missing and extra",
      any("not found" in problem for problem in
          sr.header_artifact_findings(clean_want, ["نص آخر", "نص آخر"], []))
      and any("no DOM" in problem for problem in
              sr.header_artifact_findings(clean_want, ["نص آخر", "نص آخر"], [])))
check("header-artifact: a header painted on the wrong page is rejected",
      any("wrong pages" in problem for problem in
          sr.header_artifact_findings([header, other], [other, header], [])))
check("header-artifact: a Header artifact without /Type /Pagination is rejected",
      any("without /Type /Pagination" in problem for problem in
          sr.header_artifact_findings(clean_want, clean_got, [], wrong_type=[5])))
check("header-artifact: a copy left in tagged content is rejected",
      any("still carries the running header" in problem
          for problem in sr.header_artifact_findings(clean_want, clean_got, [(5, 32, header)])))
check("header-artifact: two Header artifacts on one page are rejected",
      any("more than one Header artifact" in problem
          for problem in sr.header_artifact_findings(clean_want, clean_got, [], doubled=[5])))

# ---- direct annotation dictionaries are not 'shared' by their objgen (0, 0)
direct = pikepdf.new()
for _ in range(2):
    direct.add_blank_page(page_size=(200, 200))
for page in direct.pages:
    page.obj["/Annots"] = pikepdf.Array([pikepdf.Dictionary(
        Type=pikepdf.Name("/Annot"), Subtype=pikepdf.Name("/Link"),
        Rect=pikepdf.Array([10, 10, 60, 40]), P=page.obj)])
check("annot-shared: two direct dictionaries are not one shared object",
      not [row for row in sr.annotation_sharing_problems(direct) if row["kind"] == "shared"])

shared_fixture = annotation_pdf(shared=True)
clones = structure_repair.split_shared_annotations(shared_fixture)
check("annot-shared: the producer splits a shared object into one per page",
      clones == 1 and not [row for row in sr.annotation_sharing_problems(shared_fixture)
                           if row["kind"] == "shared"], "clones %d" % clones)

# ---- the header prune keeps a semantic owner and removes only its MCID
prune = pikepdf.new()
prune_page = prune.add_blank_page(page_size=(200, 200))
prune_root = prune.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
prune_doc = prune.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
paragraph = prune.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=prune_page.obj, MCID=0))
prune_doc["/K"] = paragraph
prune_root["/K"] = [prune_doc]
prune.Root.StructTreeRoot = prune_root
structure_repair._detach_mcid(prune, prune_page.obj, 0)
check("header prune: a semantic element keeps its identity and loses only the MCID",
      "/MCID" not in paragraph and paragraph.get("/S") == pikepdf.Name("/P"))

prune2 = pikepdf.new()
page2 = prune2.add_blank_page(page_size=(200, 200))
root2 = prune2.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
doc2 = prune2.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
group = prune2.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/NonStruct"), Pg=page2.obj,
    K=pikepdf.Array([0, 1])))
doc2["/K"] = group
root2["/K"] = [doc2]
prune2.Root.StructTreeRoot = root2
structure_repair._detach_mcid(prune2, page2.obj, 0)
check("header prune: a /NonStruct with a second child keeps that child",
      [int(kid) for kid in group.get("/K", [])] == [1])

prune3 = pikepdf.new()
page3 = prune3.add_blank_page(page_size=(200, 200))
root3 = prune3.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
doc3 = prune3.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
group3 = prune3.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/NonStruct"), Pg=page3.obj, MCID=0,
    K=pikepdf.Array([0, 1])))
doc3["/K"] = group3
root3["/K"] = [doc3]
prune3.Root.StructTreeRoot = root3
structure_repair._detach_mcid(prune3, page3.obj, 0)
check("header prune: a /NonStruct carrying the MCID loses the MCID, not the node",
      "/MCID" not in group3 and [int(kid) for kid in group3.get("/K", [])] == [1])

link = pikepdf.new()
link_page = link.add_blank_page(page_size=(200, 200))
link_root = link.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
link_doc = link.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
link_p = link.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=link_page.obj, P=link_doc))
mcr = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=link_page.obj, MCID=0)
link_span = link.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=link_page.obj, P=link_doc, K=mcr))
link_p["/K"] = link_span
link_doc["/K"] = link_p
link_root["/K"] = [link_doc]
link.Root.StructTreeRoot = link_root
check("parent-tree: a Span whose /P skips its actual parent is rejected",
      any(row["role"] == "/Span" for row in sr.parent_link_problems(link)))

missing = pikepdf.new()
missing_page = missing.add_blank_page(page_size=(200, 200))
missing_root = missing.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
missing_doc = missing.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document"), P=missing_root))
missing_p = missing.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=missing_page.obj, P=missing_doc))
missing_span = missing.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=missing_page.obj,
    K=pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=missing_page.obj, MCID=0)))
missing_p["/K"] = missing_span
missing_doc["/K"] = missing_p
missing_root["/K"] = [missing_doc]
missing.Root.StructTreeRoot = missing_root
check("parent-tree: a nested element with no /P is rejected",
      any(row["P"] is None for row in sr.parent_link_problems(missing)))
check("parent-tree: a PDF without StructTreeRoot returns no link problem",
      sr.parent_link_problems(pikepdf.new()) == [])

good = pikepdf.new()
good_page = good.add_blank_page(page_size=(200, 200))
good_root = good.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
good_doc = good.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document"), P=good_root))
good_p = good.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=good_page.obj, P=good_doc))
good_span = good.make_indirect(pikepdf.Dictionary(
    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=good_page.obj, P=good_p,
    K=pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=good_page.obj, MCID=0)))
good_p["/K"] = good_span
good_doc["/K"] = good_p
good_root["/K"] = [good_doc]
good.Root.StructTreeRoot = good_root
check("parent-tree: a fully correct tree returns no link problem",
      sr.parent_link_problems(good) == [])

top_missing = pikepdf.new()
top_page = top_missing.add_blank_page(page_size=(200, 200))
top_root = top_missing.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
top_doc = top_missing.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
top_doc["/K"] = []
top_root["/K"] = [top_doc]
top_missing.Root.StructTreeRoot = top_root
check("parent-tree: a top-level element with no /P is rejected",
      any(row["role"] == "/Document" and row["P"] is None for row in sr.parent_link_problems(top_missing)))

top_wrong = pikepdf.new()
wrong_page = top_wrong.add_blank_page(page_size=(200, 200))
wrong_root = top_wrong.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
wrong_doc = top_wrong.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Document")))
wrong_p = top_wrong.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=wrong_page.obj, P=wrong_doc))
wrong_doc["/P"] = wrong_p          # a child, not the StructTreeRoot
wrong_doc["/K"] = wrong_p
wrong_root["/K"] = [wrong_doc]
top_wrong.Root.StructTreeRoot = wrong_root
check("parent-tree: a top-level /P that is not the StructTreeRoot is rejected",
      any(row["role"] == "/Document" for row in sr.parent_link_problems(top_wrong)))

edges = page_text.edge_mcids({0: [9, 1, 2, 3, 4, 5]}, {0: {1, 2, 3, 4, 5}})
check("header edges: a raw non-text MCID does not displace the text edge",
      3 in edges[0] and 9 not in edges[0])
edges = page_text.edge_mcids({0: [9, 10, 11, 1, 2, 3, 7, 8, 12, 13, 14, 15]},
                             {0: {1, 2, 3, 7, 8, 12, 13, 14, 15}})
check("header edges: the text edge survives several untagged MCIDs before the header",
      3 in edges[0] and not ({9, 10, 11} & edges[0]))
header = "Header One"
edge = page_text.edge_mcids({0: [9, 10, 11, 2, 5, 6, 7, 8]}, {0: {2, 5, 6, 7, 8}})
check("header-artifact: a tagged copy behind untagged MCIDs is still found",
      sr.tagged_header_copies({0: {2: header}}, edge, {" ".join(sr.words(header))})
      == [(1, 2, " ".join(sr.words(header)))])

# ---- ltr-runs: an RTL final period sits at the visual line edge before a sentence-final LTR run.
_ltr = verify_pdf._assigned_occurrences(
    [".Arabic-Indic digits ىلوألا دوكينوي يمسيو .ملاعلا ىلإ تلقتنا اهنمو"], ["Arabic-Indic digits"])
check("ltr-runs: edge sentence punctuation does not hide an LTR segment", _ltr["Arabic-Indic digits"] == 1)
_ltr = verify_pdf._assigned_occurrences(["xes-ecaraxe"], ["axe"])
check("ltr-runs: an LTR segment inside a larger token is still rejected", _ltr["axe"] == 0)
_ltr = verify_pdf._assigned_occurrences(["PD", "F"], ["PDF"])
check("ltr-runs: an LTR segment in a split token is still rejected", _ltr["PDF"] == 0)
_ltr = verify_pdf._assigned_occurrences(["PDF/A-3b"], ["PDF"])
check("ltr-runs: an internal slash still keeps PDF out of PDF/A-3b", _ltr["PDF"] == 0)
_ltr = verify_pdf._assigned_occurrences(["pdf.js"], ["pdf"])
check("ltr-runs: an internal dot still keeps pdf out of pdf.js", _ltr["pdf"] == 0)
_source_text = verify_pdf.source_text
verify_pdf.source_text = lambda: '<body><bdi dir="ltr">&rlm;HTML</bdi> <bdi dir="ltr">PyMuPDF</bdi></body>'
try:
    check("ltr-runs: a direction mark in the source is not part of the segment",
          verify_pdf.source_ltr_segments() == ["HTML", "PyMuPDF"])
finally:
    verify_pdf.source_text = _source_text

# ---- block-text + block-granularity: every block role is guarded, not /P alone (x-ray 2026-12-23).
# A source block that turns into a list item or a heading must not leave the guard the moment its role
# changes. Each mutation below is named and held to the check that must name it.
_clean_blocks = {"/P": [("الحرف", "المقلوب", "في", "المصدر")]}
check("block-text: the clean block passes",
      sr.block_text_problems(_clean_blocks, _clean_blocks) == [])

_swapped_p = {"/P": [("الحرف", "في", "المقلوب", "المصدر")]}
check("mutation: swapping two children inside a /P fails block-text",
      any(p.startswith("/P ") for p in sr.block_text_problems(_clean_blocks, _swapped_p)))

_lbl_lbody_source = {"/Lbl": [("٣",)], "/LBody": [("الرسم", "بالترتيب", "البصري")]}
_lbl_lbody_swapped = {"/Lbl": [("الرسم", "بالترتيب", "البصري")], "/LBody": [("٣",)]}
_swap_problems = sr.block_text_problems(_lbl_lbody_source, _lbl_lbody_swapped)
check("mutation: swapping /Lbl and /LBody fails block-text",
      any(p.startswith("/Lbl ") for p in _swap_problems)
      and any(p.startswith("/LBody ") for p in _swap_problems))

_two_chips_source = {"/LI": [("خمسة", "قراء"), ("صفر", "بكسل", "تغير"), ("٤٢", "فحصا")]}
_two_chips_tree = {"/P": [("خمسة", "قراء", "صفر", "بكسل", "تغير", "٤٢", "فحصا")]}
check("mutation: two chips merged into one /P fail block-granularity",
      any("merges" in p for p in sr.block_granularity_problems(_two_chips_source, _two_chips_tree)))
check("mutation: two chips merged into one /P also fail block-text",
      any(p.startswith("/LI ") for p in sr.block_text_problems(_two_chips_source, _two_chips_tree)))

_card_source = {"/LI": [("٨١٪", "كلمات", "مقطوعة")]}
_card_split = {"/P": [("٨١٪",), ("كلمات", "مقطوعة")]}
check("mutation: a card number separated from its caption fails block-granularity",
      any("split" in p for p in sr.block_granularity_problems(_card_source, _card_split)))
check("mutation: a card number separated from its caption also fails block-text",
      any(p.startswith("/LI ") for p in sr.block_text_problems(_card_source, _card_split)))
check("block-granularity: the clean list passes",
      sr.block_granularity_problems(_card_source, {"/LI": [("٨١٪", "كلمات", "مقطوعة")],
                                                   "/LBody": [("٨١٪", "كلمات", "مقطوعة")]}) == [])

# The most important one: the page-17 footer line as PR #103 found it — the Latin runs re-ordered by the
# raw reader, hidden by a declared reader limit until the printed page was compared with the source.
# Reverting the line to that shape must fail the block comparison WITH the limits the gate really loads:
# a mutation that skips them stays green while the old exception is put back in the file.
_page17_source = ("وُلد", "بهذه", "السلسلة", "HTML", "Chrome", "PyMuPDF", "بلا", "أدوات", "نشر", "تجارية")
_page17_before_103 = ("HTML", "وُلد", "بهذه", "السلسلة", "Chrome", "بلا", "أدوات", "نشر", "تجارية", "PyMuPDF")
for _spec in ("report_spec", "report_print_spec"):
    check("mutation: restoring the page-17 line to its pre-PR-103 order fails block-text (%s limits)" % _spec,
          any(p.startswith("/P ") for p in sr.block_text_problems(
              {"/P": [_page17_source]}, {"/P": [_page17_before_103]}, sr.paragraph_limits(_spec))))


# The one reading-order exception that may exist: the TOC row «المطابقة: PDF/A-3b». Any other entry, in any
# document, needs the reviewer's written decision — and then this control changes with it, in the same diff.
_TOC_ROW = ["٥", "المطابقة", "PDF", "A", "3b", "١٣"]


def _only_the_toc_row(declared):
    return all(entry["source"] == _TOC_ROW for entries in declared.values() for entry in entries)


with open(sr.PARAGRAPH_LIMITS_PATH, encoding="utf-8") as _handle:
    _declared_limits = json.load(_handle)
check("the declared reading-order exceptions are the TOC row and nothing else",
      _only_the_toc_row(_declared_limits))
_old_exception = {"source": list(_page17_source), "tree": list(_page17_before_103), "why": "pre-#103"}
_reinstated = {**_declared_limits, "report_spec": _declared_limits["report_spec"] + [_old_exception]}
check("mutation: reinstating the old page-17 exception is refused", not _only_the_toc_row(_reinstated))
check("...and that exception is what would have hidden the line",
      sr.block_text_problems({"/P": [_page17_source]}, {"/P": [_page17_before_103]},
                             _reinstated["report_spec"]) == [])
check("block-text: the healthy page-17 line passes",
      sr.block_text_problems({"/P": [_page17_source]}, {"/P": [_page17_source]}) == [])

# the numbered list: the attribute is required by the gate, and deleting it is caught.
def _numbered_tree(label, numbering, wrap=False):
    pdf = pikepdf.new()
    pdf.add_blank_page()

    def element(role, **extra):
        return pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name(role), **extra))

    lbl, body = element("/Lbl", ActualText=pikepdf.String(label)), element("/LBody", ActualText=pikepdf.String("متن"))
    item = element("/LI", K=pikepdf.Array([lbl, body]))
    lbl["/P"] = body["/P"] = item
    holder = element("/Div", K=pikepdf.Array([item])) if wrap else None
    listing = element("/L", K=pikepdf.Array([holder if wrap else item]))
    item["/P"] = holder if wrap else listing
    if wrap:
        holder["/P"] = listing
    if numbering:
        listing["/A"] = pikepdf.Array([pikepdf.Dictionary(O=pikepdf.Name("/List"),
                                                          ListNumbering=pikepdf.Name(numbering))])
    pdf.Root["/StructTreeRoot"] = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot"),
                                                                       K=pikepdf.Array([listing])))
    return pdf


check("numbering: a numbered list with /Decimal passes", sr.numbering_problems(_numbered_tree("١", "/Decimal"), {}) == [])
check("numbering mutation: deleting ListNumbering fails", bool(sr.numbering_problems(_numbered_tree("١", None), {})))
check("numbering mutation: /Disc on a numbered list fails", bool(sr.numbering_problems(_numbered_tree("١", "/Disc"), {})))
check("numbering: a wrapped item (/L → /Div → /LI) is still required to be /Decimal",
      bool(sr.numbering_problems(_numbered_tree("١", None, wrap=True), {})))
check("numbering: a label «١.» is a number too", bool(sr.numbering_problems(_numbered_tree("١.", None), {})))
check("numbering: a bulleted list is left alone", sr.numbering_problems(_numbered_tree("•", "/Disc"), {}) == [])
check("dom-blocks: an item with no body text is no /LBody run",
      sr.dom_blocks('<ul><li><span data-list-label>١</span></li></ul>')["/LBody"] == [])


# mark-position measures, but a reader that did not run is named and the row is not a PASS.
_real_load = readers_module.load


def _load_failing(name):
    if name == "mupdf":
        raise RuntimeError("planted")
    return type("Reader", (), {"pages_many": staticmethod(lambda paths: [["٥٠٪"] for _ in paths])})


readers_module.load = _load_failing
try:
    _row = sr.check_mark_position("unused.pdf", "<p>٥٠٪</p>")
finally:
    readers_module.load = _real_load
check("mark-position mutation: a failed reader is named and the check is not a PASS",
      _row["ok"] is False and "required reader failed: mupdf" in _row["detail"])


# label-position through the check itself, with planted readers: its verdict is what the gate prints.
_LABELLED = "<ol><li><span data-list-label>٢</span> القارئ يعكس المجموعة فيصل الأتمتة</li></ol>"
_OUTSIDE, _INSIDE = "٢ القارئ يعكس المجموعة فيصل الأتمتة", "القارئ يعكس ٢ المجموعة فيصل الأتمتة"


def _label_row(text, failing=None):
    def load(name):
        if name == failing:
            raise RuntimeError("planted")
        return type("Reader", (), {"pages_many": staticmethod(lambda paths: [[text] for _ in paths])})

    readers_module.load = load
    try:
        return sr.check_label_position("unused.pdf", _LABELLED, spec="a_spec_with_no_declaration")
    finally:
        readers_module.load = _real_load


check("label-position: a number before its sentence passes", _label_row(_OUTSIDE)["ok"] is True)
check("label-position mutation: a number inside its sentence is not a PASS", _label_row(_INSIDE)["ok"] is False)
_row = _label_row(_OUTSIDE, failing="mupdf")
check("label-position mutation: a failed reader is named and the check is not a PASS",
      _row["ok"] is False and "required reader failed: mupdf" in _row["detail"])
check("numbering is part of roles", any("ListNumbering" in problem for problem in sr.check_roles(
    _numbered_tree("١", None), "<p>x</p>")["data"].get("problems", [])))


# property-based: shuffle the children of any block; every order that changes the word sequence must fail.
_rng = random.Random(20261223)
_property_words = ("وُلد", "بهذه", "السلسلة", "HTML", "Chrome", "PyMuPDF", "بلا", "أدوات")
_property_misses = []
for _role in sr.BLOCK_ROLES:
    for _attempt in range(8):
        _shuffled = list(_property_words)
        _rng.shuffle(_shuffled)
        if tuple(_shuffled) == _property_words:
            continue
        if not any(p.startswith(_role + " ")
                   for p in sr.block_text_problems({_role: [_property_words]}, {_role: [tuple(_shuffled)]})):
            _property_misses.append((_role, " ".join(_shuffled)))
check("property: any shuffled block whose word sequence changes fails block-text",
      not _property_misses, str(_property_misses[:2]))

_markup = ('<div role="list"><div role="listitem"><span data-list-label>٤</span>'
           '<span>نص الشرح</span></div></div>')
_dom = sr.dom_blocks(_markup)
check("dom-blocks: a declared label splits the item into /Lbl and /LBody",
      _dom["/Lbl"] == [("٤",)] and _dom["/LBody"] == [("نص", "الشرح")]
      and _dom["/LI"] == [("٤", "نص", "الشرح")])
check("concatenates: one run is not a merge, two runs are",
      not sr._concatenates(("أ", "ب", "ج"), [("أ", "ب", "ج")])
      and sr._concatenates(("أ", "ب", "ج"), [("أ",), ("ب", "ج")]))

if FAILED:
    print("\n%d check(s) failed: %s" % (len(FAILED), ", ".join(FAILED)))
    raise SystemExit(1)
print("\nall screen-reader check defects were caught")
