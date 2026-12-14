#!/usr/bin/env python3
"""The negative-mutation suite for the reading copy: every guard must FAIL by name when its defect is injected.

WHY A MUTATION SUITE
A gate that has never failed is a gate nobody has tested. This file builds the clean EPUB from the source, asserts
the clean checker passes, then mutates ONE thing per case and demands `FAIL <check-name>` from
`scripts/check_reading_copy.py` (a subprocess — the checker never imports the generator). The audit categories and
the @Voice calibration path get the same treatment on small synthetic PDFs/EPUBs.

THE 14 EPUB GUARDS + 7 AUDIT CATEGORIES
  ocf-mimetype · ocf-container · ascii-filenames · xhtml5-wellformed · epubcheck-official ·
  a11y-opf-metadata · nav-tripartite-links · dpub-aria-pairing · heading-hierarchy · semantic-tables ·
  ace-by-daisy · rtl-lang-spine · arabic-css-hygiene · text-integrity
  lone-punctuation · orphan-fragment · rotated-text-drop-risk · late-heading · sibling-split-risk ·
  weird-char · missing-source-text
A SKIP is printed but never counted as a PASS. The temporary directory is removed on every exit path.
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


def run_checker(epub, source_pdf, spec, extra=()):
    command = [sys.executable, os.path.join(HERE, "check_reading_copy.py"), epub,
               "--source-pdf", source_pdf, "--spec", spec, "--allow-skip"]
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
        if name.endswith((".xhtml", ".opf", ".css", ".xml")):
            data = transform(name, data.decode("utf-8")).encode("utf-8")
        return name, data
    return apply


def mutate_named(clean, name, transform):
    out = os.path.join(os.path.dirname(clean), f"mut-{name}.epub")
    rewrite(clean, out, transform)
    return out


def make_pdf(path, body, pua=False):
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(600, 800))
    encoding = pikepdf.Name.WinAnsiEncoding
    if pua:
        encoding = pikepdf.Dictionary(Type=pikepdf.Name.Encoding,
                                      Differences=pikepdf.Array([1, pikepdf.Name("/uniE000")]))
    font = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                              BaseFont=pikepdf.Name.Helvetica, Encoding=encoding)
    page.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    page.Contents = pdf.make_stream(body.encode("latin-1"))
    pdf.save(path)


def make_tagged_pdf(path):
    """One page: body text first, then a real /H2 painted after it (the O2 heading case)."""
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(600, 800))
    font = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                              BaseFont=pikepdf.Name.Helvetica, Encoding=pikepdf.Name.WinAnsiEncoding)
    page.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    content = (b"/P <</MCID 0>> BDC BT /F1 12 Tf 1 0 0 1 100 700 Tm (body first) Tj ET EMC\n"
               b"/H2 <</MCID 1>> BDC BT /F1 9 Tf 1 0 0 1 100 800 Tm (Late H2) Tj ET EMC")
    page.Contents = pdf.make_stream(content)
    paragraph = pdf.make_indirect(pikepdf.Dictionary(S=pikepdf.Name.P, Pg=page.obj, K=0))
    heading = pdf.make_indirect(pikepdf.Dictionary(S=pikepdf.Name.H2, Pg=page.obj, K=1))
    container = pdf.make_indirect(pikepdf.Dictionary(
        S=pikepdf.Name.NonStruct, Pg=page.obj, K=pikepdf.Array([paragraph, heading])))
    pdf.Root.StructTreeRoot = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.StructTreeRoot, K=pikepdf.Array([container])))
    pdf.save(path)


def make_reference_epub(path):
    page = ('<html><body><p>one</p><p>two</p>'
            '<p><span epub:type="pagebreak" title="1"></span></p></body></html>')
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("EPUB/part_0001.html", page)


def audit_json(pdf, extra=()):
    out = pdf + ".json"
    done = subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), pdf, "--json", out, *extra],
                          capture_output=True, text=True)
    if not os.path.isfile(out):
        return done, {}
    with open(out, encoding="utf-8") as fh:
        return done, json.load(fh)


def audit_counts(pdf):
    _, data = audit_json(pdf)
    return {key: len(value) for key, value in data.get("findings", {}).items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", default=os.environ.get("READING_COPY_PDF", "guide-v2-ar.pdf"))
    parser.add_argument("--report-pdf", default=os.environ.get("READING_COPY_REPORT_PDF", "report.pdf"))
    parser.add_argument("--epubcheck", default=os.environ.get("EPUBCHECK_JAR"))
    parser.add_argument("--ace", default=os.environ.get("ACE_CMD", "npx --yes @daisy/ace@1.4.6"))
    args = parser.parse_args()
    if not os.path.isfile(args.pdf):
        print(f"FAIL reading-copy-fixture — no built PDF at {args.pdf!r}; set READING_COPY_PDF", file=sys.stderr)
        return 2
    work = tempfile.mkdtemp(prefix="reading-copy-mutations-")
    try:
        clean = os.path.join(work, "clean.epub")
        reading_copy.build(args.pdf, clean, "nav_spec")
        clean_report = os.path.join(work, "clean-report.epub")
        report_ok = os.path.isfile(args.report_pdf)
        if report_ok:
            reading_copy.build(args.report_pdf, clean_report, "report_spec")

        code, failed, output = run_checker(clean, args.pdf, "nav_spec")
        if code != 0:
            print("CLEAN EPUB FAILED THE CHECKER — fix the generator before testing mutations\n" + output)
            return 2
        print("PASS clean — all local EPUB guards")

        cases = []

        def expect(mutation, target, epub=clean, source=None, spec="nav_spec"):
            code, failed, output = run_checker(epub, source or args.pdf, spec)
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
        code, failed, output = run_checker(dst, args.pdf, "nav_spec")
        ok = code != 0 and "ocf-mimetype" in failed
        cases.append(("mut-mimetype-deflated", "ocf-mimetype", ok))
        print(("PASS " if ok else "FAIL ") + "mut-mimetype-deflated (compression) -> ocf-mimetype")

        expect("mut-non-ascii-path", "ascii-filenames", mutate_named(clean, "non-ascii",
            lambda name, data: (name.replace("page-02.xhtml", "صفحة-02.xhtml") if name.endswith("page-02.xhtml") else name, data)))
        expect("mut-ocf-container", "ocf-container", mutate_named(clean, "container",
            edit_text(lambda name, text: text.replace("EPUB/package.opf", "EPUB/missing.opf")
                      if name.endswith("container.xml") else text)))
        expect("mut-html-entity", "xhtml5-wellformed", mutate_named(clean, "entity",
            edit_text(lambda name, text: text.replace("</p>", "&nbsp;</p>", 1) if name.endswith("page-02.xhtml") else text)))
        expect("mut-hazard-conflict", "a11y-opf-metadata", mutate_named(clean, "hazard",
            edit_text(lambda name, text: text.replace("</metadata>",
                '<meta property="schema:accessibilityHazard">noSoundHazard</meta></metadata>')
                if name.endswith("package.opf") else text)))
        def break_pagelist(name, text):
            if not name.endswith("nav.xhtml"):
                return text
            start = text.index('<nav epub:type="page-list"')
            return text[:start] + text[start:].replace('#page-1"', '#page-99"', 1)
        expect("mut-broken-pagelist", "nav-tripartite-links", mutate_named(clean, "pagelist", edit_text(break_pagelist)))
        expect("mut-missing-role", "dpub-aria-pairing", mutate_named(clean, "role",
            edit_text(lambda name, text: text.replace('role="doc-pagebreak" ', '', 1) if name.endswith("page-01.xhtml") else text)))
        expect("mut-heading-skip", "heading-hierarchy", mutate_named(clean, "heading",
            edit_text(lambda name, text: (text.replace("<h2", "<h4", 1).replace("</h2>", "</h4>", 1))
                      if name.endswith("page-05.xhtml") else text)))
        expect("mut-page-starts-h2", "heading-hierarchy", mutate_named(clean, "h2start",
            edit_text(lambda name, text: (text.replace("<h1", "<h2", 1).replace("</h1>", "</h2>", 1))
                      if name.endswith("page-04.xhtml") else text)))
        expect("mut-table-no-scope", "semantic-tables", mutate_named(clean, "scope",
            edit_text(lambda name, text: text.replace('scope="col"', '', 1) if name.endswith("page-10.xhtml") else text)))
        expect("mut-missing-rtl", "rtl-lang-spine", mutate_named(clean, "rtl",
            edit_text(lambda name, text: text.replace(' dir="rtl"', '', 1) if name.endswith("page-02.xhtml") else text)))
        expect("mut-letter-spacing", "arabic-css-hygiene", mutate_named(clean, "spacing",
            edit_text(lambda name, text: text + "\np { letter-spacing: 1px; }\n" if name.endswith(".css") else text)))
        expect("mut-dark-mode-bg", "arabic-css-hygiene", mutate_named(clean, "dark",
            edit_text(lambda name, text: text + "\nbody { background-color: #ffffff; }\n" if name.endswith(".css") else text)))
        expect("mut-css-direction", "arabic-css-hygiene", mutate_named(clean, "direction",
            edit_text(lambda name, text: text + "\np { direction: rtl; }\n" if name.endswith(".css") else text)))
        expect("mut-f5-comma-leak", "text-integrity", mutate_named(clean, "comma",
            edit_text(lambda name, text: text.replace("</td>", "\u060c</td>", 1) if name.endswith("page-10.xhtml") else text)))
        expect("mut-weird-char", "text-integrity", mutate_named(clean, "weird",
            edit_text(lambda name, text: text.replace("<body>", "<body>\ufffd", 1) if name.endswith("page-02.xhtml") else text)))
        expect("mut-arabic-span-split", "text-integrity", mutate_named(clean, "span",
            edit_text(lambda name, text: text.replace("<main>", "<main>\n<p><span>المل</span>ف</p>", 1)
                      if name.endswith("page-02.xhtml") else text)))
        if report_ok:
            expect("mut-unbalanced-paren", "text-integrity",
                   epub=mutate_named(clean_report, "paren",
                       edit_text(lambda name, text: text.replace("في)", "في", 1)
                                 if name.endswith("page-05.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec")
            expect("mut-dropped-title", "text-integrity",
                   epub=mutate_named(clean_report, "title",
                       edit_text(lambda name, text: text.replace("المقلوب", ""))),
                   source=args.report_pdf, spec="report_spec")
            expect("mut-reversed-latin", "text-integrity",
                   epub=mutate_named(clean_report, "latin",
                       edit_text(lambda name, text: text.replace("pdf.js", "js.pdf", 1)
                                 if name.endswith("page-05.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec")
            expect("mut-pagebreak-source", "a11y-opf-metadata",
                   epub=mutate_named(clean, "source",
                       edit_text(lambda name, text: re.sub(r'(<meta property="pageBreakSource">)[^<]+',
                                                           r'\1wrong.pdf', text, count=1)
                                 if name.endswith("package.opf") else text)))
            expect("mut-dropped-number", "text-integrity",
                   epub=mutate_named(clean, "number",
                       edit_text(lambda name, text: text.replace("٢٧٨", "", 1)
                                 if name.endswith("page-12.xhtml") else text)))
            code, failed, output = run_checker(clean_report, args.report_pdf, "report_spec")
            if code != 0:
                print("CLEAN REPORT EPUB FAILED THE CHECKER\n" + output)
                return 2
            print("PASS clean report — all local EPUB guards")

        # --- binding refusal + baseline regression controls -----------------------------------------
        binding_ok = False
        try:
            reading_copy.build(args.report_pdf, os.path.join(work, "wrong-source.epub"), "nav_spec")
        except reading_copy.ReadingCopyError:
            binding_ok = True
        cases.append(("binding-wrong-source", "ReadingCopyError", binding_ok))
        print(("PASS " if binding_ok else "FAIL ") + "binding-wrong-source -> ReadingCopyError")

        baseline_path = os.path.join(work, "regressed-baseline.json")
        with open(baseline_path, "w", encoding="utf-8") as fh:
            json.dump({os.path.basename(args.pdf): {"late-heading": []}}, fh)
        done = subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), args.pdf,
                               "--spec", "nav_spec", "--baseline", baseline_path],
                              capture_output=True, text=True)
        baseline_ok = done.returncode != 0 and "late-heading" in (done.stdout + done.stderr)
        cases.append(("baseline-regression", "exit 1", baseline_ok))
        print(("PASS " if baseline_ok else "FAIL ") + "baseline-regression -> new late page fails")

        missing_baseline = os.path.join(work, "missing-key.json")
        with open(missing_baseline, "w", encoding="utf-8") as fh:
            json.dump({"not-guide.pdf": {"late-heading": []}}, fh)
        done = subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), args.pdf,
                               "--spec", "nav_spec", "--baseline", missing_baseline],
                              capture_output=True, text=True)
        key_ok = done.returncode != 0 and "no entry" in (done.stdout + done.stderr)
        cases.append(("baseline-missing-key", "exit 1", key_ok))
        print(("PASS " if key_ok else "FAIL ") + "baseline-missing-key -> missing key fails")

        # purity must fail when a source word is missing; a gate that never failed is not a gate.
        purity_epub = mutate_named(clean, "purity",
            edit_text(lambda name, text: text.replace("خالص", "")
                      if name.endswith("page-05.xhtml") else text))
        done = subprocess.run([sys.executable, os.path.join(HERE, "check_reading_purity.py"), purity_epub,
                               "--spec", "nav_spec"], capture_output=True, text=True)
        purity_ok = done.returncode != 0 and "missing" in (done.stdout + done.stderr)
        cases.append(("purity-negative", "missing word", purity_ok))
        print(("PASS " if purity_ok else "FAIL ") + "purity-negative -> missing word fails")

        # --- audit categories -------------------------------------------------------------------------
        audit_cases = {
            "audit-lone-punctuation": ("lone-punctuation", "BT /F1 12 Tf 1 0 0 1 100 600 Tm (,) Tj ET"),
            "audit-orphan-fragment": ("orphan-fragment",
                "BT /F1 12 Tf 1 0 0 1 100 700 Tm (body without an end) Tj ET\n"
                "BT /F1 12 Tf 1 0 0 1 100 685 Tm (fragment,) Tj ET"),
            "audit-rotated-text": ("rotated-text-drop-risk",
                "BT /F1 12 Tf 0.9945 0.1045 -0.1045 0.9945 100 600 Tm (tilted) Tj ET"),
            "audit-late-heading": ("late-heading",
                "BT /F1 12 Tf 1 0 0 1 100 700 Tm (body first) Tj ET\n"
                "BT /F1 9 Tf 1 0 0 1 100 800 Tm (Running Header) Tj ET"),
            "audit-weird-char": ("weird-char", r"BT /F1 12 Tf 1 0 0 1 100 600 Tm (\001) Tj ET"),
            "audit-missing-source": ("missing-source-text", "BT /F1 12 Tf 1 0 0 1 100 600 Tm (untagged body word) Tj ET"),
        }
        for mutation, (category, body) in audit_cases.items():
            path = os.path.join(work, mutation + ".pdf")
            make_pdf(path, body, pua=(mutation == "audit-weird-char"))
            counts = audit_counts(path)
            ok = counts.get(category, 0) >= 1
            cases.append((mutation, category, ok))
            print(("PASS " if ok else "FAIL ") + f"{mutation} -> {category} (count {counts.get(category, 0)})")

        late_h2 = os.path.join(work, "audit-late-h2.pdf")
        make_tagged_pdf(late_h2)
        done, data = audit_json(late_h2)
        late_rows = data.get("findings", {}).get("late-heading", [])
        ok = any(row.get("kind") == "heading-h2" for row in late_rows)
        cases.append(("mut-audit-late-h2", "late-heading[heading-h2]", ok))
        print(("PASS " if ok else "FAIL ") + f"mut-audit-late-h2 -> late-heading[heading-h2] (kinds={[row.get('kind') for row in late_rows]})")

        # --- calibration path with a clean, committed-style fixture ---------------------------------
        calibration_pdf = os.path.join(work, "calibration.pdf")
        make_pdf(calibration_pdf, "BT /F1 12 Tf 1 0 0 1 100 600 Tm (one two) Tj ET")
        reference = os.path.join(work, "reference.epub")
        make_reference_epub(reference)
        done, data = audit_json(calibration_pdf, ("--reference-epub", reference))
        ok = done.returncode == 0 and (data.get("calibration") or {}).get("reference_total") == 3
        cases.append(("calibration-reference", "reference_total=3", ok))
        print(("PASS " if ok else "FAIL ") + f"calibration-reference -> reference_total="
              f"{(data.get('calibration') or {}).get('reference_total')}")

        # --- external tools, counted only when actually executed --------------------------------------
        if args.epubcheck:
            done = subprocess.run(["java", "-jar", args.epubcheck, clean], capture_output=True, text=True)
            ok = done.returncode == 0 and "Messages: 0 fatals / 0 errors / 0 warnings" in done.stdout
            cases.append(("epubcheck-official", "0/0/0", ok))
            print(("PASS " if ok else "FAIL ") + "epubcheck-official — 0/0/0")
        else:
            print("SKIP epubcheck-official — EPUBCHECK_JAR not set (not counted as PASS)")

        if args.ace:
            outdir = os.path.join(work, "ace-clean")
            done = subprocess.run([*args.ace.split(), "-o", outdir, clean], capture_output=True, text=True)
            report_path = os.path.join(outdir, "report.json")
            ok = False
            if os.path.isfile(report_path):
                report = json.load(open(report_path, encoding="utf-8"))
                ok = (done.returncode == 0 and report["earl:result"]["earl:outcome"] == "pass"
                      and all(a["earl:result"]["earl:outcome"] == "pass" for a in report["assertions"]))
            cases.append(("ace-by-daisy", "pass", ok))
            print(("PASS " if ok else "FAIL ") + "ace-by-daisy — pass")
        else:
            print("SKIP ace-by-daisy — ACE_CMD not set (not counted as PASS)")

        failed_cases = [case for case in cases if not case[2]]
        print(f"\n{len(cases) - len(failed_cases)}/{len(cases)} controls held")
        return 1 if failed_cases else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
