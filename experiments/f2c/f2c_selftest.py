#!/usr/bin/env python3
"""Self-tests for the F2C probe: the gate bites, the locator finds two blocks, the anchor is blank.

These are deliberately small. The probe is an experiment, but a gate that cannot fail and a
locator that finds one block are the two ways this report could certify nothing.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PROJ), str(Path(__file__).resolve().parent)]

import pikepdf  # noqa: E402

import f2c_common as C  # noqa: E402
import f2c_measure as M  # noqa: E402

WORK = Path(os.path.expanduser("~/.hermes/cache/scratch/f2c/f2c-work"))


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if not ok:
        raise SystemExit(1)


def test_two_seller_blocks() -> None:
    for name in ("L1", "L2"):
        pdf = WORK / name / "base.pdf"
        if not pdf.exists():
            continue
        with pikepdf.open(str(pdf)) as doc:
            page = doc.pages[0]
            fonts = C.PageFonts(page)
            blocks = C.find_seller_blocks(page, fonts)
        check(f"two seller blocks · {name}", len(blocks) == 2, f"found {len(blocks)}")


def test_anchor_mapping() -> None:
    pdf = WORK / "L1" / "base.pdf"
    if not pdf.exists():
        return
    with pikepdf.open(str(pdf)) as doc:
        page = doc.pages[0]
        C.clone_anchor_font(doc, page, source="/F4")
        clone = page["/Resources"]["/Font"][C.ANCHOR_FONT]
        umap = C.unicode_map(clone)
        w, dw = C.widths(clone)
    check("anchor maps to U+200E", umap.get(C.ANCHOR_CODE) == "\u200e", repr(umap.get(C.ANCHOR_CODE)))
    check("anchor width is 0", w.get(C.ANCHOR_CODE, dw) == 0, str(w.get(C.ANCHOR_CODE, dw)))


def test_gate_bites() -> None:
    src = WORK / "L1" / "base.pdf"
    if not src.exists():
        return
    dst = WORK / "selftest-gate-bite.pdf"
    with pikepdf.open(str(src)) as doc:
        page = doc.pages[0]
        raw = page["/Contents"].read_bytes()
        m = list(C.BLOCK_RE.finditer(raw))[0]
        body = m.group(0)
        # Shift the block's first Tm x by 1 pt: the gate must see ink move.
        body2, n = re.subn(rb"(1 0 0 -1 )([0-9.]+)( [0-9.]+ Tm)", lambda g: g.group(1) + ("%.4f" % (float(g.group(2)) + 1)).encode() + g.group(3), body, count=1)
        if n != 1:
            raise SystemExit("the first Tm was not found; the bite test would measure nothing")
        page["/Contents"].write(raw[:m.start()] + body2 + raw[m.end():])
        doc.save(str(dst))
    check("render gate moves on a 1 pt shift", C.render_sha(str(src)) != C.render_sha(str(dst)))


def test_reader_windows() -> None:
    synthetic = "intro\nTest Company | شركة اختبار\naddress Test Street | شارع\nTest Company | شركة اختبار\nend"
    windows = M.seller_windows(synthetic)
    check("two seller windows, address excluded", len(windows) == 2 and all("Street" not in w for w in windows),
          repr(windows))


def main() -> int:
    test_two_seller_blocks()
    test_anchor_mapping()
    test_gate_bites()
    test_reader_windows()
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
