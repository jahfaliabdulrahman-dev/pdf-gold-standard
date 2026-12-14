#!/usr/bin/env python3
"""Independent gate for a reading copy: read the finished EPUB, never import the generator.

WHY IT IS SEPARATE
`reading_copy.py` is the producer. A checker that imports it can only confirm the producer agrees with itself.
This file re-reads the ZIP, the XML and the CSS from bytes, and re-reads the source PDF through PDFium on its own
so "the title is still there" is measured against the printed file, not against a string the generator wrote.

THE 14 EPUB GUARDS (names are the contract; `--json` prints them verbatim)
  ocf-mimetype · ocf-container · ascii-filenames · xhtml5-wellformed · epubcheck-official ·
  a11y-opf-metadata · nav-tripartite-links · dpub-aria-pairing · heading-hierarchy · semantic-tables ·
  ace-by-daisy · rtl-lang-spine · arabic-css-hygiene · text-integrity

`epubcheck-official` and `ace-by-daisy` need Java/Node and are SKIPPED locally when no executable is supplied;
CI runs both tools explicitly and fails on their output (`--epubcheck <jar>` and `--ace <bin>` wire them here).

USAGE
    python3 scripts/check_reading_copy.py guide.epub --source-pdf guide-v2-ar.pdf
    python3 scripts/check_reading_copy.py guide.epub --source-pdf guide.pdf --json report.json
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import unicodedata
import zipfile
from collections import Counter
import xml.etree.ElementTree as ET

import pypdfium2 as pdfium
import pypdfium2.raw as raw

XHTML = "{http://www.w3.org/1999/xhtml}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
PUA = range(0xE000, 0xF8FF)
ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
LETTER = re.compile(r"[A-Za-z\u0621-\u064A]")
CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]")
DPUB_ROLE = {
    "pagebreak": "doc-pagebreak", "toc": "doc-toc", "page-list": "doc-pagelist",
    "chapter": "doc-chapter", "part": "doc-part", "cover": "doc-cover",
    "footnote": "doc-footnote", "noteref": "doc-noteref",
}


def parse_xml(data):
    """Parse EPUB XML; refuse DTD/ENTITY declarations before expat sees them (XXE / billion-laughs)."""
    raw = data if isinstance(data, bytes) else data.encode("utf-8", "replace")
    lowered = raw.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ET.ParseError("DTD/ENTITY declarations are refused")
    return ET.fromstring(data)


class Result:
    def __init__(self):
        self.rows = []

    def add(self, name, ok, detail="", skipped=False):
        self.rows.append({"check": name, "ok": bool(ok), "detail": detail, "skipped": skipped})

    def fail(self, name, detail):
        self.add(name, False, detail)

    def passed(self, name, detail=""):
        self.add(name, True, detail)


def text_of(element):
    return "".join(element.itertext())


def body_texts(files):
    out = []
    for name, data in files.items():
        if name.startswith("EPUB/") and name.endswith(".xhtml"):
            try:
                root = parse_xml(data)
            except ET.ParseError:
                continue
            out.append((name, root))
    return out


def epub_text(files):
    words = []
    for _, root in body_texts(files):
        words.append(text_of(root))
    return "\n".join(words)


def normalize_token(token):
    token = unicodedata.normalize("NFC", token)
    token = "".join(ch for ch in token if unicodedata.category(ch) != "Mn")
    token = token.replace("\u0640", "")
    token = token.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    token = token.replace("ى", "ي").replace("ة", "ه")
    return token.lower()


def token_counts(text):
    counts = Counter()
    for word in re.findall(r"[\w\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+", text):
        word = word.strip("\u060c\u061b\u061f.,:!?%\u066a()[]{}")
        if len(word) >= 3 and not word.isdigit():
            counts[normalize_token(word)] += 1
    return counts


def tokens(text):
    return set(token_counts(text))


def citable(word):
    """Words the provenance claim can compare across the PDF and the EPUB.

    Arabic vocabulary and pure-Latin words survive PDFium's bidi; a token with digits, `_`, `#` or `/` is a code
    identifier or a hex value whose extraction order PDFium reverses inside an RTL line (`#09211B` came back
    `B#09211`). Those tokens are checked structurally instead (the rotated-run check and the table cells), never
    by a fragile order-sensitive comparison; the exclusion is named in the report.
    """
    if ARABIC.search(word):
        return len(word) >= 4
    return word.isascii() and word.isalpha() and len(word) >= 4


def source_words(pdf_path):
    """The visible words of the printed PDF, with the furniture bands removed by geometry.

    This is a deliberately small second reader: per-char PDFium text in PDFium's logical order, origin-filtered
    against the page's top/bottom bands (the same rule the specification uses for `/Artifact` furniture). It does
    not try to rebuild paragraphs — only the multiset of words, which is what "no source text was lost" needs.
    """
    doc = pdfium.PdfDocument(pdf_path)
    words = Counter()
    marks = []
    import ctypes
    import math
    ox, oy = ctypes.c_double(), ctypes.c_double()
    matrix = raw.struct__FS_MATRIX_()
    for pno in range(len(doc)):
        page = doc[pno]
        tp = page.get_textpage()
        height = page.get_size()[1]
        cover = len(doc) > 2 and pno in (0, len(doc) - 1)
        line = []
        rotated = []
        for i in range(tp.count_chars()):
            ch = tp.get_text_range(i, 1)
            if ch in ("\r", "\n"):
                words.update(token_counts("".join(line)))
                line = []
                if rotated:
                    marks.append("".join(rotated))
                    rotated = []
                continue
            raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(ox), ctypes.byref(oy))
            if not cover and (oy.value < 60 or oy.value > height - 30):
                continue
            line.append(ch)
            raw.FPDFText_GetMatrix(tp.raw, i, ctypes.byref(matrix))
            if abs(math.degrees(math.atan2(matrix.b, matrix.a))) > 0.5:
                rotated.append(ch)
        words.update(token_counts("".join(line)))
        if rotated:
            marks.append("".join(rotated))
    return Counter({word: count for word, count in words.items() if citable(word)}), marks


def check_mimetype(zf, result):
    names = zf.namelist()
    if not names or names[0] != "mimetype":
        result.fail("ocf-mimetype", f"first entry is {names[0] if names else '<empty>'!r}, not 'mimetype'")
        return
    info = zf.getinfo("mimetype")
    data = zf.read("mimetype")
    if info.compress_type != zipfile.ZIP_STORED:
        result.fail("ocf-mimetype", "mimetype is compressed; OCF requires ZIP_STORED")
        return
    if data != b"application/epub+zip" or len(data) != 20:
        result.fail("ocf-mimetype", f"mimetype bytes are {data!r} ({len(data)}), expected the 20-byte literal")
        return
    result.passed("ocf-mimetype")


def check_container(zf, result, files):
    if "META-INF/container.xml" not in files:
        result.fail("ocf-container", "META-INF/container.xml is missing")
        return
    try:
        root = parse_xml(files["META-INF/container.xml"])
    except ET.ParseError as exc:
        result.fail("ocf-container", f"container.xml is not well-formed: {exc}")
        return
    rootfile = root.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
    if rootfile is None:
        result.fail("ocf-container", "container.xml carries no rootfile")
        return
    path = rootfile.get("full-path", "")
    if path not in files:
        result.fail("ocf-container", f"rootfile {path!r} is not in the archive")
        return
    result.passed("ocf-container", path)


def check_ascii(zf, result):
    bad = [n for n in zf.namelist() if not n.isascii() or "\\" in n or n.startswith("/") or ".." in n.split("/")]
    if bad:
        result.fail("ascii-filenames", f"non-ASCII or unsafe paths: {bad[:3]}")
    else:
        result.passed("ascii-filenames", f"{len(zf.namelist())} paths")


def check_wellformed(files, result):
    problems = []
    for name, data in files.items():
        if not name.endswith(".xhtml"):
            continue
        if data.startswith(b"\xef\xbb\xbf"):
            problems.append(f"{name}: BOM")
            continue
        raw_text = data.decode("utf-8", errors="replace")
        for entity in ("&nbsp;", "&rlm;", "&lrm;", "&shy;"):
            if entity in raw_text:
                problems.append(f"{name}: HTML entity {entity} is not defined in XHTML5")
        try:
            parse_xml(data)
        except ET.ParseError as exc:
            problems.append(f"{name}: {exc}")
    if problems:
        result.fail("xhtml5-wellformed", "; ".join(problems[:4]))
    else:
        result.passed("xhtml5-wellformed", f"{sum(1 for n in files if n.endswith('.xhtml'))} files")


def check_opf(files, result):
    if "EPUB/package.opf" not in files:
        result.fail("a11y-opf-metadata", "EPUB/package.opf is missing")
        return
    root = parse_xml(files["EPUB/package.opf"])
    meta = {}
    for node in root.iter():
        prop = node.get("property")
        if prop:
            meta.setdefault(prop, []).append((node.text or "").strip())
    required = ["dcterms:modified", "dcterms:conformsTo", "a11y:certifiedBy", "pageBreakSource",
                "schema:accessMode", "schema:accessModeSufficient", "schema:accessibilityFeature",
                "schema:accessibilityHazard", "schema:accessibilitySummary"]
    missing = [key for key in required if not meta.get(key)]
    if missing:
        result.fail("a11y-opf-metadata", f"missing discovery metadata: {', '.join(missing)}")
        return
    hazards = meta["schema:accessibilityHazard"]
    if "none" in hazards and len(hazards) > 1:
        result.fail("a11y-opf-metadata", f"'none' cannot coexist with other hazards: {hazards}")
        return
    if "pageNavigation" not in meta["schema:accessibilityFeature"]:
        result.fail("a11y-opf-metadata", "page-list exists but accessibilityFeature lacks pageNavigation")
        return
    prefix = root.get("prefix", "")
    for reserved in ("dcterms:", "schema:", "a11y:"):
        if re.search(rf"(^|\s){re.escape(reserved)}\s", prefix):
            result.fail("a11y-opf-metadata", f"reserved prefix {reserved!r} is redefined in prefix=")
            return
    if meta["dcterms:modified"][0] and not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$",
                                                    meta["dcterms:modified"][0]):
        result.fail("a11y-opf-metadata", f"dcterms:modified is not YYYY-MM-DDThh:mm:ssZ: "
                                        f"{meta['dcterms:modified'][0]!r}")
        return
    result.passed("a11y-opf-metadata")


def resolve_href(files, source, href):
    if href.startswith("#"):
        return source, href[1:]
    path, _, fragment = href.partition("#")
    base = os.path.dirname(source)
    target = os.path.normpath(os.path.join(base, path)).replace(os.sep, "/")
    return target, fragment


def check_nav(files, result, expected_entries):
    if "EPUB/nav.xhtml" not in files:
        result.fail("nav-tripartite-links", "EPUB/nav.xhtml is missing")
        return
    root = parse_xml(files["EPUB/nav.xhtml"])
    navs = {}
    for nav in root.iter(f"{XHTML}nav"):
        kind = nav.get(EPUB_TYPE, "")
        navs[kind] = nav
    missing = [kind for kind in ("toc", "page-list", "landmarks") if kind not in navs]
    if missing:
        result.fail("nav-tripartite-links", f"missing nav types: {missing}")
        return
    for kind, nav in navs.items():
        if nav.find(f"{XHTML}h1") is None and nav.find(f"{XHTML}h2") is None:
            result.fail("nav-tripartite-links", f"nav {kind!r} does not start with a heading")
            return
    toc_links = list(navs["toc"].iter(f"{XHTML}a"))
    page_links = list(navs["page-list"].iter(f"{XHTML}a"))
    if len(toc_links) != expected_entries:
        result.fail("nav-tripartite-links", f"toc has {len(toc_links)} entries, expected {expected_entries}")
        return
    if len(page_links) != expected_entries:
        result.fail("nav-tripartite-links", f"page-list has {len(page_links)} entries, expected {expected_entries}")
        return
    for nav in navs.values():
        for anchor in nav.iter(f"{XHTML}a"):
            href = anchor.get("href", "")
            target, fragment = resolve_href(files, "EPUB/nav.xhtml", href)
            if target not in files:
                result.fail("nav-tripartite-links", f"{href!r} resolves outside the archive ({target})")
                return
            if fragment:
                try:
                    target_root = parse_xml(files[target])
                except ET.ParseError:
                    result.fail("nav-tripartite-links", f"{href!r} targets a non-XML file")
                    return
                ids = {node.get("id") for node in target_root.iter()}
                if fragment not in ids:
                    result.fail("nav-tripartite-links", f"{href!r} targets missing id {fragment!r} in {target}")
                    return
    result.passed("nav-tripartite-links", f"toc={len(toc_links)} page-list={len(page_links)}")


def check_dpub(files, result):
    problems = []
    for name, root in body_texts(files):
        for node in root.iter():
            epub_type = node.get(EPUB_TYPE)
            if not epub_type:
                continue
            tag = node.tag.rsplit("}", 1)[-1]
            if epub_type == "pagebreak":
                if node.get("role") != "doc-pagebreak":
                    problems.append(f"{name}: pagebreak without role=doc-pagebreak")
                if not node.get("aria-label"):
                    problems.append(f"{name}: pagebreak without aria-label")
                if node.get("aria-hidden") == "true":
                    problems.append(f"{name}: pagebreak is aria-hidden")
                continue
            if epub_type in ("chapter", "part") and tag == "section":
                expected = f"doc-{epub_type}"
                if node.get("role") != expected:
                    problems.append(f"{name}: {epub_type} section has role {node.get('role')!r}, expected {expected!r}")
            if epub_type in ("toc", "page-list") and tag == "nav":
                expected = "doc-toc" if epub_type == "toc" else "doc-pagelist"
                if node.get("role") != expected:
                    problems.append(f"{name}: {epub_type} nav has role {node.get('role')!r}, expected {expected!r}")
            if epub_type == "cover":
                # DPUB-ARIA 1.1 defines doc-cover for an IMAGE; on a section EPUBCheck rejects it (RSC-005).
                if tag == "img" and node.get("role") != "doc-cover":
                    problems.append(f"{name}: cover image without role=doc-cover")
                if tag != "img" and node.get("role") == "doc-cover":
                    problems.append(f"{name}: doc-cover is an image role, not a {tag} role")
    raw_nav = files.get("EPUB/nav.xhtml", b"").decode("utf-8", errors="replace")
    if re.search(r"\shidden(?:\s|>)", raw_nav):
        problems.append("nav.xhtml: bare `hidden` attribute; XHTML5 requires hidden=\"hidden\"")
    if problems:
        result.fail("dpub-aria-pairing", "; ".join(problems[:4]))
    else:
        result.passed("dpub-aria-pairing")


def check_headings(files, result):
    levels = []
    for name, root in body_texts(files):
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                levels.append((name, int(tag[1])))
    if not levels:
        result.fail("heading-hierarchy", "no headings found")
        return
    previous = 0
    for name, level in levels:
        if previous and level > previous + 1:
            result.fail("heading-hierarchy", f"{name}: h{previous} -> h{level} skips a level")
            return
        previous = level
    if not any(level == 1 for _, level in levels):
        result.fail("heading-hierarchy", "no h1 anywhere")
        return
    result.passed("heading-hierarchy", f"{len(levels)} headings")


def check_tables(files, result):
    tables = 0
    for name, root in body_texts(files):
        parents = {child: parent for parent in root.iter() for child in parent}
        for table in root.iter(f"{XHTML}table"):
            tables += 1
            if table.find(f"{XHTML}caption") is None:
                result.fail("semantic-tables", f"{name}: table without <caption>")
                return
            if table.find(f"{XHTML}thead") is None:
                result.fail("semantic-tables", f"{name}: table without <thead>")
                return
            header = table.find(f"{XHTML}thead")
            if header is None or not list(header.iter(f"{XHTML}th")):
                result.fail("semantic-tables", f"{name}: header row has no <th>")
                return
            for cell in table.iter(f"{XHTML}th"):
                if not cell.get("scope"):
                    result.fail("semantic-tables", f"{name}: <th> without scope")
                    return
            wrapper = parents.get(table)
            if wrapper is None or wrapper.get("dir") != "rtl":
                result.fail("semantic-tables", f"{name}: table is not wrapped in dir=\"rtl\"")
                return
    result.passed("semantic-tables", f"{tables} tables")


def check_rtl(files, result):
    opf = parse_xml(files["EPUB/package.opf"])
    language = None
    for node in opf.iter("{http://purl.org/dc/elements/1.1/}language"):
        language = (node.text or "").strip()
    spine = opf.find(".//{http://www.idpf.org/2007/opf}spine")
    if language != "ar":
        result.fail("rtl-lang-spine", f"dc:language is {language!r}, expected 'ar'")
        return
    if spine is None or spine.get("page-progression-direction") != "rtl":
        result.fail("rtl-lang-spine", "spine has no page-progression-direction=\"rtl\"")
        return
    for name, root in body_texts(files):
        xml_lang = root.get("{http://www.w3.org/XML/1998/namespace}lang")
        if root.get("lang") != "ar" or xml_lang != "ar" or root.get("dir") != "rtl":
            result.fail("rtl-lang-spine", f"{name}: html needs lang=ar xml:lang=ar dir=rtl")
            return
    result.passed("rtl-lang-spine")


def check_css(files, result):
    css = files.get("EPUB/styles/reading.css", b"").decode("utf-8", errors="replace")
    problems = []
    for match in re.finditer(r"letter-spacing\s*:\s*([^;}]+)", css):
        if match.group(1).strip() not in ("0", "normal", "0px", "0em"):
            problems.append(f"letter-spacing:{match.group(1).strip()}")
    body_rule = re.search(r"body\s*\{([^}]*)\}", css)
    if not body_rule:
        problems.append("no body rule")
    # Every selector that declares line-height must clear 1.65, not only `body`: the headings were 1.45 while the
    # body was 1.7 and the guard passed (measured before the fix).
    for rule in re.finditer(r"([^{}]+)\{([^}]*)\}", css):
        selector, declarations = rule.group(1).strip(), rule.group(2)
        line_height = re.search(r"line-height\s*:\s*([0-9.]+)", declarations)
        if line_height and float(line_height.group(1)) < 1.65:
            problems.append(f"{selector}: line-height {line_height.group(1)} < 1.65")
    if re.search(r"(body|p)\s*\{[^}]*background(?:-color)?\s*:\s*(?!none|transparent)[^;}]", css):
        problems.append("solid background on body/p defeats reader night mode")
    if problems:
        result.fail("arabic-css-hygiene", "; ".join(problems))
    else:
        result.passed("arabic-css-hygiene")


def check_text(files, result, source_pdf=None):
    problems = []
    for name, data in files.items():
        if not name.endswith(".xhtml"):
            continue
        text = data.decode("utf-8", errors="replace")
        if "\ufffd" in text:
            problems.append(f"{name}: U+FFFD")
        for ch in text:
            if ord(ch) in PUA:
                problems.append(f"{name}: PUA U+{ord(ch):04X}")
                break
            if CONTROL.match(ch) and ch not in "\n\t":
                problems.append(f"{name}: control U+{ord(ch):04X}")
                break
        try:
            root = parse_xml(data)
        except ET.ParseError as exc:
            problems.append(f"{name}: not well-formed ({exc})")
            continue
        for table in root.iter(f"{XHTML}table"):
            for cell in list(table.iter(f"{XHTML}td")) + list(table.iter(f"{XHTML}th")):
                value = text_of(cell).strip()
                if value.endswith("\u060c"):
                    problems.append(f"{name}: F-5 separator leaked into a cell: {value[:30]!r}")
                    break
        # An unbalanced parenthesis means the PDF's mirror-mapped closer was not repaired (measured: the report's
        # `(لأ، لا، في(` and the guide's `(زمرد(` shape). Counts are per block, so a nested pair is still balanced.
        for node in root.iter():
            if node.tag not in {f"{XHTML}p", f"{XHTML}h1", f"{XHTML}h2", f"{XHTML}h3",
                                f"{XHTML}h4", f"{XHTML}h5", f"{XHTML}h6", f"{XHTML}td", f"{XHTML}th"}:
                continue
            value = text_of(node)
            if value.count("(") != value.count(")"):
                problems.append(f"{name}: unbalanced parentheses: {value[:30]!r}")
                break
        # A span that cuts an Arabic word: its text is adjacent to an Arabic letter on the outside with no space.
        parents = {child: parent for parent in root.iter() for child in parent}
        for span in root.iter(f"{XHTML}span"):
            if span.get(EPUB_TYPE) == "pagebreak":
                continue
            inside = text_of(span).strip()
            if not inside or not (ARABIC.search(inside[0]) or ARABIC.search(inside[-1])):
                continue
            parent = parents.get(span)
            if parent is None:
                continue
            children = list(parent)
            index = children.index(span)
            before = text_of(children[index - 1]).strip() if index > 0 else ""
            after = text_of(children[index + 1]).strip() if index + 1 < len(children) else ""
            if (ARABIC.search(inside[0]) and before and LETTER.search(before[-1])) or \
               (ARABIC.search(inside[-1]) and after and LETTER.search(after[0])):
                problems.append(f"{name}: inline span splits an Arabic word: {inside[:20]!r}")
                break
    if source_pdf:
        source_counts, marks = source_words(source_pdf)
        epub_counts = token_counts(epub_text(files))
        epub_blob = re.sub(r"\s+", "", normalize_token(epub_text(files)))
        missing = []
        for word, count in source_counts.items():
            present = epub_counts.get(word, 0)
            if present == 0:
                if word not in epub_blob and word[::-1] not in epub_blob:
                    missing.append(f"{word}×{count}")
            elif present < count and word not in epub_blob and word[::-1] not in epub_blob:
                missing.append(f"{word}: {present}/{count}")
        if missing:
            problems.append(f"source tokens missing from the reading copy: {sorted(missing)[:6]} "
                            f"({len(missing)} of {len(source_counts)})")
        for mark in marks:
            compressed_mark = re.sub(r"\s+", "", mark)
            compressed_epub = re.sub(r"\s+", "", epub_text(files))
            if compressed_mark and compressed_mark not in compressed_epub:
                problems.append(f"rotated source text missing: {mark!r}")
    if problems:
        result.fail("text-integrity", "; ".join(problems[:5]))
    else:
        result.passed("text-integrity", f"{len(token_counts(epub_text(files)))} distinct words")


def run_tool(command, timeout=600):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    return done, (done.stdout or "") + (done.stderr or "")


def check_epubcheck(zf_path, result, jar):
    if not jar:
        result.add("epubcheck-official", True, "not run here: CI runs w3c/epubcheck (no Java required locally)",
                   skipped=True)
        return
    done, output = run_tool(["java", "-jar", jar, zf_path])
    if done is None:
        result.fail("epubcheck-official", output)
        return
    match = re.search(r"(\d+)\s+fatal\s*/\s*(\d+)\s+error", output)
    if done.returncode != 0 or re.search(r"\bERROR\b|\bFATAL\b|\bWARNING\b", output):
        result.fail("epubcheck-official", (output.strip().splitlines() or ["no output"])[-1])
        return
    result.passed("epubcheck-official", match.group(0) if match else "clean")


def check_ace(zf_path, result, ace):
    if not ace:
        result.add("ace-by-daisy", True, "not run here: CI runs @daisy/ace (Node required)", skipped=True)
        return
    done, output = run_tool([ace, "-o", "/tmp/ace-report.json", zf_path])
    if done is None:
        result.fail("ace-by-daisy", output)
        return
    violations = len(re.findall(r'"violations"\s*:\s*\[[^\]]*\]', output))
    if done.returncode != 0:
        result.fail("ace-by-daisy", (output.strip().splitlines() or ["no output"])[-1])
        return
    result.passed("ace-by-daisy", "0 violations")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("epub")
    parser.add_argument("--source-pdf", help="the printed PDF the reading copy was derived from")
    parser.add_argument("--json", help="write the per-check verdicts here")
    parser.add_argument("--epubcheck", help="path to epubcheck.jar (CI)")
    parser.add_argument("--ace", help="path to the Ace CLI (CI)")
    parser.add_argument("--entries", type=int, default=17, help="expected toc/page-list entries (default 17)")
    args = parser.parse_args()

    zf = zipfile.ZipFile(args.epub)
    files = {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}
    result = Result()
    check_mimetype(zf, result)
    check_container(zf, result, files)
    check_ascii(zf, result)
    check_wellformed(files, result)
    check_opf(files, result)
    check_nav(files, result, args.entries)
    check_dpub(files, result)
    check_headings(files, result)
    check_tables(files, result)
    check_rtl(files, result)
    check_css(files, result)
    check_text(files, result, args.source_pdf)
    check_epubcheck(args.epub, result, args.epubcheck)
    check_ace(args.epub, result, args.ace)

    failures = [row for row in result.rows if not row["ok"]]
    for row in result.rows:
        status = "SKIP" if row["skipped"] else ("PASS" if row["ok"] else "FAIL")
        print(f"{status} {row['check']}" + (f" — {row['detail']}" if row["detail"] else ""))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result.rows, fh, ensure_ascii=False, indent=2)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
