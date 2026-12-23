#!/usr/bin/env python3
"""The negative-mutation suite for the reading copy: every guard must FAIL by name when its defect is injected.

WHY A MUTATION SUITE
A gate that has never failed is a gate nobody has tested. This file builds the clean EPUB from the source, asserts
the clean checker passes, then mutates ONE thing per case and demands `FAIL <check-name>` from
`scripts/check_reading_copy.py` (a subprocess — the checker never imports the generator). The audit categories and
the @Voice calibration path get the same treatment on small synthetic PDFs/EPUBs.

THE 16 EPUB GUARDS + OPT-IN inline-images + 7 AUDIT CATEGORIES
  ocf-mimetype · ocf-container · ascii-filenames · xhtml5-wellformed · epubcheck-official ·
  a11y-opf-metadata · nav-tripartite-links · dpub-aria-pairing · heading-hierarchy · semantic-tables ·
  ace-by-daisy · rtl-lang-spine · arabic-css-hygiene · embedded-fonts · text-integrity · source-text-exact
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

import lxml.html  # noqa: E402
import pikepdf  # noqa: E402

import reading_copy  # noqa: E402
import check_reading_copy  # noqa: E402


def run_checker(epub, source_pdf, spec, extra=(), allow_skip=True):
    command = [sys.executable, os.path.join(HERE, "check_reading_copy.py"), epub,
               "--source-pdf", source_pdf, "--spec", spec]
    if allow_skip:
        command.append("--allow-skip")
    command.extend(extra)
    done = subprocess.run(command, capture_output=True, text=True)
    failed = set(re.findall(r"^FAIL (\S+)", done.stdout, re.M))
    return done.returncode, failed, done.stdout + done.stderr


def mutate_pdf_manifest(src, dst, change):
    """Rewrite the PDF's embedded manifest.json with `change(manifest)` (as postprocess writes it)."""
    with pikepdf.open(src) as pdf:
        if "manifest.json" not in pdf.attachments:
            raise RuntimeError("the source PDF carries no manifest.json attachment")
        manifest = json.loads(pdf.attachments["manifest.json"].get_file().read_bytes())
        if change(manifest) is None:
            raise RuntimeError("the manifest mutation did not apply")
        data = json.dumps(manifest, ensure_ascii=False, indent=1).encode()
        del pdf.attachments["manifest.json"]
        spec = pikepdf.AttachedFileSpec(pdf, data, mime_type="application/json", filename="manifest.json")
        spec.obj["/AFRelationship"] = pikepdf.Name("/Source")
        spec.obj["/Params"] = pikepdf.Dictionary(ModDate=pikepdf.String("D:20261412150000+03'00'"))
        pdf.attachments["manifest.json"] = spec
        pdf.Root.AF = pikepdf.Array([item.obj for item in pdf.attachments.values()])
        pdf.save(dst)


def flip_hash(manifest, key):
    value = str(manifest.get(key) or "")
    if not value:
        return None
    manifest[key] = ("0" if value[0] != "0" else "1") + value[1:]
    return manifest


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


def add_entry(clean, name, entry_name, entry_data):
    out = os.path.join(os.path.dirname(clean), f"mut-{name}.epub")
    with zipfile.ZipFile(clean) as zin, zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            info = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            info.compress_type = item.compress_type
            zout.writestr(info, zin.read(item.filename))
        info = zipfile.ZipInfo(entry_name, date_time=zin.infolist()[0].date_time)
        info.compress_type = zipfile.ZIP_DEFLATED
        zout.writestr(info, entry_data)
    return out


def drop_entry(clean, name, entry_name):
    out = os.path.join(os.path.dirname(clean), f"mut-{name}.epub")
    with zipfile.ZipFile(clean) as zin, zipfile.ZipFile(out, "w") as zout:
        for item in zin.infolist():
            if item.filename == entry_name:
                continue
            info = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            info.compress_type = item.compress_type
            zout.writestr(info, zin.read(item.filename))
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


class _ImageSpec:
    EPUB_INLINE_IMAGES = True


def image_fixture():
    """A minimal opt-in reading copy for the image guard's negative controls (independent of any built PDF)."""
    opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">\n'
        '  <metadata><meta property="schema:accessMode">visual</meta></metadata>\n'
        '  <manifest>\n'
        '    <item id="img1" href="images/panel.jpg" media-type="image/jpeg"/>\n'
        '    <item id="p1" href="text/page-01.xhtml" media-type="application/xhtml+xml"/>\n'
        '  </manifest>\n'
        '</package>'
    )
    xhtml = (
        '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
        '<img src="../images/panel.jpg" alt="لوحة نجد"/>'
        '</body></html>'
    )
    return {
        "EPUB/package.opf": opf.encode("utf-8"),
        "EPUB/text/page-01.xhtml": xhtml.encode("utf-8"),
        "EPUB/images/panel.jpg": b"jpeg-bytes",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pdf", default=os.environ.get("READING_COPY_PDF", "guide-v3-ar.pdf"))
    parser.add_argument("--report-pdf", default=os.environ.get("READING_COPY_REPORT_PDF", "report.pdf"))
    parser.add_argument("--epubcheck", default=os.environ.get("EPUBCHECK_JAR"))
    parser.add_argument("--ace", default=os.environ.get("ACE_CMD", "npx --yes @daisy/ace@1.4.6"))
    parser.add_argument("--embed-pdf", default=os.environ.get("READING_COPY_EMBED_PDF"),
                        help="optional built PDF whose spec declares EPUB_EMBED_FONTS (local only: najd-gift.pdf)")
    parser.add_argument("--embed-spec", default=os.environ.get("READING_COPY_EMBED_SPEC", "najd_gift_spec"))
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

        def record(mutation, target, ok, kind="negative"):
            cases.append((mutation, target, bool(ok), kind))
            print(("PASS " if ok else "FAIL ") + f"{mutation} -> {target}")

        def expect(mutation, target, epub=clean, source=None, spec="nav_spec", kind="negative", require=None):
            code, failed, output = run_checker(epub, source or args.pdf, spec)
            ok = code != 0 and target in failed and (require is None or require in output)
            record(mutation, target, ok, kind)

        # An arrow chain isolates each name in print; the reading copy drops the arrows and must join the names,
        # while isolates with text between them stay apart.
        latin = '<bdi dir="ltr" lang="en" xml:lang="en">'
        for label, markup, want in (
                ("unit-arrow-chain-joined", '<p>س: <bdi dir="ltr">&rlm;HTML</bdi> <svg></svg> <bdi dir="ltr">Chrome</bdi> '
                 '<svg></svg> <bdi dir="ltr">PyMuPDF</bdi> ع</p>', f"س: {latin}HTML Chrome PyMuPDF</bdi> ع"),
                ("unit-separate-names-kept", '<p><bdi dir="ltr">HTML</bdi> ثم <bdi dir="ltr">Chrome</bdi></p>',
                 f"{latin}HTML</bdi> ثم {latin}Chrome</bdi>")):
            got = reading_copy.collapse(reading_copy.inline(lxml.html.fromstring(markup)))
            record(label, "ltr-phrase", got == want, "positive")

        # mimetype must be first AND stored: rebuild the zip with mimetype deflated.
        dst = os.path.join(work, "mut-mimetype-deflated.epub")
        with zipfile.ZipFile(clean) as zin, zipfile.ZipFile(dst, "w") as zout:
            for item in zin.infolist():
                info = zipfile.ZipInfo(item.filename, date_time=item.date_time)
                info.compress_type = zipfile.ZIP_DEFLATED if item.filename == "mimetype" else item.compress_type
                zout.writestr(info, zin.read(item.filename))
        code, failed, output = run_checker(dst, args.pdf, "nav_spec")
        ok = code != 0 and "ocf-mimetype" in failed
        record("mut-mimetype-deflated", "ocf-mimetype", ok)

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
        expect("mut-bdi-missing-lang", "rtl-lang-spine", mutate_named(clean, "bdilang",
            edit_text(lambda name, text: text.replace(' lang="en" xml:lang="en"', '', 1)
                      if name.endswith("page-13.xhtml") else text)),
            require="without lang=en")
        expect("mut-letter-spacing", "arabic-css-hygiene", mutate_named(clean, "spacing",
            edit_text(lambda name, text: text + "\np { letter-spacing: 1px; }\n" if name.endswith(".css") else text)))
        expect("mut-dark-mode-bg", "arabic-css-hygiene", mutate_named(clean, "dark",
            edit_text(lambda name, text: text + "\nbody { background-color: #ffffff; }\n" if name.endswith(".css") else text)))
        expect("mut-css-direction", "arabic-css-hygiene", mutate_named(clean, "direction",
            edit_text(lambda name, text: text + "\np { direction: rtl; }\n" if name.endswith(".css") else text)))
        expect("mut-font-face-undeclared", "embedded-fonts", mutate_named(clean, "fontface",
            edit_text(lambda name, text: text + "\n@font-face { font-family: \"Intruder\"; src: url(\"../fonts/Intruder.ttf\") format(\"truetype\"); }\n"
                      if name.endswith(".css") else text)), require="no EPUB_EMBED_FONTS")
        font_file_mut = add_entry(clean, "fontfile", "EPUB/fonts/Intruder.ttf", b"not a font")
        expect("mut-font-file-undeclared", "embedded-fonts", font_file_mut, require="no EPUB_EMBED_FONTS")
        expect("mut-f5-comma-leak", "text-integrity", mutate_named(clean, "comma",
            edit_text(lambda name, text: text.replace("</td>", "\u060c</td>", 1) if name.endswith("page-10.xhtml") else text)),
            require="F-5 separator")
        expect("mut-weird-char", "text-integrity", mutate_named(clean, "weird",
            edit_text(lambda name, text: text.replace("<body>", "<body>\ufffd", 1) if name.endswith("page-02.xhtml") else text)),
            require="U+FFFD")
        expect("mut-arabic-span-split", "text-integrity", mutate_named(clean, "span",
            edit_text(lambda name, text: text.replace("<main>", "<main>\n<p><span>المل</span>ف</p>", 1)
                      if name.endswith("page-05.xhtml") else text)),
            require="splits an Arabic word")
        expect("mut-split-ltr-bdi", "text-integrity", mutate_named(clean, "splitbdi",
            edit_text(lambda name, text: text.replace(
                '<bdi dir="ltr" lang="en" xml:lang="en">WCAG 2.1 AA</bdi>',
                '<bdi dir="ltr" lang="en" xml:lang="en">WCAG 2.1</bdi> '
                '<bdi dir="ltr" lang="en" xml:lang="en">AA</bdi>', 1)
                if name.endswith("page-13.xhtml") else text)),
            require="adjacent <bdi")
        expect("mut-swapped-order", "text-integrity", mutate_named(clean, "order",
            edit_text(lambda name, text: text.replace(
                '<p class="eyebrow">خريطة الدليل</p>\n<h1>جدول المحتويات</h1>',
                '<h1>جدول المحتويات</h1>\n<p class="eyebrow">خريطة الدليل</p>', 1)
                if name.endswith("page-03.xhtml") else text)),
            require="reading order differs")
        expect("mut-empty-inline-tag", "text-integrity", mutate_named(clean, "emptyinline",
            edit_text(lambda name, text: text.replace("</p>", "<i></i></p>", 1)
                      if name.endswith("page-02.xhtml") else text)),
            require="empty inline")
        expect("mut-orphan-separator", "text-integrity", mutate_named(clean, "dot",
            edit_text(lambda name, text: text.replace('<p class="ttl">· التالي</p>',
                                                      '<p class="ttl">·</p>', 1)
                      if name.endswith("page-07.xhtml") else text)),
            require="dangling separator")
        expect("mut-split-lists", "text-integrity", mutate_named(clean, "splitlist",
            edit_text(lambda name, text: text.replace("</li>\n<li>",
                '</li>\n</ul>\n<ul class="bug-list">\n<li>', 1)
                if name.endswith("page-14.xhtml") else text)),
            require="consecutive sibling <ul>/<ol>")
        expect("mut-backmatter-as-cover", "dpub-aria-pairing", mutate_named(clean, "backcover",
            edit_text(lambda name, text: text.replace('<section epub:type="backmatter">',
                '<section epub:type="cover">', 1) if name.endswith("page-17.xhtml") else text)),
            require='no epub:type="backmatter"')
        expect("mut-backmatter-as-backcover", "dpub-aria-pairing", mutate_named(clean, "backcover2",
            edit_text(lambda name, text: text.replace('<section epub:type="backmatter">',
                '<section epub:type="backcover">', 1) if name.endswith("page-17.xhtml") else text)),
            require="backcover is not an SSV 1.1 term")
        expect("mut-feature-printpagenumbers", "a11y-opf-metadata", mutate_named(clean, "feature",
            edit_text(lambda name, text: text.replace(
                '<meta property="schema:accessibilityFeature">pageBreakMarkers</meta>',
                '<meta property="schema:accessibilityFeature">printPageNumbers</meta>', 1)
                if name.endswith("package.opf") else text)),
            require="deprecated printPageNumbers")
        expect("mut-dropped-field", "text-integrity", mutate_named(clean, "field",
            edit_text(lambda name, text: text.replace(
                '<input type="text" aria-label="اسم القارئ أو المراجع"/>', '', 1)
                if name.endswith("page-15.xhtml") else text)),
            require="field label is not paired")
        expect("mut-swapped-field-label", "text-integrity", mutate_named(clean, "fieldswap",
            edit_text(lambda name, text: text.replace(
                'aria-label="اسم القارئ أو المراجع"', 'aria-label="TMP_FIELD"', 1).replace(
                'aria-label="الجهة أو المؤسسة"', 'aria-label="اسم القارئ أو المراجع"', 1).replace(
                'aria-label="TMP_FIELD"', 'aria-label="الجهة أو المؤسسة"', 1)
                if name.endswith("page-15.xhtml") else text)),
            require="field label is not paired")
        expect("mut-isolated-big", "text-integrity", mutate_named(clean, "big",
            edit_text(lambda name, text: text.replace("</main>", "<p class=\"big\">٣</p>\n</main>", 1)
                      if name.endswith("page-05.xhtml") else text)),
            require="isolated metric <p class=\"big\">")
        expect("mut-dd-margin-reset", "text-integrity", mutate_named(clean, "ddreset",
            edit_text(lambda name, text: text.replace("dl, dt, dd { margin: 0; padding: 0; }",
                                                      "dl, dt, dd { margin: 0 0 0 40px; padding: 0; }", 1)
                      if name.endswith("reading.css") else text)),
            require="dl/dt/dd margin:0 padding:0 reset")
        expect("mut-pagebreak-source", "a11y-opf-metadata", mutate_named(clean, "source",
            edit_text(lambda name, text: re.sub(r'(<meta property="pageBreakSource">)[^<]+',
                                                r'\1wrong.pdf', text, count=1)
                      if name.endswith("package.opf") else text)),
            require="pageBreakSource")
        if report_ok:
            expect("mut-unbalanced-paren", "text-integrity",
                   epub=mutate_named(clean_report, "paren",
                       edit_text(lambda name, text: text.replace("في)", "في", 1)
                                 if name.endswith("page-05.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="unbalanced parentheses")
            expect("mut-dropped-title", "text-integrity",
                   epub=mutate_named(clean_report, "title",
                       edit_text(lambda name, text: text.replace("المقلوب", ""))),
                   source=args.report_pdf, spec="report_spec", require="words missing")
            expect("mut-reversed-latin", "text-integrity",
                   epub=mutate_named(clean_report, "latin",
                       edit_text(lambda name, text: text.replace("pdf.js", "js.pdf", 1)
                                 if name.endswith("page-05.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="Latin terms")
            expect("mut-dropped-number", "text-integrity",
                   epub=mutate_named(clean, "number",
                       edit_text(lambda name, text: text.replace("٢٧٨", "", 1)
                                 if name.endswith("page-12.xhtml") else text)),
                   require="words missing")
            expect("mut-dropped-single-digit", "text-integrity",
                   epub=mutate_named(clean_report, "singledigit",
                       edit_text(lambda name, text: text.replace("<li><b>٠</b> مخالفة", "<li>مخالفة", 1)
                                 if name.endswith("page-13.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="words missing")
            expect("mut-glyphbox-undelimited", "text-integrity",
                   epub=mutate_named(clean_report, "glyphbox",
                       edit_text(lambda name, text: text.replace('.glyphbox::before { content: "("; }',
                                                                  '.glyphbox::before { content: ""; }', 1)
                                 if name.endswith("styles/reading.css") else text)),
                   source=args.report_pdf, spec="report_spec", require="glyph box is not delimited")
            expect("mut-extra-letter", "source-text-exact",
                   epub=mutate_named(clean, "extraletter",
                       edit_text(lambda name, text: text.replace("الوثيقة المرجعية العليا",
                                                                  "الوثيقة المرجعيةة العليا", 1)
                                 if name.endswith("page-01.xhtml") else text)),
                   require="extra 1")
            expect("mut-space-before-punctuation", "source-text-exact",
                   epub=mutate_named(clean_report, "spacepunct",
                       edit_text(lambda name, text: text.replace(">Bleed،</bdi>", ">Bleed ،</bdi>", 1)
                                 if name.endswith("page-13.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="extra 1")
            expect("mut-dropped-ref-link", "text-integrity",
                   epub=mutate_named(clean_report, "reflink",
                       edit_text(lambda name, text: re.sub(
                           r'<li><a href="[^"]+">(.*?)</a></li>',
                           r'<li>\1</li>', text, count=1)
                           if name.endswith("page-16.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="reference row has 0 links")
            expect("mut-swapped-ref-url", "text-integrity",
                   epub=mutate_named(clean_report, "refswap",
                       edit_text(lambda name, text: text.replace(
                           'href="https://github.com/IBM/plex"', 'href="TMP_URL"', 1).replace(
                           'href="https://pymupdf.readthedocs.io"', 'href="https://github.com/IBM/plex"', 1).replace(
                           'href="TMP_URL"', 'href="https://pymupdf.readthedocs.io"', 1)
                           if name.endswith("page-16.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="reference hrefs do not match spec.REF_URLS")
            expect("mut-toc-unlinked", "text-integrity",
                   epub=mutate_named(clean_report, "tocunlinked",
                       edit_text(lambda name, text: re.sub(
                           r'<li><a href="page-[^"]+">(.*?)</a></li>',
                           r'<li>\1</li>', text, count=1)
                           if name.endswith("page-03.xhtml") else text)),
                   source=args.report_pdf, spec="report_spec", require="TOC row link missing or wrong")
            code, failed, output = run_checker(clean_report, args.report_pdf, "report_spec")
            if code != 0:
                print("CLEAN REPORT EPUB FAILED THE CHECKER\n" + output)
                return 2
            print("PASS clean report — all local EPUB guards")

        # --- checker binding refusals: the checker itself must reject each forgery ----------------------
        expect("mut-forged-identifier", "a11y-opf-metadata", mutate_named(clean, "identifier",
            edit_text(lambda name, text: re.sub(r'(<dc:identifier id="bookid">urn:uuid:)([0-9a-f])',
                lambda m: m.group(1) + ("0" if m.group(2) != "0" else "1"), text, count=1)
                if name.endswith("package.opf") else text)), require="dc:identifier")
        expect("mut-forged-modified", "a11y-opf-metadata", mutate_named(clean, "modified",
            edit_text(lambda name, text: re.sub(r'(<meta property="dcterms:modified">)[^<]+',
                r'\g<1>1999-01-01T00:00:00Z', text, count=1)
                if name.endswith("package.opf") else text)), require="dcterms:modified")
        forged_source = os.path.join(work, "mut-forged-source.pdf")
        mutate_pdf_manifest(args.pdf, forged_source, lambda man: flip_hash(man, "source_sha256"))
        expect("mut-forged-source-sha", "a11y-opf-metadata", clean, source=forged_source,
               require="manifest source_sha256 does not match")
        forged_render = os.path.join(work, "mut-forged-render.pdf")
        mutate_pdf_manifest(args.pdf, forged_render, lambda man: flip_hash(man, "rendered_sha256"))
        expect("mut-forged-rendered-sha", "a11y-opf-metadata", clean, source=forged_render,
               require="manifest rendered_sha256 does not match")
        code, failed, output = run_checker(clean, args.pdf, "nav_spec", allow_skip=False)
        record("mut-no-allow-skip", "checker refuses a run with skipped external guards",
               code != 0 and "REFUSED" in output)

        # --- binding refusal + baseline regression controls -----------------------------------------
        binding_ok = False
        try:
            reading_copy.build(args.report_pdf, os.path.join(work, "wrong-source.epub"), "nav_spec")
        except reading_copy.ReadingCopyError:
            binding_ok = True
        record("binding-wrong-source", "ReadingCopyError", binding_ok)

        baseline_path = os.path.join(work, "regressed-baseline.json")
        with open(baseline_path, "w", encoding="utf-8") as fh:
            json.dump({os.path.basename(args.pdf): {"late-heading": []}}, fh)
        done = subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), args.pdf,
                               "--spec", "nav_spec", "--baseline", baseline_path],
                              capture_output=True, text=True)
        baseline_ok = done.returncode != 0 and "late-heading" in (done.stdout + done.stderr)
        record("baseline-regression", "exit 1", baseline_ok)

        missing_baseline = os.path.join(work, "missing-key.json")
        with open(missing_baseline, "w", encoding="utf-8") as fh:
            json.dump({"not-guide.pdf": {"late-heading": []}}, fh)
        done = subprocess.run([sys.executable, os.path.join(HERE, "reading_audit.py"), args.pdf,
                               "--spec", "nav_spec", "--baseline", missing_baseline],
                              capture_output=True, text=True)
        key_ok = done.returncode != 0 and "no entry" in (done.stdout + done.stderr)
        record("baseline-missing-key", "exit 1", key_ok)

        # --- inline-image guard: synthetic fixtures, runs in CI without the owner's PDF -----------------
        clean_images = image_fixture()
        clean_problems = check_reading_copy.image_problems(clean_images, _ImageSpec)
        record("image-guard-clean", "image_problems([])", not clean_problems)
        alt_bad = image_fixture()
        alt_bad["EPUB/text/page-01.xhtml"] = alt_bad["EPUB/text/page-01.xhtml"].replace(
            'alt="لوحة نجد"'.encode("utf-8"), b'alt=""')
        record("mut-image-empty-alt", "inline-images",
               any("empty alt" in p for p in check_reading_copy.image_problems(alt_bad, _ImageSpec)))
        missing_bad = image_fixture()
        del missing_bad["EPUB/images/panel.jpg"]
        record("mut-image-archive-missing", "inline-images",
               any("missing from archive" in p for p in check_reading_copy.image_problems(missing_bad, _ImageSpec)))
        manifest_bad = image_fixture()
        manifest_bad["EPUB/images/extra.jpg"] = b"extra"
        record("mut-image-undeclared", "inline-images",
               any("undeclared image file" in p for p in check_reading_copy.image_problems(manifest_bad, _ImageSpec)))
        href_bad = image_fixture()
        href_bad["EPUB/text/page-01.xhtml"] = href_bad["EPUB/text/page-01.xhtml"].replace(
            b"../images/panel.jpg", b"../images/none.jpg")
        record("mut-image-href-broken", "inline-images",
               any("does not resolve" in p for p in check_reading_copy.image_problems(href_bad, _ImageSpec)))
        visual_bad = image_fixture()
        visual_bad["EPUB/package.opf"] = visual_bad["EPUB/package.opf"].replace(
            b'<meta property="schema:accessMode">visual</meta>', b"")
        record("mut-image-no-visual", "inline-images",
               any("accessMode visual is missing" in p for p in check_reading_copy.image_problems(visual_bad, _ImageSpec)))

        # --- optional embedded-font path (local only: najd-gift.pdf + najd_gift_spec) -------------------
        if args.embed_pdf:
            if not os.path.isfile(args.embed_pdf):
                print(f"FAIL reading-copy-embed — no PDF at {args.embed_pdf!r}")
                return 2
            embed_spec = reading_copy.load_spec(args.embed_spec)
            declared = list(getattr(embed_spec, "EPUB_EMBED_FONTS", None) or [])
            if not declared:
                print(f"FAIL reading-copy-embed — {args.embed_spec} declares no EPUB_EMBED_FONTS")
                return 2
            clean_embed = os.path.join(work, "clean-embed.epub")
            reading_copy.build(args.embed_pdf, clean_embed, args.embed_spec)
            code, failed, output = run_checker(clean_embed, args.embed_pdf, args.embed_spec)
            if code != 0:
                print("CLEAN EMBEDDED-FONT EPUB FAILED THE CHECKER\n" + output)
                return 2
            print("PASS clean embedded fonts — all local EPUB guards")
            first = declared[0]["href"]
            expect("mut-embed-font-dropped", "embedded-fonts",
                   drop_entry(clean_embed, "embed-drop", "EPUB/" + first),
                   source=args.embed_pdf, spec=args.embed_spec, require="missing from archive")
            corrupt = mutate_named(clean_embed, "embed-corrupt",
                lambda name, data: (name, b"not a font" if name == "EPUB/" + first else data))
            expect("mut-embed-font-corrupt", "embedded-fonts", corrupt,
                   source=args.embed_pdf, spec=args.embed_spec, require="not a readable")
            no_face = mutate_named(clean_embed, "embed-noface",
                edit_text(lambda name, text: re.sub(r"@font-face\s*\{[^}]*\}\n?", "", text)
                          if name.endswith(".css") else text))
            expect("mut-embed-font-noface", "embedded-fonts", no_face,
                   source=args.embed_pdf, spec=args.embed_spec, require="missing @font-face")
            no_manifest = mutate_named(clean_embed, "embed-nomanifest",
                edit_text(lambda name, text: re.sub(r'\s*<item id="[^"]*" href="' + re.escape(first) + r'"[^>]*/>', "", text)
                          if name.endswith("package.opf") else text))
            expect("mut-embed-font-not-in-manifest", "embedded-fonts", no_manifest,
                   source=args.embed_pdf, spec=args.embed_spec, require="not listed in package.opf")
            extra_font = add_entry(clean_embed, "embed-extra", "EPUB/fonts/Intruder.ttf", b"not a font")
            expect("mut-embed-font-extra", "embedded-fonts", extra_font,
                   source=args.embed_pdf, spec=args.embed_spec, require="undeclared font file")
            fallback_only = mutate_named(clean_embed, "embed-fallback",
                edit_text(lambda name, text: text.replace('font-family: "Najd", ', 'font-family: ')
                          if name.endswith(".css") else text))
            expect("mut-embed-font-not-default", "embedded-fonts", fallback_only,
                   source=args.embed_pdf, spec=args.embed_spec, require="body font-family does not start")

        # purity must fail when a source word is missing; a gate that never failed is not a gate.
        purity_epub = mutate_named(clean, "purity",
            edit_text(lambda name, text: text.replace("خالص", "")
                      if name.endswith("page-05.xhtml") else text))
        done = subprocess.run([sys.executable, os.path.join(HERE, "check_reading_purity.py"), purity_epub,
                               "--spec", "nav_spec"], capture_output=True, text=True)
        purity_ok = done.returncode != 0 and "missing" in (done.stdout + done.stderr)
        record("purity-negative", "missing word", purity_ok)

        if report_ok:
            # The reversed-pair witness is allowed on report page 5 only; the same text on page 6 must fail.
            scoped_epub = mutate_named(clean_report, "witness-scope",
                edit_text(lambda name, text: text.replace("<main>", "<main>\n<p>» إلى الحافظة «</p>", 1)
                          if name.endswith("page-06.xhtml") else text))
            done = subprocess.run([sys.executable, os.path.join(HERE, "check_reading_purity.py"), scoped_epub,
                                   "--spec", "report_spec"], capture_output=True, text=True)
            scoped_ok = (done.returncode != 0 and "forbidden witnesses" in (done.stdout + done.stderr)
                         and "page 6" in (done.stdout + done.stderr))
            record("purity-witness-scope", "witness outside report page 5 fails", scoped_ok)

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
            "audit-sibling-split": ("sibling-split-risk",
                "BT /F1 12 Tf 1 0 0 1 100 700 Tm (Emerald) Tj ET\n"
                "BT /F1 12 Tf 1 0 0 1 100 685 Tm (#AAAAAA) Tj ET"),
            "audit-weird-char": ("weird-char", r"BT /F1 12 Tf 1 0 0 1 100 600 Tm (\001) Tj ET"),
            "audit-missing-source": ("missing-source-text", "BT /F1 12 Tf 1 0 0 1 100 600 Tm (untagged body word) Tj ET"),
        }
        for mutation, (category, body) in audit_cases.items():
            path = os.path.join(work, mutation + ".pdf")
            make_pdf(path, body, pua=(mutation == "audit-weird-char"))
            counts = audit_counts(path)
            ok = counts.get(category, 0) >= 1
            record(mutation, category, ok)
            print(f"  {mutation} -> {category} (count {counts.get(category, 0)})")

        late_h2 = os.path.join(work, "audit-late-h2.pdf")
        make_tagged_pdf(late_h2)
        done, data = audit_json(late_h2)
        late_rows = data.get("findings", {}).get("late-heading", [])
        ok = any(row.get("kind") == "heading-h2" for row in late_rows)
        record("mut-audit-late-h2", "late-heading[heading-h2]", ok)
        print(f"  kinds={[row.get('kind') for row in late_rows]}")

        # --- calibration path with a clean, committed-style fixture ---------------------------------
        calibration_pdf = os.path.join(work, "calibration.pdf")
        make_pdf(calibration_pdf, "BT /F1 12 Tf 1 0 0 1 100 600 Tm (one two) Tj ET")
        reference = os.path.join(work, "reference.epub")
        make_reference_epub(reference)
        done, data = audit_json(calibration_pdf, ("--reference-epub", reference))
        ok = done.returncode == 0 and (data.get("calibration") or {}).get("reference_total") == 3
        record("calibration-reference", "reference_total=3", ok, kind="calibration")
        print(f"  reference_total={(data.get('calibration') or {}).get('reference_total')}")

        # --- external tools, counted only when actually executed --------------------------------------
        if args.epubcheck:
            done = subprocess.run(["java", "-jar", args.epubcheck, "-u", clean], capture_output=True, text=True)
            ok = done.returncode == 0 and "Messages: 0 fatals / 0 errors / 0 warnings / 0 infos / 0 usage" in done.stdout
            record("epubcheck-official", "0/0/0/0 usage", ok, kind="external")
        else:
            print("SKIP epubcheck-official — EPUBCHECK_JAR not set (not counted as PASS)")

        if args.ace:
            outdir = os.path.join(work, "ace-clean")
            done = subprocess.run([*args.ace.split(), "-E", "-o", outdir, clean], capture_output=True, text=True)
            report_path = os.path.join(outdir, "report.json")
            ok = False
            if os.path.isfile(report_path):
                report = json.load(open(report_path, encoding="utf-8"))
                ok = (done.returncode == 0 and report["earl:result"]["earl:outcome"] == "pass"
                      and all(a["earl:result"]["earl:outcome"] == "pass" for a in report["assertions"]))
            record("ace-by-daisy", "pass", ok, kind="external")
        else:
            print("SKIP ace-by-daisy — ACE_CMD not set (not counted as PASS)")

        failed_cases = [case for case in cases if not case[2]]
        tally = {}
        for _, _, ok, kind in cases:
            tally.setdefault(kind, [0, 0])
            tally[kind][0 if ok else 1] += 1
        parts = []
        for kind, label in (("negative", "negative controls"),
                            ("calibration", "calibration fixture"),
                            ("external", "external tools")):
            held, bad = tally.get(kind, [0, 0])
            parts.append(f"{held}/{held + bad} {label}")
        print("\n" + " · ".join(parts))
        return 1 if failed_cases else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
