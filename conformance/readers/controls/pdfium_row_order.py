#!/usr/bin/env python3
"""Control for `pdfium-rtl-row-order`: does THIS PDFium still read the row value-before-label?

The input is a **committed fixture** (`pdfium-row-order-fixture.pdf`) built once from the declared CASE by the
pinned Chrome for Testing through `chrome.render_case`, then stored with the sha256 constant below. The control
reads the committed file and never builds it: the shipped wheel has no Chrome, no `scripts/fix_text_layer.py`
and no `postprocess.py`, so a control that needed them could not refresh on a clean install. The file is still
one this pipeline wrote; `FIXTURE_SHA256` is its single authoritative identity.

Regenerating the fixture (`--write-fixture`) is a producer action on a checkout: it needs Chrome (`CHROME_PATH`)
and the repository producer modules, exactly like a corpus build. It is never part of `controls --refresh`.

Prints one JSON object on stdout:
  {"reproduces": true|false, "detail": {...}, "reader": "pdfium", "reader_version": "5.15.2"}
"""
import hashlib
import json
import os
import sys

from conformance.readers import pdfium

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdfium-row-order-fixture.pdf")
FIXTURE_SHA256 = "e6925db468b1c3d068f38b1f8a376764b3090160f415b5b27b653f78bf43aaa8"
PRODUCED_BY = "pinned Chrome for Testing · render_case(CASE) on checkout"
CASE = {
    "id": "pdfium-row-control",
    "category": "table-rtl",
    "lang": "ar",
    "font": "plex",
    "note": "G#5b: a key/value row whose value starts with Latin letters (the shape F uses)",
    "blocks": [
        {"type": "heading", "level": 1, "text": "فاتورة"},
        {"type": "table", "header": ["البند", "القيمة"],
         "rows": [["الفاتورة", "INV-2026-0042"], ["الرقم الضريبي", "310123456700003"]]},
    ],
}


def _sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def write_fixture() -> int:
    """Re-create the input on a checkout (producer action; needs Chrome and the producer stages)."""
    from conformance.adapters import chrome
    producer = chrome.render_case(CASE, FIXTURE, "chrome")
    digest = _sha256(FIXTURE)
    print(json.dumps({"written": FIXTURE, "sha256": digest, "bytes": os.path.getsize(FIXTURE),
                      "producer": PRODUCED_BY, "producer_detail": producer,
                      "note": "update FIXTURE_SHA256 and re-measure the declaration in the same commit"},
                     ensure_ascii=False))
    return 0


def main() -> int:
    if "--write-fixture" in sys.argv[1:]:
        return write_fixture()
    if not os.path.isfile(FIXTURE):
        print(json.dumps({"reproduces": False, "reader": "pdfium",
                          "reader_version": pdfium.version(),
                          "detail": {"error": f"fixture missing: {FIXTURE}"}}, ensure_ascii=False))
        return 0
    digest = _sha256(FIXTURE)
    if digest != FIXTURE_SHA256:
        print(json.dumps({"reproduces": False, "reader": "pdfium",
                          "reader_version": pdfium.version(),
                          "detail": {"error": "fixture sha256 changed", "expected": FIXTURE_SHA256,
                                     "got": digest}}, ensure_ascii=False))
        return 0
    text = pdfium.text(FIXTURE)
    line = next((ln for ln in text.splitlines() if "INV-2026-0042" in ln), None)
    if line is None:
        print(json.dumps({"reproduces": False, "reader": "pdfium",
                          "reader_version": pdfium.version(),
                          "detail": {"problem": "the control file carries no identifier line",
                                     "fixture_sha256": digest, "text": text[:200]}}, ensure_ascii=False))
        return 0
    value_before_label = line.find("INV-2026-0042") < line.find("الفاتورة")
    print(json.dumps({"reproduces": bool(value_before_label), "reader": "pdfium",
                      "reader_version": pdfium.version(),
                      "detail": {"line": line.strip()[:80],
                                 "expected": "الفاتورة INV-2026-0042",
                                 "value_before_label": bool(value_before_label),
                                 "fixture_sha256": digest,
                                 "producer": PRODUCED_BY}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
