#!/usr/bin/env python3
"""PDF Gold Standard — build pipeline.
HTML (designed pages) -> Chrome headless print -> PyMuPDF interactivity layer.

Usage:  python3 build.py [source.html] [output.pdf] [--fast]
Defaults: guide-v3.html -> ./out.pdf

The F-5 invisible table separator was deleted (owner decision 2026-12-19): the build no longer emits it.
"""
import atexit
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

import fitz  # PyMuPDF

from conformance import chrome_pin
import spec_base
import spec_loader
import text_contract
from render_markup import rendered_markup, markup_sha256

NS, _ARGV = spec_loader.for_cli()

PROJ = os.path.dirname(os.path.abspath(__file__))
_CLI_ARGS = [a for a in _ARGV if a not in ("--fast",)]
FAST = "--fast" in _ARGV
SRC = _CLI_ARGS[0] if len(_CLI_ARGS) > 0 else os.path.join(PROJ, NS.SOURCE_HTML)
OUT = _CLI_ARGS[1] if len(_CLI_ARGS) > 1 else os.path.join(os.getcwd(), spec_loader.default_pdf(NS))
# Build into a sibling .partial.pdf; only a gate PASS replaces OUT (a failed run never clobbers the last good file).
PARTIAL = OUT[:-4] + ".partial.pdf" if OUT.endswith(".pdf") else OUT + ".partial"
# Intermediate files live in a private directory of this run: two builds never collide, nothing stays in /tmp.
TMPDIR = tempfile.mkdtemp(prefix="gold-guide-")
atexit.register(shutil.rmtree, TMPDIR, ignore_errors=True)
TMP_HTML = os.path.join(TMPDIR, "final.html")
TMP_PDF = os.path.join(TMPDIR, "raw.pdf")

MM = 2.83465  # 1 mm in pt


def chrome_bin() -> str:
    """CHROME_PATH, and only CHROME_PATH.

    A fallback list is how the engine changes under the gate's feet: the owner updates Chrome, every ink and
    order number is measured on another Skia, and the failure shows up later as a mysterious red gate.
    The pipeline is pinned (chrome_pin.CHROME_VERSION); another build must be a decision, not an accident.
    """
    path = os.environ.get("CHROME_PATH", "")
    if not path or not os.path.exists(path):
        raise SystemExit(f"CHROME_PATH is not set: point it at Chrome for Testing {chrome_pin.CHROME_VERSION} "
                         "(README, «Build») — the system Chrome is not the engine this pipeline was measured on")
    got = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    ver = got.split()[-1] if got else ""
    # equality, not «contains»: 157.0.8103.780 contains the pin and is not the pin (review P3)
    if ver != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"CHROME_PATH runs «{got or 'an unknown version'}», the pipeline is pinned to "
                         f"{chrome_pin.CHROME_VERSION}")
    return path, ver


CHROME, CHROME_VERSION = chrome_bin()


def build_html() -> str:
    """Write the markup Chrome will print — derived from the spec and the source, never from a copy."""
    try:
        html = rendered_markup(NS, open(SRC, encoding="utf-8").read(), PROJ)
    except ValueError as exc:                  # a broken declaration is a build error, not a traceback
        raise SystemExit(str(exc)) from None
    # before anything is printed: a drawing inside a sentence that would break what a reader copies
    problems = text_contract.svg_spacing_problems(html)
    if problems:
        raise SystemExit("build: refused before printing:\n  " + "\n  ".join(problems[:8]))
    open(TMP_HTML, "w", encoding="utf-8").write(html)
    print("[1/4] html ready (QR embedded)")
    return html


def print_pdf() -> None:
    # ONE definition of the renderer's flags: `launch_args` owns the headless profile and the declared CI-Linux
    # exception (no sandbox on the hosted runner). A copy here would drift the moment either side changed.
    from conformance.adapters.chrome import launch_args
    r = subprocess.run(
        [CHROME, *launch_args(), f"--print-to-pdf={TMP_PDF}", "file://" + TMP_HTML],
        capture_output=True, text=True, timeout=240,
    )
    assert os.path.exists(TMP_PDF), f"chrome failed: {r.stderr[-400:]}"
    # Keep what Chrome actually produced: the only way to tell a Chrome text-layer defect from a
    # post-processing one is to measure the raw file before anything else touches it.
    if not FAST:
        try:
            # Keep Chrome's own output BESIDE the build, not in the run directory that atexit removes, so a
            # disputed text layer can be re-measured from the file that produced it.
            shutil.copyfile(TMP_PDF, os.path.splitext(OUT)[0] + ".raw.pdf")
        except OSError as exc:                      # keep building; only the diagnostic copy is lost
            print(f"[!] could not keep the raw Chrome PDF: {exc}")
    print("[2/4] chrome printed:", TMP_PDF)


def interactivize() -> None:
    doc = fitz.open(TMP_PDF)
    n = doc.page_count
    print("      pages:", n)

    doc.set_toc(NS.TOC)

    # nav buttons on content+divider pages — geometry and targets from nav_spec (one set of numbers)
    for i in NS.NAV_PAGES:
        pg = doc[i]
        for role, x in NS.SLOTS.items():
            pg.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(x, NS.NAV_Y0, x + NS.NAV_W, NS.NAV_Y1),
                            "page": NS.nav_target(role, i)})

    # contents rows -> section pages
    for k, target in enumerate(NS.TOC_ROWS):
        top = NS.toc_row_top(k)
        rect = fitz.Rect(NS.TOC_ROW_X0, top, NS.TOC_ROW_X1, top + NS.TOC_ROW_H)
        doc[NS.CONTENTS].insert_link({"kind": fitz.LINK_GOTO, "from": rect, "page": target})

    # references rows -> URI links
    for k, url in enumerate(NS.REF_URLS):
        top = (66 + k * 26) * MM
        x0, x1 = spec_base.ref_row_bounds(NS)
        rect = fitz.Rect(x0, top, x1, top + 22 * MM)
        doc[NS.REF_PAGE].insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": url})

    # reading-copy route on the data page (built from the spec, like every other link in this file)
    if getattr(NS, "READING_COPY_URL", None):
        x0, top, x1, bottom = NS.READING_COPY_BOX_MM
        rect = fitz.Rect(x0 * MM, top * MM, x1 * MM, bottom * MM)
        doc[NS.READING_COPY_PAGE].insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": NS.READING_COPY_URL})

    # Title/author/subject/keywords belong to the DOCUMENT (its spec), not to the pipeline: a second
    # document must not inherit the first one's identity.
    doc.set_metadata({
        "title": f"{getattr(NS, 'DOC_TITLE', 'معيار إنتاج ملفات PDF — دليل المعيار')} · الإصدار {NS.GUIDE_VERSION_AR}",
        "author": getattr(NS, "DOC_AUTHOR", "م. عبدالرحمن جحفلي"),
        "subject": getattr(NS, "DOC_SUBJECT", "معيار جودة إنتاج ملفات PDF التفاعلية العربية"),
        "keywords": getattr(NS, "DOC_KEYWORDS", "PDF, Arabic, RTL"),
        "creator": "Hermes PDF Gold Standard pipeline",
    })
    # Provenance: which source this file was built from. The gate refuses a file whose stamp is not its own truth.
    info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
    doc.xref_set_key(info, "SourceFile", fitz.get_pdf_str(os.path.basename(SRC)))
    doc.xref_set_key(info, "SourceSHA256", fitz.get_pdf_str(hashlib.sha256(open(SRC, "rb").read()).hexdigest()))
    # Force single-page display in every compliant viewer — house standard:
    # pages must read as independent sheets (like the reference model).
    cat = doc.pdf_catalog()
    doc.xref_set_key(cat, "PageLayout", "/SinglePage")
    doc.xref_set_key(cat, "PageMode", "/UseNone")
    # Mirror the reference model's RTL reading direction + keep doc-title display.
    vpx = doc.get_new_xref()
    doc.update_object(vpx, "<< /Type /ViewerPreferences /Direction /R2L /DisplayDocTitle true >>")
    doc.xref_set_key(cat, "ViewerPreferences", f"{vpx} 0 R")
    doc.save(PARTIAL, deflate=True, garbage=3)
    print("[3/4] interactivity injected + saved:", PARTIAL, os.path.getsize(PARTIAL), "bytes")


def build_reading_copy() -> str | None:
    """Build the reading-copy EPUB BEFORE Chrome prints, so the PDF can embed those exact bytes.

    Specs that declare READING_COPY_EMBED opt in; the EPUB is written beside the PDF under its release
    name (e.g. guide-reading-copy.epub) and its hash is verified against the attachment by the gate.
    """
    embed = getattr(NS, "READING_COPY_EMBED", None)
    if not embed:
        return None
    sys.path.insert(0, os.path.join(PROJ, "scripts"))
    import reading_copy
    epub_path = os.path.join(os.path.dirname(os.path.abspath(OUT)), embed["name"])
    result = reading_copy.build_from_source(epub_path, NS.__name__, os.path.basename(OUT))
    print(f"[0/5] reading copy built before PDF: {epub_path} ({result['bytes']} bytes, "
          f"{result['pages']} pages, rendered={result['rendered_sha256'][:12]})")
    return epub_path


if __name__ == "__main__":
    EPUB_PATH = build_reading_copy()
    html = build_html()
    # The hash of the markup this build handed to Chrome, computed from the string (the same function the
    # gate uses): a file from another build cannot stand in.
    rendered_sha = markup_sha256(html)
    print_pdf()
    interactivize()
    # rebuild the Arabic text layer (one code point per glyph) — drawing unchanged; see scripts/fix_text_layer.py
    sys.path.insert(0, os.path.join(PROJ, "scripts"))
    from fix_text_layer import process as fix_text_layer
    fixed = PARTIAL[:-4] + ".textfix.pdf"
    print("[4b] text layer rebuilt:", fix_text_layer(
        PARTIAL, fixed, strict_widths=True,
        same_baseline=getattr(NS, "LINE_END_SPACE_SAME_BASELINE", False)))
    os.replace(fixed, PARTIAL)
    # stage 5: metadata/structure declared in features.toml — applied after the text layer, before the gate
    from postprocess import apply as postprocess
    prof = os.environ.get("PDF_PROFILE", "web")
    post = PARTIAL[:-4] + ".post.pdf"
    print("[4c] postprocess:", ", ".join(postprocess(PARTIAL, post, prof, rendered_sha=rendered_sha, chrome_version=CHROME_VERSION, doc_spec=NS, reading_copy_path=EPUB_PATH)) or "none")
    os.replace(post, PARTIAL)
    # stage 4d was the F-5 table separator: deleted 2026-12-19 (the build no longer adds invisible text).
    from fix_text_layer import merge_raised_short_blocks
    print("[4e] raised short blocks merged:", merge_raised_short_blocks(PARTIAL, PARTIAL))
    if EPUB_PATH:
        sys.path.insert(0, os.path.join(PROJ, "scripts"))
        import check_embedded_reading_copy as embedded_guard
        rows = embedded_guard.evaluate(PARTIAL, EPUB_PATH, NS)
        failed_embed = [name for name, ok, _ in rows if not ok]
        if failed_embed:
            raise SystemExit("EMBEDDED READING COPY FAILED — " + ", ".join(failed_embed))
        print("embedded reading copy guard: PASS — embedded EPUB bytes == pre-PDF EPUB "
              f"({os.path.basename(EPUB_PATH)})")
    if getattr(NS, "READING_COPY_URL", None):
        import check_reading_copy_qr as qr_guard
        rows = qr_guard.evaluate(PARTIAL, NS)
        failed_qr = [name for name, ok, _ in rows if not ok]
        if failed_qr:
            raise SystemExit("READING COPY QR FAILED — " + ", ".join(failed_qr))
        print("reading-copy QR guard: PASS — QR decodes and link points to the pinned release URL")
    if FAST:
        os.replace(PARTIAL, OUT)
        print(f"[5/5] FAST PREVIEW (--fast) — delivery gate skipped (run without --fast before shipping): {OUT}")
        raise SystemExit(0)
    # The gate is imported, not shelled out: it already returns the failing names, so no output format is
    # being parsed (a regex over stdout was one edit away from silently matching nothing).
    sys.path.insert(0, os.path.join(PROJ, "scripts"))
    import verify_pdf
    verify_pdf.use_spec(NS)
    try:
        gate_doc = verify_pdf.open_for_gate(PARTIAL)
    except verify_pdf.GateInput as exc:
        print(f"FAIL input - {exc}")
        raise SystemExit(f"GATE FAILED — {OUT} left untouched; inspect {PARTIAL}")
    try:
        failing = set(verify_pdf.gate(gate_doc))
    except verify_pdf.GateInput as exc:            # a missing floor is an input error, not a traceback
        print(f"FAIL input - {exc}")
        failing = {"input"}
    if failing:
        raise SystemExit(f"GATE FAILED — {OUT} left untouched; inspect {PARTIAL}")
    os.replace(PARTIAL, OUT)
    print("[5/5] gate passed — published:", OUT)
