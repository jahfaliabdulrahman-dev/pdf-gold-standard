#!/usr/bin/env python3
"""Build a standards-compliant READING COPY (EPUB 3.3 + EPUB Accessibility 1.1) from a built PDF.

WHAT IT DOES
The printed PDF is the artifact that ships; this tool derives a reflowable, screen-reader-readable edition from
the same file without touching the PDF, its markup or its stylesheet. The source of truth is the PDF itself:

  · glyphs and geometry come from `scripts/reading_pdf.py` (PDFium text + the page's text matrices);
  · block roles (H1/H2, P, L, Table/TR/TH/TD) come from the tagged structure tree the build already writes;
  · running headers/footers and the navigation strip are removed by the specification's measured furniture bands,
    which is the same rule that tags them `/Artifact` in the printed file;
  · the F-5 table separator (`3 Tr` U+060C) is dropped by its render mode, so the reading copy carries the cell's
    visible text and nothing else.

WHY THE TAGGED TREE, NOT A TEXT DUMP
Chrome tags the blocks it paints: headings are H1/H2, the reader matrix is a real Table with TR/TH/TD, the cards
are paragraphs. Reconstructing those semantics from line boxes would be a second, weaker guess. The reading copy
therefore follows the tag tree's ORDER and uses geometry only for what tags cannot express: line breaks, run
direction, and joining a styled span back to its word.

OUTPUT CONTRACT (checked by `scripts/check_reading_copy.py`, which imports none of this file)
  · OCF: `mimetype` first, `ZIP_STORED`, exactly `application/epub+zip` (20 bytes), ASCII paths, no BOM.
  · `EPUB/package.opf`: EPUB 3.3 metadata + EPUB Accessibility 1.1 discovery data, `pageBreakSource`, and
    `<spine page-progression-direction="rtl">`.
  · `EPUB/nav.xhtml`: `toc` + `page-list` + `landmarks`, every link resolving to a real id.
  · one XHTML per PDF page, `<section epub:type="chapter|part|cover">`, a pagebreak span with its ARIA role and
    label, `<main>` around the page's flow, semantic tables with `<caption>`, `<thead>`, `<th scope>`.
  · Arabic/RTL hygiene: `lang="ar" xml:lang="ar" dir="rtl"` everywhere, no letter-spacing, `line-height: 1.7`,
    no solid paragraph backgrounds, Latin runs isolated in `<bdi dir="ltr">`.

USAGE
    python3 scripts/reading_copy.py guide-v2-ar.pdf guide.epub --spec nav_spec
    PDF_SPEC=report_spec python3 scripts/reading_copy.py report.pdf report.epub
"""
import argparse
import hashlib
import html
import importlib
import os
import re
import sys
import zipfile
from uuid import NAMESPACE_URL, uuid5

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for path in (ROOT, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import pikepdf  # noqa: E402

import reading_pdf  # noqa: E402

XHTML_NS = "http://www.w3.org/1999/xhtml"
EPUB_NS = "http://www.idpf.org/2007/ops"
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
LATIN_RUN = re.compile(r"((?:[A-Za-z][A-Za-z0-9]*(?:[/.+_-][A-Za-z0-9]+)*)|(?:[0-9]+(?:\.[0-9]+)?%?))")
CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]")


class ReadingCopyError(RuntimeError):
    """A build that would produce a lying EPUB is refused by name, never repaired silently."""


def load_spec(name):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(name)


def xml_escape(text):
    return html.escape(text, quote=False).replace("\u00a0", "&#160;")


def isolate_latin(text):
    """Wrap every Latin/digit run in `<bdi dir="ltr">`; escaping happens per piece, never before the regex.

    Escaping first (`&amp;` -> `&<bdi>amp</bdi>;`) is a measured trap: any `&` or `<` in body text became
    malformed XML. The regex runs on the raw string and each piece is escaped on its own.
    """
    pieces = []
    position = 0
    for match in LATIN_RUN.finditer(text):
        pieces.append(xml_escape(text[position:match.start()]))
        pieces.append(f'<bdi dir="ltr">{xml_escape(match.group(1))}</bdi>')
        position = match.end()
    pieces.append(xml_escape(text[position:]))
    return "".join(pieces)


def clean_text(text):
    text = CONTROL.sub("", text)
    text = " ".join(text.split())
    # A Latin token followed by a colon/comma/comma-like mark is one unit; the assembly's script-boundary space
    # must not turn «PDF:» into «PDF :». Arabic commas already carry their own spacing in the source.
    text = re.sub(r"\s+([:،؛.!?])", r"\1", text)
    # The assembly joins a Latin parenthetical to the Arabic word it follows when the boxes touch; the source has
    # a space. Two measured repairs keep the reading copy from printing «أبل(PDFKit)» or «معلنة:لا».
    text = re.sub(r"([\u0600-\u06FF])\(", r"\1 (", text)
    text = re.sub(r"\(\s+(?=[A-Za-z\u0600-\u06FF])", "(", text)
    text = re.sub(r"([\u0600-\u06FF])\s+\)", r"\1)", text)
    text = re.sub(r"\s+\)(?=[\s—]|$)", ")", text)
    text = re.sub(r":(?=[\u0600-\u06FF])", ": ", text)
    return text


def toc_repair(text, toc_title):
    """Use the document's own outline to restore spaces the PDF lost inside a heading.

    Measured: the rotated report heading is extracted as «الإصلاحوالإثبات» while the outline declares
    «القسم الثاني — الإصلاح والإثبات». When the heading (spaces removed) is a substring of the outline title
    (spaces removed), the outline's exact span — with its spaces — is the better text, and it comes from the
    document's own metadata rather than a hand-written exception.
    """
    if not text or not toc_title:
        return text
    target = re.sub(r"\s+", "", text)
    outline = re.sub(r"\s+", "", toc_title)
    if not target or target not in outline:
        return text
    start = outline.index(target)
    count = 0
    for index, char in enumerate(toc_title):
        if not char.isspace():
            if count == start:
                begin = index
            count += 1
            if count == start + len(target):
                end = index + 1
                return toc_title[begin:end]
    return text


def in_furniture(chars, spec, state=None):
    """Drop the page's running furniture using the specification's measured bands.

    The bands describe body pages: the navigation strip sits at 765–815 pt and the running footer at 0–60 pt.
    A cover has neither — its eyebrow and version line occupy those same coordinates as CONTENT (measured: the
    guide cover's «الوثيقة المرجعية العليا» sits at y=768 and its version line at y=38). Applying the body-page
    bands to a cover deletes real text, so cover pages are exempt and the exemption is named here.
    """
    if state and state.get("cover"):
        return list(chars)
    bands = getattr(spec, "FURNITURE_BANDS", ())
    kept = []
    for ch in chars:
        if any(low <= ch["y"] <= high for low, high in bands):
            continue
        kept.append(ch)
    return kept


def role_of(spec):
    """{1-based page: (level, title)} from the document's own outline — one source for nav and sections."""
    toc = getattr(spec, "TOC", None)
    if not toc:
        raise ReadingCopyError(f"{spec.__name__} declares no TOC — the reading copy needs the document's outline")
    return {int(page): (int(level), str(title)) for level, title, page in toc}


def page_kind(page, toc, total):
    entry = toc.get(page)
    title = entry[1] if entry else ""
    if title.strip().startswith("الغلاف"):
        return "cover"
    if title.strip().startswith("القسم"):
        return "part"
    return "chapter"


def heading_level(role, state):
    level = int(role[2]) if role in (f"/H{i}" for i in range(1, 7)) else 1
    previous = state.get("heading", 0)
    if previous and level > previous + 1:
        level = previous + 1
    if level < 1:
        level = 1
    state["heading"] = level
    return level


def table_html(element, chars, spec, caption, state):
    rows = [child for child in element["children"] if child["role"] == "/TR"]
    if not rows:
        return ""
    header = []
    body = []
    for index, row in enumerate(rows):
        cells = []
        for cell in row["children"]:
            if cell["role"] not in ("/TH", "/TD"):
                continue
            text = clean_text(reading_pdf.assemble_text(reading_pdf.element_chars(cell, chars), drop_separators=True))
            if not text and not reading_pdf.element_chars(cell, chars):
                continue
            cells.append((cell["role"], text))
        if not cells:
            continue
        if index == 0:
            header = cells
        else:
            body.append(cells)
    if not header and not body:
        return ""
    if not any(role == "/TH" for role, _ in header):
        header = [("/TH", text) for _, text in header]
    out = ['<div class="table-wrap" dir="rtl">', "<table>",
           f"<caption>{isolate_latin(caption)}</caption>", "<thead><tr>"]
    for role, text in header:
        scope = "col"
        out.append(f'<th scope="{scope}">{isolate_latin(text)}</th>')
    out.append("</tr></thead>")
    if body:
        out.append("<tbody>")
        for row in body:
            out.append("<tr>")
            for column, (role, text) in enumerate(row):
                if role == "/TH" and column == 0:
                    out.append(f'<th scope="row">{isolate_latin(text)}</th>')
                else:
                    out.append(f"<td>{isolate_latin(text)}</td>")
            out.append("</tr>")
        out.append("</tbody>")
    out.append("</table></div>")
    return "\n".join(out)


def render_element(element, chars, spec, state):
    """The element's HTML blocks. A container is recursed into, never flattened into a paragraph of its children."""
    role = element["role"]
    own = in_furniture(reading_pdf.element_chars(element, chars), spec, state)
    if role in ("/NonStruct", "/Document", "/Part", "/Sect", "/Div", "/Artifact"):
        rendered = [render_element(child, chars, spec, state) for child in element["children"]]
        rendered = [part for part in rendered if part]
        if rendered:
            return "\n".join(rendered)
        text = clean_text(reading_pdf.assemble_text(own, drop_separators=True))
        return f"<p>{isolate_latin(text)}</p>" if text else ""

    if role in ("/H1", "/H2", "/H3", "/H4", "/H5", "/H6"):
        # The heading's own glyphs, including a rotated word (the cover title is H1 + a 6° run in the same H1).
        text = clean_text(reading_pdf.assemble_text(own, drop_separators=True))
        if not text:
            return ""
        text = toc_repair(text, state.get("toc_title", ""))
        level = heading_level(role, state)
        state["last_heading"] = text
        state["headings"].append((level, text))
        return f"<h{level}>{isolate_latin(text)}</h{level}>"

    if role == "/Table":
        caption = state.get("last_heading") or getattr(spec, "DOC_TITLE", "جدول")
        state["tables"] += 1
        return table_html(element, chars, spec, caption, state)

    if role == "/L":
        items = [child for child in element["children"] if child["role"] == "/LI"]
        if items:
            lis = []
            for item in items:
                text_chars = in_furniture(reading_pdf.element_chars(item, chars), spec, state)
                text = clean_text(reading_pdf.assemble_text(text_chars, drop_separators=True))
                if text:
                    lis.append(f"<li>{isolate_latin(text)}</li>")
            if lis:
                return "<ul>\n" + "\n".join(lis) + "\n</ul>"
        text = clean_text(reading_pdf.assemble_text(own, drop_separators=True))
        return f"<p>{isolate_latin(text)}</p>" if text else ""

    if role == "/P":
        text = clean_text(reading_pdf.assemble_text(own, drop_separators=True))
        return f"<p>{isolate_latin(text)}</p>" if text else ""

    if role in ("/Figure", "/Form", "/Link", "/Span", "/TR", "/TH", "/TD"):
        return ""

    text = clean_text(reading_pdf.assemble_text(own, drop_separators=True))
    return f"<p>{isolate_latin(text)}</p>" if text else ""


def page_xhtml(page_number, body, spec, toc, total):
    kind = page_kind(page_number, toc, total)
    entry = toc.get(page_number)
    title = entry[1] if entry else f"{spec.DOC_TITLE} — صفحة {page_number}"
    label = str(page_number).translate(ARABIC_DIGITS)
    # DPUB-ARIA 1.1 defines `doc-cover` for an IMAGE (spec §doc-cover, example: <img role="doc-cover">), and
    # EPUBCheck 5.4.0/5.3.0 reject it on <section> (RSC-005). A text-only reading copy therefore keeps the
    # `epub:type="cover"` semantic and adds no role; chapter/part take their documented section roles.
    role_attr = "" if kind == "cover" else f' role="doc-{kind}"'
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_NS}" lang="ar" xml:lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>{xml_escape(title)}</title>
  <link rel="stylesheet" type="text/css" href="../styles/reading.css"/>
</head>
<body>
<section epub:type="{kind}"{role_attr}>
  <span epub:type="pagebreak" role="doc-pagebreak" aria-label="صفحة {label}" id="page-{page_number}"></span>
  <main>
{body}
  </main>
</section>
</body>
</html>
"""


def _toc_list(entries, level):
    """Nested `<ol>` for (page, (level, title)) entries; every inner list sits inside its parent `<li>`."""
    lines = ["<ol>"]
    index = 0
    while index < len(entries):
        page, (item_level, title) = entries[index]
        if item_level < level:
            break
        if item_level > level:
            item_level = level
        children = []
        following = index + 1
        while following < len(entries) and entries[following][1][0] > item_level:
            children.append(entries[following])
            following += 1
        lines.append(f'<li><a href="text/page-{page:02d}.xhtml#page-{page}">{xml_escape(title)}</a>')
        if children:
            lines.append(_toc_list(children, item_level + 1))
        lines.append("</li>")
        index = following
    lines.append("</ol>")
    return "\n".join(lines)


def nav_xhtml(spec, toc, total):
    entries = sorted(toc.items())
    toc_markup = _toc_list(entries, entries[0][1][0] if entries else 1)
    contents_page = next((page for page, (_, title) in entries if "المحتويات" in title), 3)

    pages = []
    for page in sorted(toc):
        label = str(page).translate(ARABIC_DIGITS)
        pages.append(f'<li><a href="text/page-{page:02d}.xhtml#page-{page}">{label}</a></li>')

    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_NS}" lang="ar" xml:lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>الفهرس — {xml_escape(spec.DOC_TITLE)}</title>
  <link rel="stylesheet" type="text/css" href="styles/reading.css"/>
</head>
<body>
<nav epub:type="toc" role="doc-toc">
  <h1>الفهرس</h1>
{toc_markup}
</nav>
<nav epub:type="page-list" role="doc-pagelist" hidden="hidden">
  <h1>الصفحات</h1>
  <ol>
{chr(10).join(pages)}
  </ol>
</nav>
<nav epub:type="landmarks" hidden="hidden">
  <h1>المعالم</h1>
  <ol>
    <li><a epub:type="cover" href="text/page-01.xhtml#page-1">الغلاف</a></li>
    <li><a epub:type="toc" href="text/page-{contents_page:02d}.xhtml#page-{contents_page}">الفهرس</a></li>
    <li><a epub:type="bodymatter" href="text/page-04.xhtml#page-4">المتن</a></li>
  </ol>
</nav>
</body>
</html>
"""


def package_opf(spec, toc, total, modified, identifier, source_name):
    manifest = ['    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '    <item id="css" href="styles/reading.css" media-type="text/css"/>']
    spine = []
    for page in range(1, total + 1):
        manifest.append(f'    <item id="page-{page:02d}" href="text/page-{page:02d}.xhtml" '
                        f'media-type="application/xhtml+xml"/>')
        spine.append(f'    <itemref idref="page-{page:02d}"/>')
    language = getattr(spec, "XMP_LANGUAGE", "ar")
    summary = ("نسخة قراءة نصية مشتقة من ملف PDF المطبوع نفسه: العناوين والجداول والفهرس وترقيم الصفحات "
               "محفوظة دلاليًا، والنص العربي بترتيبه المنطقي، والقراءات اللاتينية معزولة، بلا خلفيات صلبة "
               "تكسر الوضع الليلي.")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{language}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{identifier}</dc:identifier>
    <dc:title>{xml_escape(spec.DOC_TITLE)}</dc:title>
    <dc:language>{language}</dc:language>
    <dc:creator>Eng. Abdulrahman Jahfali</dc:creator>
    <dc:source>{xml_escape(source_name)}</dc:source>
    <meta property="dcterms:modified">{modified}</meta>
    <meta property="dcterms:conformsTo">EPUB Accessibility 1.1 - WCAG 2.1 Level AA</meta>
    <meta property="a11y:certifiedBy">pdf-gold-standard reading-copy gate</meta>
    <meta property="pageBreakSource">{xml_escape(source_name)}</meta>
    <meta property="schema:accessMode">textual</meta>
    <meta property="schema:accessModeSufficient">textual</meta>
    <meta property="schema:accessibilityFeature">structuralNavigation</meta>
    <meta property="schema:accessibilityFeature">tableOfContents</meta>
    <meta property="schema:accessibilityFeature">pageNavigation</meta>
    <meta property="schema:accessibilityHazard">none</meta>
    <meta property="schema:accessibilitySummary">{xml_escape(summary)}</meta>
  </metadata>
  <manifest>
{chr(10).join(manifest)}
  </manifest>
  <spine page-progression-direction="rtl">
{chr(10).join(spine)}
  </spine>
</package>
"""


CSS = """/* Reading copy: Arabic-first, night-mode safe. No letter-spacing (it breaks Arabic joining),
   no solid backgrounds on body/paragraphs (they defeat reader themes), line-height >= 1.65 for diacritics.
   `direction` is deliberately absent: the EPUB CSS profile forbids it (EPUBCheck CSS-001); the RTL direction
   lives on the XHTML `dir` attribute. */
body {
  font-family: "Noto Naskh Arabic", "Amiri", "Geeza Pro", "Damascus", serif;
  line-height: 1.7;
  text-align: start;
  hyphens: none;
  margin: 1.2em;
}
h1, h2, h3 { line-height: 1.65; text-align: start; margin: 1.1em 0 0.5em; }
p { line-height: 1.7; margin: 0 0 0.9em; text-align: start; }
ul { line-height: 1.7; padding-inline-start: 1.4em; }
li { margin: 0 0 0.35em; }
.table-wrap { margin: 1em 0; }
table { border-collapse: collapse; width: 100%; line-height: 1.65; }
caption { font-weight: bold; text-align: start; padding: 0.35em 0; }
th, td { border: 1px solid currentColor; padding: 0.4em; text-align: start; vertical-align: top; }
th { font-weight: bold; }
nav ol { line-height: 1.7; }
"""


def modified_from_pdf(pdf_path):
    with pikepdf.open(pdf_path) as pdf:
        raw = str(pdf.docinfo.get("/ModDate", "") or "")
    match = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?", raw)
    if not match:
        return "2026-12-14T00:00:00Z"
    year, month, day, hour, minute, second = match.groups()
    try:
        values = [int(year), int(month), int(day), int(hour or 0), int(minute or 0), int(second or 0)]
    except ValueError:
        return "2026-12-14T00:00:00Z"
    if not (1 <= values[1] <= 12 and 1 <= values[2] <= 31 and values[3] <= 23
            and values[4] <= 59 and values[5] <= 59):
        return "2026-12-14T00:00:00Z"
    return f"{values[0]:04d}-{values[1]:02d}-{values[2]:02d}T{values[3]:02d}:{values[4]:02d}:{values[5]:02d}Z"


def write_epub(out_path, files, modified):
    """OCF: mimetype first and stored, the rest deflated, ASCII names only, no directory entries."""
    stamp = tuple(int(part) for part in re.split(r"[-T:Z]", modified)[:6])
    with zipfile.ZipFile(out_path, "w") as zf:
        info = zipfile.ZipInfo("mimetype", date_time=stamp)
        info.compress_type = zipfile.ZIP_STORED
        zf.writestr(info, b"application/epub+zip")
        for name in sorted(files):
            if not name.isascii():
                raise ReadingCopyError(f"non-ASCII path would fail PKG-012: {name!r}")
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            data = files[name]
            zf.writestr(info, data.encode("utf-8") if isinstance(data, str) else data)


def build(pdf_path, out_path, spec_name):
    spec = load_spec(spec_name)
    if not os.path.isfile(pdf_path):
        raise ReadingCopyError(f"PDF not found: {pdf_path}")
    pages = reading_pdf.read_pages(pdf_path)
    tree, page_count = reading_pdf.structure(pdf_path)
    declared = int(getattr(spec, "PAGES", page_count))
    if page_count != declared:
        raise ReadingCopyError(f"page count {page_count} != {spec_name}.PAGES {declared} — refusing to map pages by guess")
    toc = role_of(spec)
    if sorted(toc) != list(range(1, page_count + 1)):
        raise ReadingCopyError(f"{spec_name}.TOC does not cover every page: {sorted(toc)}")
    state = {"heading": 0, "last_heading": "", "headings": [], "tables": 0}
    files = {}
    page_words = 0
    for page in range(page_count):
        state["cover"] = page_kind(page + 1, toc, page_count) == "cover"
        state["toc_title"] = toc.get(page + 1, (0, ""))[1]
        blocks = reading_pdf.page_blocks(tree, page)
        rendered = [render_element(block, pages[page]["chars"], spec, state) for block in blocks]
        body = "\n  ".join(part for part in rendered if part)
        page_words += len(re.sub(r"<[^>]+>", " ", body).split())
        files[f"EPUB/text/page-{page + 1:02d}.xhtml"] = page_xhtml(page + 1, body, spec, toc, page_count)
    digest = hashlib.sha256(open(pdf_path, "rb").read()).hexdigest()
    identifier = f"urn:uuid:{uuid5(NAMESPACE_URL, f'pdf-gold-standard:{spec.DOC_TITLE}:{digest}')}"
    modified = modified_from_pdf(pdf_path)
    files["META-INF/container.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '  <rootfiles>\n'
        '    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>\n'
        '  </rootfiles>\n'
        '</container>\n')
    files["EPUB/package.opf"] = package_opf(spec, toc, page_count, modified, identifier, os.path.basename(pdf_path))
    files["EPUB/nav.xhtml"] = nav_xhtml(spec, toc, page_count)
    files["EPUB/styles/reading.css"] = CSS
    write_epub(out_path, files, modified)
    return {"pages": page_count, "tables": state["tables"], "headings": len(state["headings"]),
            "words": page_words, "bytes": os.path.getsize(out_path), "identifier": identifier,
            "modified": modified}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", help="the built PDF (guide-v2-ar.pdf, report.pdf, report-print.pdf)")
    parser.add_argument("out", help="output .epub")
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"),
                        help="document specification module (default: $PDF_SPEC or nav_spec)")
    args = parser.parse_args()
    try:
        result = build(args.pdf, args.out, args.spec)
    except ReadingCopyError as exc:
        print(f"READING-COPY REFUSED: {exc}", file=sys.stderr)
        return 2
    print(f"reading copy: {args.out}")
    print(f"  pages={result['pages']} tables={result['tables']} headings={result['headings']} "
          f"words={result['words']} bytes={result['bytes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
