#!/usr/bin/env python3
"""Mutation controls for the reading-copy QR guard: every defect must FAIL by name.

The clean fixture is a tiny one-page PDF with a real vector QR (segno matrix -> page paths) and a
real URI link; the guard's QR checks use zxingcpp on a 150 dpi render, exactly like the production
guard. `mut-preview-fffc` injects U+FFFC into the Preview selection output on the QR page (the guard's
planted Preview defect; independent of the PDFKit version on the runner, since macOS 15.8 and 27.3
differ in when they emit it).
"""
import os
import sys
import tempfile
import types

import pymupdf
import segno

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (HERE, ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)
import check_reading_copy_qr as guard  # noqa: E402
import nav_spec  # noqa: E402

BASE = "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/"
GOOD_URL = f"{BASE}{nav_spec.RELEASE_TAG}/guide-reading-copy.epub"
OLD_URL = f"{BASE}v0.0.0/guide-reading-copy.epub"
LATEST_URL = f"{BASE}latest/guide-reading-copy.epub"
TEXT = "clean-text"


def fixture_spec(url=GOOD_URL, tag=nav_spec.RELEASE_TAG):
    return types.SimpleNamespace(
        __name__="nav_spec",
        RELEASE_TAG=tag,
        READING_COPY_URL=url,
        READING_COPY_PAGE=0,
        READING_COPY_TEXT=TEXT,
    )


def make_fixture(path, qr_url=GOOD_URL, link_url=GOOD_URL, *, qr=True):
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=300)
    if qr:
        matrix = segno.make(qr_url, error="m").matrix
        n = len(matrix)
        border = 2
        total = n + 2 * border
        x0 = y0 = 50.0
        size = 150.0
        cell = size / total
        page.draw_rect(pymupdf.Rect(x0, y0, x0 + size, y0 + size), color=None, fill=(1, 1, 1))
        for row, values in enumerate(matrix):
            for col, dark in enumerate(values):
                if dark:
                    page.draw_rect(
                        pymupdf.Rect(x0 + (col + border) * cell, y0 + (row + border) * cell,
                                     x0 + (col + border + 1) * cell, y0 + (row + border + 1) * cell),
                        color=None, fill=(0, 0, 0))
    page.insert_text((50, 30), TEXT, fontsize=12, fontname="helv")
    if link_url:
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 50, 200, 200),
                          "uri": link_url})
    doc.save(path)
    doc.close()


def failed_names(pdf, spec=None, guide_version=None):
    spec = spec if spec is not None else fixture_spec()
    guide_version = guide_version or nav_spec.GUIDE_VERSION
    rows = guard.evaluate(pdf, spec, guide_version=guide_version)
    return [name for name, ok, _ in rows if not ok]


def main() -> int:
    cases = []
    with tempfile.TemporaryDirectory(prefix="qr-guard-") as tmp:
        clean = os.path.join(tmp, "clean.pdf")
        make_fixture(clean)
        clean_failed = failed_names(clean)
        print(("PASS " if not clean_failed else "FAIL ") + "clean-fixture — all checks pass"
              + (f" (failed={clean_failed})" if clean_failed else ""))
        cases.append(not clean_failed)

        def case(name, expect, pdf_maker=None, spec=None, guide_version=None):
            pdf = os.path.join(tmp, name + ".pdf")
            (pdf_maker or (lambda p: make_fixture(p)))(pdf)
            failed = failed_names(pdf, spec or fixture_spec(), guide_version)
            ok = expect in failed
            print(("PASS " if ok else "FAIL ") + name + f" — failed={failed} expect={expect}")
            cases.append(ok)

        case("mut-qr-wrong-version", "qr-version",
             lambda p: make_fixture(p, qr_url=OLD_URL))
        case("mut-qr-matches-wrong-version", "qr-matches-release",
             lambda p: make_fixture(p, qr_url=OLD_URL))
        case("mut-qr-latest", "qr-not-latest",
             lambda p: make_fixture(p, qr_url=LATEST_URL))
        case("mut-link-latest", "link-not-latest",
             lambda p: make_fixture(p, link_url=LATEST_URL))
        case("mut-qr-missing", "qr-present",
             lambda p: make_fixture(p, qr=False))
        case("mut-link-missing", "link-present",
             lambda p: make_fixture(p, link_url=None))
        case("mut-version-changed", "qr-matches-release",
             guide_version=nav_spec.GUIDE_VERSION + "0")
        case("mut-spec-url-old-version", "spec-url-matches-release",
             spec=fixture_spec(url=OLD_URL, tag=nav_spec.RELEASE_TAG))
        case("mut-spec-url-latest", "spec-url-not-latest",
             spec=fixture_spec(url=LATEST_URL, tag=nav_spec.RELEASE_TAG))

        # Planted Preview defect on the QR page: U+FFFC in the selection text must fail by name.
        preview_pdf = os.path.join(tmp, "mut-preview-fffc.pdf")
        make_fixture(preview_pdf)
        original_reader = guard.preview_selection.pages_many
        try:
            guard.preview_selection.pages_many = lambda paths: [["\ufffc"] for _ in paths]
            failed = failed_names(preview_pdf)
        finally:
            guard.preview_selection.pages_many = original_reader
        ok = failed == ["preview-no-fffc"]
        print(("PASS " if ok else "FAIL ") + "mut-preview-fffc"
              + f" — failed={failed} expect=['preview-no-fffc']")
        cases.append(ok)
    print(f"{sum(cases)}/{len(cases)} reading-copy QR guard controls passed")
    return 0 if all(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
