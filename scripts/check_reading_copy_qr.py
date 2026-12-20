#!/usr/bin/env python3
"""Guard: the reading-copy QR + link on the data page must point to this edition's pinned release URL.

Source of truth:
  * nav_spec.GUIDE_VERSION -> release tag `v<GUIDE_VERSION>.0` (never typed per release)
  * the PDF page READING_COPY_PAGE carries one vector QR and one clickable URI link
  * zxingcpp decodes the QR from a 150 dpi render to the literal expected URL
  * neither the spec URL nor the QR/link payload may point to `latest`
  * the link's visible sentence is present in the text layer
  * Preview (PDFKit) selection text on every page that contains a QR has zero U+FFFC
    (the `aa6d819` promise; PDFKit returns U+FFFC for /Figure-role MCIDs, independently of XObjects)

Exit 0 only when every row passes; every failure is named on stdout.
"""
import argparse
import importlib
import os
import re
import sys

import pymupdf
import zxingcpp
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import preview_selection  # noqa: E402

RELEASE_BASE = "https://github.com/jahfaliabdulrahman-dev/pdf-gold-standard/releases/download/"
RELEASE_RE = re.compile(r"/releases/download/(v[^/]+)/")


def load_spec(name):
    return importlib.import_module(name)


def expected_url(spec, guide_version: str) -> str:
    kind = "guide" if getattr(spec, "__name__", "") == "nav_spec" else "report"
    tag = f"v{guide_version}.0"
    return f"{RELEASE_BASE}{tag}/{kind}-reading-copy.epub"


def _has_latest(value: str) -> bool:
    return "/latest" in value.lower()


def _release_tag_of(url: str) -> str:
    match = RELEASE_RE.search(url)
    return match.group(1) if match else ""


def _barcodes(page) -> list[str]:
    pix = page.get_pixmap(dpi=150, alpha=False)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return [item.text for item in zxingcpp.read_barcodes(image)]


def evaluate(pdf_path, spec, guide_version: str | None = None):
    """Return list of (check_name, ok, detail) rows."""
    rows = []

    def add(name, ok, detail=""):
        rows.append((name, bool(ok), detail))

    if guide_version is None:
        guide_version = load_spec("nav_spec").GUIDE_VERSION
    want = expected_url(spec, guide_version)
    declared = str(getattr(spec, "READING_COPY_URL", "") or "")
    declared_tag = str(getattr(spec, "RELEASE_TAG", "") or "")
    want_tag = f"v{guide_version}.0"

    add("spec-release-tag", declared_tag == want_tag,
        f"RELEASE_TAG {declared_tag or 'missing'} vs v{guide_version}.0")
    add("spec-url-not-latest", bool(declared) and not _has_latest(declared), declared or "missing")
    add("spec-url-matches-release", declared == want, declared or "missing")

    page_index = int(getattr(spec, "READING_COPY_PAGE", 14))
    text = str(getattr(spec, "READING_COPY_TEXT", "") or "")
    doc = pymupdf.open(pdf_path)
    try:
        if page_index < 0 or page_index >= doc.page_count:
            add("qr-present", False, f"page {page_index + 1} not in {doc.page_count}-page PDF")
            return rows
        page = doc[page_index]
        decoded = _barcodes(page)
        qr_pages = []
        for index in range(doc.page_count):
            if index == page_index:
                if decoded:
                    qr_pages.append(index)
            elif _barcodes(doc[index]):
                qr_pages.append(index)
        page_text = " ".join(page.get_text().split())
        add("label-text", bool(text) and " ".join(text.split()) in page_text, text or "missing")
        add("qr-present", bool(decoded), f"barcodes on page {page_index + 1}: {decoded}")
        add("qr-not-latest", bool(decoded) and all(not _has_latest(d) for d in decoded), str(decoded))
        add("qr-matches-release", decoded == [want], f"decoded {decoded} vs {want}")
        link_uris = [l.get("uri") for l in page.get_links() if l.get("uri")]
        add("link-present", bool(link_uris), f"URIs on page {page_index + 1}: {link_uris}")
        add("link-not-latest", bool(link_uris) and all(not _has_latest(u) for u in link_uris), str(link_uris))
        add("link-matches-release", link_uris == [want], f"link {link_uris} vs {want}")
        if decoded and decoded[0] != want:
            got_tag = _release_tag_of(decoded[0])
            add("qr-version", got_tag == want_tag, f"QR release {got_tag or 'unknown'} vs {want_tag}")
        else:
            add("qr-version", decoded == [want], f"QR release {want_tag}")
        try:
            preview_pages = preview_selection.pages_many([pdf_path])[0]
            offenders = [i + 1 for i in qr_pages
                         if i < len(preview_pages) and "\ufffc" in preview_pages[i]]
            detail = (f"QR pages {[i + 1 for i in qr_pages]}: Preview U+FFFC on {offenders}"
                      if offenders else f"QR pages {[i + 1 for i in qr_pages]}: 0 U+FFFC")
            add("preview-no-fffc", bool(qr_pages) and not offenders, detail)
        except Exception as exc:
            add("preview-no-fffc", False, f"Preview selection reader failed: {exc}")
    finally:
        doc.close()
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"))
    parser.add_argument("--guide-version", default=None,
                        help="expected guide version (default: nav_spec.GUIDE_VERSION)")
    args = parser.parse_args()
    spec = load_spec(args.spec)
    rows = evaluate(args.pdf, spec, args.guide_version)
    failed = [name for name, ok, _ in rows if not ok]
    for name, ok, detail in rows:
        print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""))
    if failed:
        print("READING-COPY-QR FAILED — " + ", ".join(failed))
        return 1
    print("PASS reading-copy-qr — QR decodes and link points to the pinned release URL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
