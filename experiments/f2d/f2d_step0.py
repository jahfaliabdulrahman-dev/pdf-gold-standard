#!/usr/bin/env python3
"""F2D · Step 0 — the two files the owner attaches to the Chromium report.

Two independent artefacts, deliberately not the same build:

1. `repro-mixed-bidi.pdf` — a page printed by Chrome ALONE (pinned Chrome for Testing
   157.0.8103.78) from the exact markup the assignment fixes. Nothing of ours touches it
   afterwards: no `fix_text_layer`, no `postprocess`, no pikepdf. It answers "what does
   Chrome write into the text layer", not "what does our writer make of it".

2. `standard-clear.pdf` — the acceptance case built by the real engine
   (`pdf_gold.invoice.render.build`), dummy values only. It answers "what does a real
   bilingual invoice look like to PDFium and PDFKit".

Every literal string is printed as text AND as code points, because the defect is an ORDER
defect and a reader that "looks fine" on screen can still copy the wrong sequence.

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_step0.py
Out:  ~/Desktop/chromium-pdfium-repro/
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unicodedata

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

OUT_DIR = os.path.expanduser("~/Desktop/chromium-pdfium-repro")
#: The machine-readable result belongs IN the repo: the report generator reads it, and a page that
#: cannot be regenerated from the repository is not evidence. Only the two PDFs stay on the Desktop.
OUT_JSON = os.path.join(PROJ, "experiments", "f2d", "step0-measure.json")

#: The assignment's markup, verbatim. Not prettified, not closed: the report must be about the
#: page the assignment names, and a "tidier" copy would be a different input.
MARKUP = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><body style="font-family:sans-serif">
<p>شركة اختبار | Test Company</p>
<p>شركة اختبار إضافية | Test Company</p>
<p>رقم الفاتورة INV-2026-001</p>
<p>رقم الفاتورة SME00023</p>
<p>العملة SAR</p>
</body></html>
"""

LINES = [
    "شركة اختبار | Test Company",
    "شركة اختبار إضافية | Test Company",
    "رقم الفاتورة INV-2026-001",
    "رقم الفاتورة SME00023",
    "العملة SAR",
]


def codepoints(text: str) -> str:
    """`U+XXXX(NAME)` per character — the only form in which an order defect is unambiguous."""
    return " ".join(f"U+{ord(ch):04X}" for ch in text)


def show(label: str, text: str) -> None:
    print(f"--- {label}")
    print(f"    repr: {text!r}")
    print(f"    cps : {codepoints(text)}")


def print_with_chrome(html_path: str, pdf_path: str) -> str:
    """Chrome, with the pipeline's own flag list, and only Chrome."""
    from conformance.adapters.chrome import launch_args

    chrome = os.environ.get("CHROME_PATH", "")
    if not chrome or not os.path.exists(chrome):
        raise SystemExit("CHROME_PATH is not set — point it at Chrome for Testing 157.0.8103.78")
    version = subprocess.run([chrome, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    # equality, as the pipeline demands: 157.0.8103.780 contains the pin and is not the pin
    from conformance import chrome_pin
    if version.split()[-1] != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"CHROME_PATH runs «{version}», pinned to {chrome_pin.CHROME_VERSION}")
    result = subprocess.run(
        [chrome, *launch_args(), f"--print-to-pdf={pdf_path}", "file://" + html_path],
        capture_output=True, text=True, timeout=240,
    )
    if not os.path.exists(pdf_path):
        raise SystemExit(f"chrome did not print: {result.stderr[-600:]}")
    return version


def pdfium_text(pdf: str) -> str:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf)
    try:
        return doc[0].get_textpage().get_text_range()
    finally:
        doc.close()


def pdfkit_text(pdf: str) -> str | None:
    try:
        import Quartz
        from Foundation import NSURL
    except Exception:                                          # noqa: BLE001
        return None
    document = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(pdf))
    if document is None:
        return None
    return str(document.string())


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)

    html_path = os.path.join(OUT_DIR, "repro-mixed-bidi.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(MARKUP)
    repro = os.path.join(OUT_DIR, "repro-mixed-bidi.pdf")
    fresh = repro + ".new"
    if os.path.exists(fresh):
        os.remove(fresh)
    version = print_with_chrome(html_path, fresh)   # print beside it; the old file survives a failure
    os.replace(fresh, repro)                        # and only then does the new one take its place

    invoice_xml = os.path.join(PROJ, "conformance", "corpus", "invoices", "standard-clear.xml")
    with open(invoice_xml, "rb") as fh:
        data = fh.read()
    from pdf_gold.invoice.render import build
    clear = os.path.join(OUT_DIR, "standard-clear.pdf")
    fresh = clear + ".new"
    if os.path.exists(fresh):
        os.remove(fresh)
    facts = build(data, fresh)
    os.replace(fresh, clear)

    print(f"chrome          : {version}")
    print(f"repro           : {repro} ({os.path.getsize(repro)} bytes)")
    print(f"standard-clear  : {clear} ({os.path.getsize(clear)} bytes)")
    print(f"markup sha256   : {facts.markup_sha256}")
    print(f"xml    sha256   : {hashlib.sha256(data).hexdigest()}")

    # ---- the five lines, as each reader copies them
    repro_text = pdfium_text(repro)
    repro_pdfkit = pdfkit_text(repro)
    print("\n===== repro-mixed-bidi.pdf — PDFium, whole page =====")
    show("pdfium page", repro_text)
    print("\n===== repro-mixed-bidi.pdf — PDFKit, whole page =====")
    show("pdfkit page", repro_pdfkit or "<PDFKit unavailable>")

    print("\n===== the five lines, one by one =====")
    rows = []
    for wanted in LINES:
        rows.append({
            "line": wanted,
            "pdfium": {ln: (ln == wanted) for ln in repro_text.splitlines()},
            "pdfkit": {ln: (ln == wanted) for ln in (repro_pdfkit or "").splitlines()},
            "pdfium_exact": wanted in repro_text.splitlines(),
            "pdfkit_exact": wanted in (repro_pdfkit or "").splitlines(),
        })
        print(f"  [{ 'EXACT' if rows[-1]['pdfium_exact'] else 'DIFFERS'}] pdfium  {wanted!r}")
        print(f"  [{ 'EXACT' if rows[-1]['pdfkit_exact'] else 'DIFFERS'}] pdfkit  {wanted!r}")

    summary = {
        "chrome": version,
        "repro": os.path.basename(repro),
        "standard_clear": os.path.basename(clear),
        "repro_bytes": os.path.getsize(repro),
        "standard_clear_bytes": os.path.getsize(clear),
        "markup_sha256": facts.markup_sha256,
        "xml_sha256": hashlib.sha256(data).hexdigest(),
        "pdfium_page": repro_text,
        "pdfkit_page": repro_pdfkit,
        "lines": [{"line": r["line"], "pdfium_exact": r["pdfium_exact"], "pdfkit_exact": r["pdfkit_exact"]}
                  for r in rows],
    }
    with open(OUT_JSON + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    os.replace(OUT_JSON + ".tmp", OUT_JSON)

    exact_pdfium = sum(1 for r in rows if r["pdfium_exact"])
    exact_pdfkit = sum(1 for r in rows if r["pdfkit_exact"])
    print(f"\nPDFium exact: {exact_pdfium}/5 · PDFKit exact: {exact_pdfkit}/5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
