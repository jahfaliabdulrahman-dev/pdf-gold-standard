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

import pikepdf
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


def make_fixture(path, qr_url=GOOD_URL, link_url=GOOD_URL, *, qr=True,
                 qr_artifact=True, qr_role=None, tagged_text=True):
    """One-page fixture with a real vector QR and real URI link.

    The clean fixture mirrors the production contract: QR painting inside /Artifact, the link
    annotation covers both QR and label, and the label is a tagged /P MCID in a valid structure tree.
    """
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
    font = os.path.join(ROOT, "fonts", "IBMPlexSansArabic-Regular.ttf")
    page.insert_text((50, 30), TEXT, fontsize=12, fontfile=font, fontname="Plex")
    if link_url:
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(40, 15, 220, 205),
                          "uri": link_url})
    doc.save(path)
    doc.close()

    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pg = pdf.pages[0]
        contents = pg.obj.Contents
        data = (contents.read_bytes() if not isinstance(contents, pikepdf.Array)
                else b"\n".join(c.read_bytes() for c in contents))
        pg.obj.Contents = pdf.make_stream(data)
        instructions = [(operands, str(operator)) for operands, operator in pikepdf.parse_content_stream(pg)]
        first_bt = next(i for i, (_o, op) in enumerate(instructions) if op == "BT")
        last_et = max(i for i, (_o, op) in enumerate(instructions) if op == "ET")

        def ins(operands, operator):
            return pikepdf.ContentStreamInstruction(operands, pikepdf.Operator(operator))

        out = []
        if qr and qr_role:
            out.append(ins([pikepdf.Name("/" + qr_role.lstrip("/")),
                            pikepdf.Dictionary(MCID=1)], "BDC"))
        elif qr and qr_artifact:
            out.append(ins([pikepdf.Name("/Artifact")], "BMC"))
        for index, (operands, operator) in enumerate(instructions):
            if index == first_bt:
                if qr and (qr_artifact or qr_role):
                    out.append(ins([], "EMC"))
                if tagged_text:
                    out.append(ins([pikepdf.Name("/P"), pikepdf.Dictionary(MCID=0)], "BDC"))
            out.append(ins(operands, operator))
            if index == last_et and tagged_text:
                out.append(ins([], "EMC"))
        pg.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))

        root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.StructTreeRoot))
        entries = [None, None]
        if tagged_text:
            entries[0] = pdf.make_indirect(pikepdf.Dictionary(
                Type=pikepdf.Name.StructElem, S=pikepdf.Name.P, P=root, Pg=pg.obj, K=0))
        if qr and qr_role:
            entries[1] = pdf.make_indirect(pikepdf.Dictionary(
                Type=pikepdf.Name.StructElem, S=pikepdf.Name("/" + qr_role.lstrip("/")),
                P=root, Pg=pg.obj, K=1, Alt=pikepdf.String("QR")))
        kids = [entry for entry in entries if entry is not None]
        root["/K"] = pikepdf.Array(kids)
        if kids:
            nums = [0, pikepdf.Array(entries)] if qr and qr_role else [0, pikepdf.Array(kids)]
            root["/ParentTree"] = pdf.make_indirect(pikepdf.Dictionary(Nums=pikepdf.Array(nums)))
            root["/ParentTreeNextKey"] = 1
            pg.obj.StructParents = 0
        pdf.Root.StructTreeRoot = root
        pdf.save(path)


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
        case("mut-artifact-no-text-link", "qr-text-links",
             lambda p: make_fixture(p, link_url=None))
        case("mut-text-link-differs", "qr-text-links",
             lambda p: make_fixture(p, link_url=OLD_URL))
        case("mut-link-text-untagged", "qr-text-links",
             lambda p: make_fixture(p, tagged_text=False))
        case("mut-qr-tagged-not-artifact", "qr-artifacts",
             lambda p: make_fixture(p, qr_role="/Figure"))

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
