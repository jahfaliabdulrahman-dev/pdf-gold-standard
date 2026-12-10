#!/usr/bin/env python3
"""The control for `poppler-bidi-decorations`: pdftotext decorates lines of a file this pipeline did not write.

The file is a **committed fixture** (`poppler-bidi-fixture.pdf`, 23 KB, one Arabic line, no direction controls in
the source) written once by PyMuPDF 2.1 with the Amiri face and stored with its sha256 below. It is committed
rather than generated on the spot because PyMuPDF is an OPTIONAL extra (it is AGPLv3-or-commercial, and the
shipped checker must run without it) — a control that needed it could not refresh on a clean install, and a
limitation that cannot be re-run is a claim, not a measurement. Committing the input does not weaken the claim:
the file is still one this pipeline did not write, and the sha256 is what makes the re-run the same file.

pdftotext wraps each line in U+202A…U+202C; PDFium, reading the same file, returns none. The measured `per_line`
is what the limit is allowed to excuse, and it is the SAME key the predicate reads (`detail.per_line`) — an
earlier version wrote `pdftotext_per_line` there, and the limit silently excused nothing (review S1).

Measured 2026-11-26 against poppler 26.11.0: pdftotext 4 controls over 1 line ⇒ per_line 4 · PDFium 0.
Measured again 2026-12-10 against poppler 26.12.0: the same 4 controls over 1 line, same fixture.

A line can carry more than four decorations: each LTR number/punctuation run gets its own U+202A…U+202C pair.
`poppler-bidi-numbers-fixture.pdf` is one line with two number runs and a comma; the same binary returns 10
controls over 1 line. The limit uses the MAX of the two controls (10), not the simpler line's 4, because a C1
build joins a heading that used to be split by U+2060 and the line-count cap must reflect the line's runs.

Prints one JSON object: {"reproduces": bool, "detail": {...}}
"""
import hashlib
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, REPO)

import pypdfium2

from conformance.checks import metrics
from conformance.readers import poppler as poppler_reader

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poppler-bidi-fixture.pdf")
FIXTURE_SHA256 = "c231376694b13f14878e03b6ce0235ec30053e88581d92d0edae6ea1f01f67c5"
NUMBERS_FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "poppler-bidi-numbers-fixture.pdf")
NUMBERS_SHA256 = "57d2bc1a8536809e981f49351339445ef20433ed1ce98d85629ef60d9ba67c48"
PRODUCED_BY = "PyMuPDF 2.1 · insert_text · Amiri · committed as the fixture"


def write_fixture() -> int:
    """Re-create the input — the only reason PyMuPDF is still nameable here, and only on demand.

    Run it deliberately: a new font version or a new PyMuPDF changes the bytes, so the constant below must be
    updated in the same commit, and the measurement re-read. The hash is the identity of the input; this function
    is its provenance.
    """
    import pymupdf                                   # optional extra, imported only for this branch
    from conformance.adapters import fonts
    for path, line in ((FIXTURE, "سطر عربي واحد بلا محارف اتجاه في المصدر."),
                       (NUMBERS_FIXTURE, "رقم 12 في نص عربي، ورقم ١٢ في السياق نفسه.")):
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 120), line, fontname="Amiri", fontfile=fonts.path("amiri"), fontsize=14)
        doc.subset_fonts(verbose=False)
        doc.save(path, garbage=4, deflate=True)
        doc.close()
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        print(json.dumps({"written": path, "sha256": digest, "bytes": os.path.getsize(path),
                          "producer": f"PyMuPDF {pymupdf.__version__}", "note":
                          "update the SHA constant and re-measure per_line in the same commit"},
                         ensure_ascii=False))
    return 0


def main() -> int:
    if "--write-fixture" in sys.argv[1:]:
        return write_fixture()
    if not os.path.isfile(FIXTURE):
        print(json.dumps({"reproduces": False, "detail": {"error": f"fixture missing: {FIXTURE}"}}))
        return 0
    parts = []
    for label, path, want_sha in (("simple", FIXTURE, FIXTURE_SHA256),
                                  ("numbers", NUMBERS_FIXTURE, NUMBERS_SHA256)):
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        if digest != want_sha:
            print(json.dumps({"reproduces": False, "detail": {
                "error": f"{label} fixture sha256 changed", "expected": want_sha, "got": digest}}))
            return 0
        binary = poppler_reader.binary()          # the pinned build, exactly as the reader resolves it
        r = subprocess.run([binary, "-q", "-enc", "UTF-8", path, "-"],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            print(json.dumps({"reproduces": False, "detail": {
                "error": f"{binary} exited {r.returncode}",
                "stderr": (r.stderr or "").strip()[:200]}}))
            return 0
        out = r.stdout
        ref_doc = pypdfium2.PdfDocument(path)
        try:
            textpage = ref_doc[0].get_textpage()
            try:
                ref = textpage.get_text_range()
            finally:
                textpage.close()
        finally:
            ref_doc.close()
        lines = max(1, len([ln for ln in out.splitlines() if ln.strip()]))
        per_line = metrics.bidi_count(out) // lines
        parts.append({"label": label, "fixture_sha256": digest, "per_line": per_line,
                      "pdftotext_total": metrics.bidi_count(out),
                      "pdfium_total": metrics.bidi_count(ref), "lines": lines, "text": out})
    per_line = max(p["per_line"] for p in parts)
    detail = {"producer": PRODUCED_BY, "binary": binary, "per_line": per_line,
              "simple": parts[0], "numbers": parts[1]}
    reproduces = (all(p["per_line"] >= 1 and p["pdfium_total"] == 0 for p in parts)
                  and parts[1]["per_line"] > parts[0]["per_line"])
    print(json.dumps({"reproduces": reproduces, "detail": detail}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
