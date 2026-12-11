#!/usr/bin/env python3
"""End-to-end guard: postprocess.merge_reversed_regions actually merges a page, and leaves
an array of /Contents untouched by name (the experiment refuses that shape).

Run: .venv/bin/python scripts/test_postprocess_reversed.py
"""
import os
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

import pikepdf  # noqa: E402
import postprocess  # noqa: E402

HEAD = b"/NonStruct << /MCID 1 >> BDC\nBT\n"
TAIL = b"ET\nEMC\n"
REV = b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 100 200 Tm\n<0041> Tj\nEMC\n"
REV2 = b"/ReversedChars BMC\n/F1 12 Tf\n1 0 0 -1 120 200 Tm\n<0042> Tj\nEMC\n"
BETWEEN = b"<0043> Tj\n"


def page_with(content: bytes):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(300, 300))
    pdf.pages[0].Contents = pdf.make_stream(content)
    return pdf


def count(pdf) -> int:
    contents = pdf.pages[0].obj.get("/Contents")
    if isinstance(contents, pikepdf.Array):
        return sum(s.read_bytes().count(b"/ReversedChars") for s in contents)
    return contents.read_bytes().count(b"/ReversedChars")


def apply_merges() -> bool:
    """The real `postprocess.apply` path, with the unrelated stage-5 work stubbed out.

    If the `merge_reversed_regions(pdf)` call site is deleted, the saved file still has two
    runs and this returns False — the unit test on `merge_reversed_regions` cannot see that.
    """
    pdf = page_with(HEAD + REV + REV2 + TAIL)
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.pdf")
        dst = os.path.join(tmp, "out.pdf")
        features = os.path.join(tmp, "features.toml")
        pdf.save(src)
        open(features, "w", encoding="utf-8").write("[features]\n")
        noop = mock.Mock(return_value=None)
        with mock.patch.object(postprocess, "model_boundary", return_value=[]), \
             mock.patch.object(postprocess, "split_shared_annotations", noop), \
             mock.patch.object(postprocess, "normalise", noop), \
             mock.patch.object(postprocess, "feature_bidi_space", noop), \
             mock.patch.object(postprocess, "feature_structure_semantics", noop), \
             mock.patch.object(postprocess, "feature_header_artifact", noop), \
             mock.patch.object(postprocess, "feature_actualtext", noop), \
             mock.patch.object(postprocess, "feature_pdfua", noop):
            postprocess.apply(src, dst, profile="web", features_path=features)
        with pikepdf.open(dst) as out:
            return count(out) == 1


def main() -> int:
    bad = 0

    pdf = page_with(HEAD + REV + REV2 + TAIL)
    postprocess.merge_reversed_regions(pdf)
    ok = count(pdf) == 1
    print(f"{'PASS' if ok else 'FAIL'} call site merges a real page: {count(pdf)} run(s)")
    bad += not ok

    pdf = page_with(HEAD + REV + BETWEEN + REV2 + TAIL)
    postprocess.merge_reversed_regions(pdf)
    ok = count(pdf) == 2
    print(f"{'PASS' if ok else 'FAIL'} call site refuses a Tj between runs: {count(pdf)} run(s)")
    bad += not ok

    pdf = page_with(HEAD + REV + REV2 + TAIL)
    pdf.pages[0].Contents = pikepdf.Array([pdf.pages[0].Contents, pdf.make_stream(b"")])
    before = count(pdf)
    postprocess.merge_reversed_regions(pdf)
    contents = pdf.pages[0].obj.get("/Contents")
    ok = isinstance(contents, pikepdf.Array) and len(contents) == 2 and count(pdf) == before
    print(f"{'PASS' if ok else 'FAIL'} call site skips a /Contents array by name")
    bad += not ok

    ok = apply_merges()
    print(f"{'PASS' if ok else 'FAIL'} postprocess.apply() itself merges the page")
    bad += not ok

    print("POSTPROCESS REVERSED TESTS PASSED" if not bad else f"POSTPROCESS REVERSED TESTS FAILED — {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
