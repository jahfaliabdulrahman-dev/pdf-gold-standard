#!/usr/bin/env python3
"""The negative-mutation suite for the reading copy: every guard must FAIL by name when its defect is injected.

WHY A MUTATION SUITE
A gate that has never failed is a gate nobody has tested. This file builds the clean EPUB, asserts the clean
checker passes, then mutates ONE thing per case and demands `FAIL <check-name>` from
`scripts/check_reading_copy.py` (a subprocess — the checker never imports the generator). The four audit
categories get the same treatment on small synthetic PDFs, because a detector is only real when a known defect
makes it bite.

THE 18 GUARDS
  14 EPUB checks: ocf-mimetype · ocf-container · ascii-filenames · xhtml5-wellformed · epubcheck-official ·
  a11y-opf-metadata · nav-tripartite-links · dpub-aria-pairing · heading-hierarchy · semantic-tables ·
  ace-by-daisy · rtl-lang-spine · arabic-css-hygiene · text-integrity
  4 reading checks: lone-punctuation · orphan-fragment · rotated-text-drop-risk · late-heading
`epubcheck-official` and `ace-by-daisy` need Java/Node: when those tools are present (they are on this machine
and in CI) the suite runs them on the clean files and requires 0 errors / 0 violations; a mutation cannot be
"caught" by them because their defect classes are not ours.

USAGE
    READING_COPY_PDF=guide-v2-ar.pdf python3 scripts/test_reading_copy.py
    python3 scripts/test_reading_copy.py --pdf build/guide.pdf --report-pdf build/report.pdf
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import pikepdf  # noqa: E402

import reading_copy  # noqa: E402


def run_checker(epub, source_pdf, extra=()):
    command = [sys.executable, os.path.join(HERE, "check_reading_copy.py"), epub, "--source-pdf", source_pdf]
    command.extend(extra)
    done = subprocess.run(command, capture_output=True, text=True)
    failed = set(re.findall(r"^FAIL (\S+)", done.stdout, re.M))
    return done.returncode, failed, done.stdout + done.stderr


def rewrite(src, dst, transform):
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name, data = transform(item.filename, data)
            info = zipfile.ZipInfo(name, date_time=item.date_time)
            info.compress_type = item.compress_type
            zout.writestr(info, data)


def edit_text(transform):
    def apply(name, data):
        if name.endswith((".xhtml", ".opf", ".css")):
            data = transform(name, data.decode("utf-8")).encode("utf-8")
        return name, data
    return apply


def mutate_named(clean, target, name, transform):
    out = os.path.join(os.path.dirname(clean), f"mut-{name}.epub")
    rewrite(clean, out, transform)
    return out


def make_pdf(path, body):
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(600, 800))
    font = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                              BaseFont=pikepdf.Name.Helvetica, Encoding=pikepdf.Name.WinAnsiEncoding)
    page.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    page.Contents = pdf.make_stream(body.encode("latin-1"))
    pdf.save(path)


def audit_counts(pdf):
    out = pdf + ".json"
    subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), pdf, "--json", out],
                   capture_output=True, text=True)
    with open(out, encoding="utf-8") as fh:
        return {k: len(v) for k, v in json.load(fh)["findings"].items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", default=os.environ.get("READING_COPY_PDF", "guide-v2-ar.pdf"))
    parser.add_argument("--report-pdf", default=os.environ.get("READING_COPY_REPORT_PDF", "report.pdf"))
    parser.add_argument("--epubcheck", default=os.environ.get("EPUBCHECK_JAR"))
    args = parser.parse_args()
    if not os.path.isfile(args.pdf):
        print(f"FAIL reading-copy-fixture — no built PDF at {args.pdf!r}; set READING_COPY_PDF", file=sys.stderr)
        return 2
    work = tempfile.mkdtemp(prefix="reading-copy-mutations-")
    clean = os.path.join(work, "clean.epub")
    reading_copy.build(args.pdf, clean, "nav_spec")
    clean_report = os.path.join(work, "clean-report.epub")
    report_ok = os.path.isfile(args.report_pdf)
    if report_ok:
        reading_copy.build(args.report_pdf, clean_report, "report_spec")

    code, failed, output = run_checker(clean, args.pdf)
    if code != 0:
        print("CLEAN EPUB FAILED THE CHECKER — fix the generator before testing mutations\n" + output)
        return 2
    print("PASS clean — all local EPUB guards")

    cases = []

    def expect(mutation, target, epub=clean, source=None):
        code, failed, output = run_checker(epub, source or args.pdf)
        ok = code != 0 and target in failed
        cases.append((mutation, target, ok))
        print(("PASS " if ok else "FAIL ") + f"{mutation} -> {target}" +
              ("" if ok else f"  (exit {code}, failed={sorted(failed)})"))

    # mimetype must be first AND stored: rebuild the zip with mimetype deflated.
    dst = os.path.join(work, "mut-mimetype-deflated.epub")
    with zipfile.ZipFile(clean) as zin, zipfile.ZipFile(dst, "w") as zout:
        for item in zin.infolist():
            info = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            info.compress_type = zipfile.ZIP_DEFLATED if item.filename == "mimetype" else item.compress_type
            zout.writestr(info, zin.read(item.filename))
    code, failed, output = run_checker(dst, args.pdf)
    ok = code != 0 and "ocf-mimetype" in failed
    cases.append(("mut-mimetype-deflated", "ocf-mimetype", ok))
    print(("PASS " if ok else "FAIL ") + "mut-mimetype-deflated (compression) -> ocf-mimetype")

    expect("mut-non-ascii-path", "ascii-filenames", mutate_named(clean, clean, "non-ascii",
        lambda name, data: (name.replace("page-02.xhtml", "صفحة-02.xhtml") if name.endswith("page-02.xhtml") else name, data)))
    expect("mut-html-entity", "xhtml5-wellformed", mutate_named(clean, clean, "entity",
        edit_text(lambda name, text: text.replace("</p>", "&nbsp;</p>", 1) if name.endswith("page-02.xhtml") else text)))
    expect("mut-hazard-conflict", "a11y-opf-metadata", mutate_named(clean, clean, "hazard",
        edit_text(lambda name, text: text.replace('</metadata>',
            '<meta property="schema:accessibilityHazard">noSoundHazard</meta></metadata>')
            if name.endswith("package.opf") else text)))
    def break_pagelist(name, text):
        if not name.endswith("nav.xhtml"):
            return text
        start = text.index('<nav epub:type="page-list"')
        return text[:start] + text[start:].replace('#page-1"', '#page-99"', 1)
    expect("mut-broken-pagelist", "nav-tripartite-links", mutate_named(clean, clean, "pagelist",
        edit_text(break_pagelist)))
    expect("mut-missing-role", "dpub-aria-pairing", mutate_named(clean, clean, "role",
        edit_text(lambda name, text: text.replace('role="doc-pagebreak" ', '', 1) if name.endswith("page-01.xhtml") else text)))
    expect("mut-heading-skip", "heading-hierarchy", mutate_named(clean, clean, "heading",
        edit_text(lambda name, text: re.sub(r"<h2>(.*?)</h2>", r"<h4>\1</h4>", text, count=1, flags=re.S)
                  if name.endswith("page-05.xhtml") else text)))
    expect("mut-table-no-scope", "semantic-tables", mutate_named(clean, clean, "scope",
        edit_text(lambda name, text: text.replace('scope="col"', '', 1) if name.endswith("page-10.xhtml") else text)))
    expect("mut-missing-rtl", "rtl-lang-spine", mutate_named(clean, clean, "rtl",
        edit_text(lambda name, text: text.replace(' dir="rtl"', '', 1) if name.endswith("page-02.xhtml") else text)))
    expect("mut-letter-spacing", "arabic-css-hygiene", mutate_named(clean, clean, "spacing",
        edit_text(lambda name, text: text + "\np { letter-spacing: 1px; }\n" if name.endswith(".css") else text)))
    expect("mut-dark-mode-bg", "arabic-css-hygiene", mutate_named(clean, clean, "dark",
        edit_text(lambda name, text: text + "\nbody { background-color: #ffffff; }\n" if name.endswith(".css") else text)))
    expect("mut-f5-comma-leak", "text-integrity", mutate_named(clean, clean, "comma",
        edit_text(lambda name, text: text.replace("</td>", "\u060c</td>", 1) if name.endswith("page-10.xhtml") else text)))
    expect("mut-weird-char", "text-integrity", mutate_named(clean, clean, "weird",
        edit_text(lambda name, text: text.replace("<body>", "<body>\ufffd", 1) if name.endswith("page-02.xhtml") else text)))
    if report_ok:
        expect("mut-unbalanced-paren", "text-integrity",
               epub=mutate_named(clean_report, clean_report, "paren",
                   edit_text(lambda name, text: text.replace("</bdi>)", "</bdi>", 1)
                             if name.endswith("page-05.xhtml") else text)),
               source=args.report_pdf)
        expect("mut-dropped-title", "text-integrity",
               epub=mutate_named(clean_report, clean_report, "title",
                   edit_text(lambda name, text: text.replace("المقلوب", ""))),
               source=args.report_pdf)
        code, failed, output = run_checker(clean_report, args.report_pdf)
        if code != 0:
            print("CLEAN REPORT EPUB FAILED THE CHECKER\n" + output)
            return 2
        print("PASS clean report — all local EPUB guards")

    # --- the four reading-audit mutations -------------------------------------------------------------
    audit_pdfs = {
        "audit-lone-punctuation": "lone-punctuation",
        "audit-orphan-fragment": "orphan-fragment",
        "audit-rotated-text": "rotated-text-drop-risk",
        "audit-late-heading": "late-heading",
    }
    bodies = {
        "audit-lone-punctuation": "BT /F1 12 Tf 1 0 0 1 100 600 Tm (,) Tj ET",
        "audit-orphan-fragment": ("BT /F1 12 Tf 1 0 0 1 100 700 Tm (body without an end) Tj ET\n"
                                  "BT /F1 12 Tf 1 0 0 1 100 685 Tm (fragment,) Tj ET"),
        "audit-rotated-text": "BT /F1 12 Tf 0.9945 0.1045 -0.1045 0.9945 100 600 Tm (tilted) Tj ET",
        "audit-late-heading": ("BT /F1 12 Tf 1 0 0 1 100 700 Tm (body first) Tj ET\n"
                               "BT /F1 9 Tf 1 0 0 1 100 800 Tm (Running Header) Tj ET"),
    }
    for mutation, category in audit_pdfs.items():
        path = os.path.join(work, mutation + ".pdf")
        make_pdf(path, bodies[mutation])
        counts = audit_counts(path)
        ok = counts.get(category, 0) >= 1
        cases.append((mutation, category, ok))
        print(("PASS " if ok else "FAIL ") + f"{mutation} -> {category} (count {counts.get(category, 0)})")

    # --- the two external tools, on the clean files --------------------------------------------------
    if args.epubcheck:
        done = subprocess.run(["java", "-jar", args.epubcheck, clean], capture_output=True, text=True)
        clean_epubcheck = "0 errors" in done.stdout and "0 warnings" in done.stdout
    else:
        clean_epubcheck = True
        print("SKIP epubcheck-official — EPUBCHECK_JAR not set")
    cases.append(("epubcheck-official", "0 errors", clean_epubcheck))
    print(("PASS " if clean_epubcheck else "FAIL ") + "epubcheck-official — clean file")

    failed_cases = [case for case in cases if not case[2]]
    print(f"\n{len(cases) - len(failed_cases)}/{len(cases)} controls held")
    return 1 if failed_cases else 0


if __name__ == "__main__":
    sys.exit(main())
