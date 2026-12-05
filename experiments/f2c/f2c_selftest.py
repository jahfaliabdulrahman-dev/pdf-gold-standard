#!/usr/bin/env python3
"""Self-tests for the F2C probe: the gate bites, the locator finds two blocks, the anchor is blank.

These are deliberately small. The probe is an experiment, but a gate that cannot fail and a
locator that finds one block are the two ways this report could certify nothing.

A missing fixture is a FAILURE, not a skip: a green self-test on an empty checkout is worse than
a red one. `--work` is shared with the probe so the two cannot silently test different trees.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(PROJ / "scripts"), str(Path(__file__).resolve().parent)]

import pikepdf  # noqa: E402

import f2c_common as C  # noqa: E402
import f2c_lever1 as L1  # noqa: E402
import f2c_measure as M  # noqa: E402
import f2c_probe as P  # noqa: E402
import f2c_report as R  # noqa: E402

RUN = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global RUN
    RUN += 1
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not ok:
        raise SystemExit(1)


def require(path: Path) -> Path:
    if not path.exists():
        raise SystemExit(f"missing fixture {path}; run f2c_probe.py --work {path.parents[1]} first")
    return path


def test_two_seller_blocks(work: Path) -> None:
    for name in ("L1", "L2"):
        pdf = require(work / name / "base.pdf")
        with pikepdf.open(str(pdf)) as doc:
            page = doc.pages[0]
            fonts = C.PageFonts(page)
            blocks = C.find_seller_blocks(doc, page, fonts)
        check(f"two seller blocks · {name}", len(blocks) == 2, f"found {len(blocks)}")


def test_anchor_mapping(work: Path) -> None:
    pdf = require(work / "L1" / "base.pdf")
    with pikepdf.open(str(pdf)) as doc:
        page = doc.pages[0]
        fonts = C.PageFonts(page)
        blocks = C.find_seller_blocks(doc, page, fonts)
        font_name = next(iter({g.font for _i, _m, glyphs in blocks for g in glyphs}))
        used = {g.code for _i, _m, glyphs in blocks for g in glyphs}
        code = C.choose_anchor_code(fonts.font(font_name), used)
        blank = C.glyph_is_blank(fonts.font(font_name), code)
        gid = C.cid_to_gid(fonts.font(font_name), code)
        C.clone_anchor_font(doc, page, source=font_name, code=code)
        clone = page["/Resources"]["/Font"][C.ANCHOR_FONT]
        umap = C.unicode_map(clone)
        w, dw = C.widths(clone)
    check("anchor is a blank zero-width GID", blank and w.get(code, dw) == 0,
          f"CID {code:#06x} -> GID {gid} width={w.get(code, dw)}")
    check("anchor CID maps to a non-.notdef GID", gid not in (None, 0), str(gid))
    with pikepdf.open(str(pdf)) as doc2:
        page2 = doc2.pages[0]
        fonts2 = C.PageFonts(page2)
        alt = C.choose_anchor_code(fonts2.font(font_name), used | {code})
        try:
            C.clone_anchor_font(doc2, page2, source=font_name, code=0x0003)
        except RuntimeError:
            refused = True
        else:
            refused = False
    check("anchor selection skips a used CID", alt != code, f"used {code:#06x} -> {alt:#06x}")
    check("clone refuses a non-blank CID", refused)
    check("anchor maps to U+200E", umap.get(code) == "\u200e", repr(umap.get(code)))


def test_gate_bites(work: Path) -> None:
    src = require(work / "L1" / "base.pdf")
    dst = work / "selftest-gate-bite.pdf"
    with pikepdf.open(str(src)) as doc:
        page = doc.pages[0]
        raw = page["/Contents"].read_bytes()
        m = list(C.BLOCK_RE.finditer(raw))[0]
        body = m.group(0)
        # Shift the block's first Tm x by 1 pt: the gate must see ink move.
        body2, n = re.subn(rb"(1 0 0 -1 )([0-9.]+)( [0-9.]+ Tm)",
                           lambda g: g.group(1) + ("%.4f" % (float(g.group(2)) + 1)).encode() + g.group(3),
                           body, count=1)
        if n != 1:
            raise SystemExit("the first Tm was not found; the bite test would measure nothing")
        page["/Contents"].write(raw[:m.start()] + body2 + raw[m.end():])
        doc.save(str(dst))
    check("render gate moves on a 1 pt shift", C.render_sha(str(src)) != C.render_sha(str(dst)))
    with pikepdf.open(str(src)) as doc:
        base_readers = {"pdfium": {"lines": [0, 16]}}
    entry = P._entry("L1", {"pdf": str(dst), "blocks": []},
                     C.render_sha(str(src)), P.L1_TEXT, True, base_readers)
    check("probe refuses a MOVED lever before readout",
          entry.get("pixel_same") is False and "measure" not in entry and "stopped" in entry,
          repr({k: entry.get(k) for k in ("pixel_same", "measure", "stopped")})[:160])


def test_reader_windows() -> None:
    synthetic = ("intro\nTest Company | شركة اختبار\naddress Test Street | شارع\n"
                 "Test Company | شركة اختبار\nend")
    windows = M.seller_windows(synthetic)
    check("two seller windows, address excluded",
          len(windows) == 2 and all("Street" not in w for w in windows), repr(windows))
    merged = "Test Company | شركة اختبار Buyer Est | مؤسسة المشتري\naddress"
    merged_windows = M.seller_windows(merged)
    check("buyer-merged window is kept literal", any("Buyer" in w for w in merged_windows),
          repr(merged_windows))
    fragments = "intro\nTest Company\nشركة اختبار\nend"
    fragment_windows = M.seller_windows(fragments)
    check("split Arabic fragment is joined to its Latin line",
          len(fragment_windows) == 1 and "شركة" in fragment_windows[0], repr(fragment_windows))
    check("a half-fixed line is not exact",
          C.verdict(["شركة اختبار | Test Company", "garbage"], "شركة اختبار | Test Company") != "exact")
    check("three fragments are not exact",
          C.verdict(["a", "b", "c"], "شركة اختبار | Test Company") == "wrong-count")
    check("a line split at the pipe is fragmented, not exact",
          C.verdict(["شركة اختبار |\nTest Company", "شركة اختبار |\nTest Company"],
                    "شركة اختبار | Test Company") == "fragmented")
    check("two identical windows on adjacent lines are a duplicate, not exact",
          C.verdict(["شركة اختبار | Test Company", "شركة اختبار | Test Company"],
                    "شركة اختبار | Test Company", window_lines=[10, 11]) == "duplicate")
    check("a duplicate header at a non-base line is not exact",
          C.verdict(["شركة اختبار | Test Company", "شركة اختبار | Test Company"],
                    "شركة اختبار | Test Company", window_lines=[0, 5],
                    expected_lines=[0, 16]) == "wrong-occurrence")
    check("the base header/card lines are accepted",
          C.verdict(["شركة اختبار | Test Company", "شركة اختبار | Test Company"],
                    "شركة اختبار | Test Company", window_lines=[0, 16],
                    expected_lines=[0, 16]) == "exact")


def test_parser_fails_loudly(work: Path) -> None:
    pdf = require(work / "L1" / "base.pdf")
    with pikepdf.open(str(pdf)) as doc:
        page = doc.pages[0]
        fonts = C.PageFonts(page)
        block = list(C.BLOCK_RE.finditer(page["/Contents"].read_bytes()))[0].group(0)
        try:
            C.glyphs_in_block(doc, block.replace(b"BT\n", b"BT\nq\n", 1), fonts)
        except C.UnsupportedContent:
            failed = True
        else:
            failed = False
    check("unmodelled operator raises instead of being skipped", failed)


def test_unicode_is_canonical(work: Path) -> None:
    pdf = require(work / "L1" / "base.pdf")
    with pikepdf.open(str(pdf)) as doc:
        page = doc.pages[0]
        fonts = C.PageFonts(page)
        blocks = C.find_seller_blocks(doc, page, fonts)
        font_name = next(iter({g.font for _i, _m, glyphs in blocks for g in glyphs}))
        umap = C.unicode_map(fonts.font(font_name))
    check("canonical ToUnicode has no codespace-range artefact", 0 not in umap and 0xFFFF not in umap,
          f"entries={len(umap)}")
    check("canonical ToUnicode has the visible space", umap.get(0x0003) == " ", repr(umap.get(0x0003)))


def test_report_renders_stopped(work: Path) -> None:
    results_path = PROJ / "experiments" / "f2c" / "results.json"
    if not results_path.exists():
        raise SystemExit("missing results.json; run the probe first")
    results = json.loads(results_path.read_text())
    doc = results["docs"]["L1"]
    doc["levers"]["lever1"] = {"pdf": "work/L1/lever1.pdf", "blocks": [],
                               "pixel_same": False, "stopped": "pixel changed: selftest"}
    tmp_json = work / "selftest-results.json"
    tmp_html = work / "selftest-report.html"
    tmp_json.write_text(json.dumps(results, ensure_ascii=False))
    R.build(tmp_json, work, tmp_html)
    rendered = tmp_html.read_text()
    check("report renders a MOVED lever as STOPPED", "STOPPED" in rendered)
    check("report names the measured commit", str(results["meta"].get("commit")) in rendered)
    results["meta"]["full_success"] = True
    tmp2 = work / "selftest-results-claim.json"
    tmp2.write_text(json.dumps(results, ensure_ascii=False))
    R.build(tmp2, work, tmp_html)
    check("report derives full_success instead of trusting meta", "الشرط تحقق" not in tmp_html.read_text())


def test_success_predicate(work: Path) -> None:
    results = json.loads((PROJ / "experiments" / "f2c" / "results.json").read_text())
    order = tuple(results["meta"]["readers"])
    for name in ("L1", "L2"):
        doc = results["docs"][name]
        for reader in order:
            base = doc["base"]["measure"]["readers"][reader]
            base["status"] = "ok"
            base["lines"] = [0, 16]
            base["windows"] = [doc["expected"], doc["expected"]]
        doc["base"]["verapdf"] = {"ua1": {"count": 0}, "3b": {"count": 0}}
        entry = doc["levers"]["lever1"]
        entry["pixel_same"] = True
        entry["measure"] = {"readers": {}}
        entry["verapdf"] = {"ua1": {"count": 0}, "3b": {"count": 0}}
        for reader in order:
            entry["measure"]["readers"][reader] = {
                "status": "ok", "lines": [0, 16],
                "windows": [doc["expected"], doc["expected"]]}
    check("one lever on both documents is full success", R._derived_full_success(results, order))
    results["docs"]["L2"]["levers"]["lever1"]["measure"]["readers"]["pdfium"]["windows"] = ["x", "x"]
    check("one document alone is not full success", not R._derived_full_success(results, order))
    results["docs"]["L2"]["levers"]["lever1"]["measure"]["readers"]["pdfium"]["windows"] = [
        results["docs"]["L2"]["expected"], results["docs"]["L2"]["expected"]]
    results["docs"]["L1"]["base"]["verapdf"]["ua1"]["count"] = 1
    check("a failing base veraPDF is not full success", not R._derived_full_success(results, order))
    results["docs"]["L1"]["base"]["verapdf"]["ua1"]["count"] = 0
    results["docs"]["L1"]["base"]["measure"]["readers"]["pdfium"]["status"] = "error"
    check("an unmeasured base reader is not full success", not R._derived_full_success(results, order))


def test_dirty_rule() -> None:
    check("dirty ignores the two generated artifacts",
          not P._dirty(" M experiments/f2c/results.json\n M experiments/f2c/report.html"))
    check("dirty catches another tracked report",
          P._dirty(" M docs/pdfium-arabic-fields/31-final-report.html"))


def test_inherited_resources(work: Path) -> None:
    src = require(work / "L1" / "base.pdf")
    inherited = work / "selftest-inherited.pdf"
    out = work / "selftest-inherited-lever1.pdf"
    with pikepdf.open(str(src)) as doc:
        page = doc.pages[0]
        page["/Parent"]["/Resources"] = page["/Resources"]
        del page["/Resources"]
        doc.save(str(inherited))
    L1.run(str(inherited), str(out))
    check("lever1 writes the anchor into inherited /Resources", out.exists())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="~/.hermes/cache/scratch/f2c/f2c-work")
    args = ap.parse_args(argv)
    work = Path(os.path.expanduser(args.work))
    test_two_seller_blocks(work)
    test_anchor_mapping(work)
    test_gate_bites(work)
    test_reader_windows()
    test_parser_fails_loudly(work)
    test_unicode_is_canonical(work)
    test_report_renders_stopped(work)
    test_inherited_resources(work)
    test_success_predicate(work)
    test_dirty_rule()
    print(f"ALL PASS ({RUN} checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
