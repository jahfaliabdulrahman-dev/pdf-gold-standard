#!/usr/bin/env python3
"""Independent gate for a reading copy: read the finished EPUB, never import the generator.

WHY IT IS SEPARATE
`reading_copy.py` is the producer. A checker that imports it can only confirm the producer agrees with itself.
This file re-reads the ZIP, the XML and the CSS from bytes, compares the EPUB page text against the rendered
source pages on its own, and uses the PDF only for its page count and binding, so "the title is still there" is
measured against the document that was printed, not against a string the generator wrote back to itself.

THE 16 EPUB GUARDS (names are the contract; `--json` prints them verbatim)
  ocf-mimetype · ocf-container · ascii-filenames · xhtml5-wellformed · epubcheck-official ·
  a11y-opf-metadata · nav-tripartite-links · dpub-aria-pairing · heading-hierarchy · semantic-tables ·
  ace-by-daisy · rtl-lang-spine · arabic-css-hygiene · embedded-fonts · text-integrity · source-text-exact
An opt-in inline-images guard runs only when the spec declares EPUB_INLINE_IMAGES or the archive carries images.

`epubcheck-official` and `ace-by-daisy` need Java/Node and are SKIPPED locally when no executable is supplied;
CI runs both tools explicitly and fails on their output (`--epubcheck <jar>` and `--ace <bin>` wire them here).
With `EPUB_EMBED_FONTS`, EPUBCheck emits CSS-028 usage notices for @font-face descriptors (w3c/epubcheck#1741);
the guard accepts CSS-028-only usage and fails every other usage ID or any count mismatch.

USAGE
    python3 scripts/check_reading_copy.py guide.epub --source-pdf guide-v3-ar.pdf
    python3 scripts/check_reading_copy.py guide.epub --source-pdf guide.pdf --json report.json
"""
import argparse
import difflib
import importlib
import json
import os
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from collections import Counter
from html.parser import HTMLParser
import hashlib
import io
import xml.etree.ElementTree as ET

import pikepdf
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from uuid import NAMESPACE_URL, uuid5

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import render_markup  # noqa: E402
from conformance.checks.metrics import N  # noqa: E402
from reading_structure_guards import link_relation_problems, structure_problems, visual_problems  # noqa: E402

XHTML = "{http://www.w3.org/1999/xhtml}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
PUA = range(0xE000, 0xF900)
CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]")
# Latin letters (incl. accented) and Western digits: a <bdi dir="ltr"> carrying these must declare lang=en.
WESTERN = re.compile(r"[A-Za-z0-9\u00C0-\u024F\u1E00-\u1EFF]")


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


def normalize_token(token):
    token = unicodedata.normalize("NFC", token)
    token = "".join(ch for ch in token if unicodedata.category(ch) != "Mn")
    token = token.replace("\u0640", "")
    token = token.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    token = token.replace("ى", "ي").replace("ة", "ه")
    return token.lower()


def load_spec(name):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(name)


class PageTextParser(HTMLParser):
    """Source-page text: block tags and field spans are word boundaries; decoration classes are skipped whole."""

    VOID = {"br", "img", "meta", "link", "hr", "input", "source", "area", "base", "col", "embed",
            "param", "track", "wbr"}
    BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "figcaption", "pre",
             "tr", "table", "section", "main", "body", "ul", "ol", "figure", "blockquote", "br"}
    SKIP_CLASSES = {
        "nav", "nav-lbls", "running-cat", "foot", "corner", "light-rule", "artbg", "cover-veil",
        "div-veil", "orn", "orn-svg", "cover-orn", "div-orn", "tail", "toc-dot", "qr", "go",
        "presentation",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_stack = []
        self.space_stack = []
        self.last = ""

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        hidden = values.get("aria-hidden") == "true"
        if self.skip_stack or tag in ("svg", "script", "style", "noscript") or classes & self.SKIP_CLASSES or hidden:
            if tag not in self.VOID:
                self.skip_stack.append(tag)
            return
        spaced = tag in self.BLOCK or tag == "span"
        if spaced and not (tag == "span" and self._last().isalnum()):
            self.parts.append(" ")
        if tag not in self.VOID:
            self.space_stack.append(spaced)

    def handle_startendtag(self, tag, attrs):
        values = dict(attrs)
        classes = set((values.get("class") or "").split())
        if self.skip_stack or tag in ("svg", "script", "style", "noscript") or classes & self.SKIP_CLASSES:
            return
        if tag in self.BLOCK or tag == "br":
            self.parts.append(" ")

    def _last(self):
        for part in reversed(self.parts):
            if part:
                return part[-1]
        return ""

    def handle_endtag(self, tag):
        if self.skip_stack:
            self.skip_stack.pop()
            return
        if self.space_stack:
            if self.space_stack.pop():
                self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip_stack:
            self.parts.append(data)

    def text(self):
        text = " ".join("".join(self.parts).split())
        return re.sub(r"\s+([.,،;:!?])", r"\1", text)


def source_pages(spec):
    """The rendered source split into page fragments, each with its reading text."""
    source_path = os.path.join(ROOT, getattr(spec, "SOURCE_HTML", ""))
    if not os.path.isfile(source_path):
        raise FileNotFoundError(f"{spec.__name__}.SOURCE_HTML not found: {source_path}")
    raw_html = open(source_path, encoding="utf-8").read()
    rendered = render_markup.rendered_markup(spec, raw_html)
    chunks = re.split(r'(?=<div[^>]+class="[^"]*\bpage\b[^"]*")', rendered)
    pages = []
    for chunk in chunks:
        if not re.search(r'<div[^>]+class="[^"]*\bpage\b', chunk):
            continue
        parser = PageTextParser()
        parser.feed(chunk)
        parser.close()
        pages.append(parser.text())
    return pages


def page_files(files):
    return sorted(name for name in files
                  if name.startswith("EPUB/text/page-") and name.endswith(".xhtml"))


def page_text(root, skip_generated=False):
    """Body text only; every text node and tail, spaces only at block boundaries, so inline bdi cannot split a token.

    `skip_generated` drops the `<h1 class="page-title|page-t">` the generator adds when a source page has no
    heading. That heading is required (every page starts at h1) and its words come from spec.TOC, so it is not a
    source word; the heading guard proves it exists, while this parity proves the source body was not changed.
    """
    block = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "figcaption", "pre",
             "tr", "table", "section", "main", "body", "ul", "ol", "figure", "blockquote", "br",
             "dl", "dt", "dd"}
    generated = {"page-title"}
    body = next((node for node in root.iter()
                 if isinstance(node.tag, str) and node.tag.rsplit("}", 1)[-1] == "body"), root)
    parts = []

    def walk(node):
        tag = node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""
        classes = set((node.get("class") or "").split()) if isinstance(node.tag, str) else set()
        if skip_generated and ((tag == "h1" and classes & generated) or
                               (tag == "caption" and node.get("data-generated") == "true")):
            return
        is_block = tag in block
        if is_block:
            parts.append(" ")
        if node.text:
            parts.append(node.text)
        for child in node:
            if isinstance(child.tag, str):
                walk(child)
            if child.tail:
                parts.append(child.tail)
        if is_block:
            parts.append(" ")

    walk(body)
    return " ".join("".join(parts).split())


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


def _pdf_modified(pdf):
    raw = str(pdf.docinfo.get("/ModDate", "") or "")
    if not raw and "/Metadata" in pdf.Root:
        xmp = pdf.Root.Metadata.read_bytes().decode("utf-8", "replace")
        found = re.search(r"<xmp:MetadataDate[^>]*>([^<]+)</xmp:MetadataDate>", xmp)
        if found:
            value = found.group(1).strip().replace("Z", "+00:00")
            try:
                from datetime import datetime, timezone
                parsed = datetime.fromisoformat(value)
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                raw = ""
    match = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?", raw)
    if not match:
        raise ValueError("no usable /ModDate or xmp:MetadataDate")
    year, month, day, hour, minute, second = match.groups()
    return f"{year}-{month}-{day}T{hour or '00'}:{minute or '00'}:{second or '00'}Z"


def pdf_binding(pdf_path, spec):
    """Read the PDF's own attachment and compute the identifier the producer must have written."""
    with pikepdf.open(pdf_path) as pdf:
        if "manifest.json" not in pdf.attachments:
            raise ValueError("no manifest.json attachment")
        manifest = json.loads(pdf.attachments["manifest.json"].get_file().read_bytes())
        page_count = len(pdf.pages)
        modified = _pdf_modified(pdf)
    rendered = str(manifest.get("rendered_sha256") or "")
    if not rendered:
        raise ValueError("manifest rendered_sha256 is empty")
    source_path = getattr(spec, "SOURCE_HTML", "")
    if source_path:
        if not os.path.isabs(source_path):
            source_path = os.path.join(ROOT, source_path)
        raw = open(source_path, encoding="utf-8").read()
        source_sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if manifest.get("source_sha256") != source_sha:
            raise ValueError("manifest source_sha256 does not match spec.SOURCE_HTML")
        markup = render_markup.rendered_markup(spec, raw)
        if manifest.get("rendered_sha256") != render_markup.markup_sha256(markup):
            raise ValueError("manifest rendered_sha256 does not match the rendered source")
    if manifest.get("pages") not in (None, page_count):
        raise ValueError(f"manifest pages {manifest.get('pages')} != PDF pages {page_count}")
    digest = hashlib.sha256(open(pdf_path, "rb").read()).hexdigest()
    if getattr(spec, "EPUB_MODIFIED", None):
        # Pre-PDF reading copy: identity comes from the rendered markup (validated above against
        # spec.SOURCE_HTML), and the date from the spec — no PDF digest in the EPUB bytes.
        expected = render_markup.reading_copy_identifier_from_sha(spec, rendered)
        modified = render_markup.reading_copy_modified(spec)
    else:
        expected = f"urn:uuid:{uuid5(NAMESPACE_URL, f'pdf-gold-standard:{spec.DOC_TITLE}:{digest}')}"
    return expected, page_count, modified


def check_opf(files, result, spec=None, source_pdf=None):
    if "EPUB/package.opf" not in files:
        result.fail("a11y-opf-metadata", "EPUB/package.opf is missing")
        return
    try:
        root = parse_xml(files["EPUB/package.opf"])
    except ET.ParseError as exc:
        result.fail("a11y-opf-metadata", f"package.opf is not well-formed: {exc}")
        return
    creator = next((text_of(node).strip() for node in root.iter()
                    if isinstance(node.tag, str) and node.tag.rsplit("}", 1)[-1] == "creator"), "")
    identifier = next((text_of(node).strip() for node in root.iter()
                       if isinstance(node.tag, str) and node.tag.rsplit("}", 1)[-1] == "identifier"), "")
    if spec is not None and getattr(spec, "DOC_AUTHOR", None) and creator != spec.DOC_AUTHOR:
        result.fail("a11y-opf-metadata", f"dc:creator is {creator!r}, expected {spec.DOC_AUTHOR!r}")
        return
    if not identifier.startswith("urn:uuid:"):
        result.fail("a11y-opf-metadata", f"dc:identifier is not a urn:uuid: {identifier!r}")
        return
    if source_pdf:
        try:
            expected, page_count, pdf_modified = pdf_binding(source_pdf, spec)
        except Exception as exc:
            result.fail("a11y-opf-metadata", f"PDF binding could not be read: {exc}")
            return
        if identifier != expected:
            result.fail("a11y-opf-metadata", f"dc:identifier {identifier!r} != expected {expected!r}")
            return
        if int(getattr(spec, "PAGES", 0)) != page_count:
            result.fail("a11y-opf-metadata", f"spec.PAGES {getattr(spec, 'PAGES', '?')} != PDF pages {page_count}")
            return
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
    source = (meta.get("pageBreakSource") or [""])[0]
    if source_pdf and source != os.path.basename(source_pdf):
        result.fail("a11y-opf-metadata", f"pageBreakSource is {source!r}, expected {os.path.basename(source_pdf)!r}")
        return
    hazards = meta["schema:accessibilityHazard"]
    if "none" in hazards and len(hazards) > 1:
        result.fail("a11y-opf-metadata", f"'none' cannot coexist with other hazards: {hazards}")
        return
    if "pageNavigation" not in meta["schema:accessibilityFeature"]:
        result.fail("a11y-opf-metadata", "page-list exists but accessibilityFeature lacks pageNavigation")
        return
    if "readingOrder" not in meta["schema:accessibilityFeature"]:
        result.fail("a11y-opf-metadata", "accessibilityFeature lacks readingOrder")
        return
    features = meta["schema:accessibilityFeature"]
    if "printPageNumbers" in features:
        result.fail("a11y-opf-metadata", "accessibilityFeature declares deprecated printPageNumbers")
        return
    if "pageBreakMarkers" not in features:
        result.fail("a11y-opf-metadata", "accessibilityFeature lacks pageBreakMarkers")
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
    if source_pdf and meta["dcterms:modified"][0] != pdf_modified:
        result.fail("a11y-opf-metadata", f"dcterms:modified {meta['dcterms:modified'][0]!r} != PDF {pdf_modified!r}")
        return
    result.passed("a11y-opf-metadata")


def resolve_href(files, source, href):
    if href.startswith("#"):
        return source, href[1:]
    path, _, fragment = href.partition("#")
    base = os.path.dirname(source)
    target = os.path.normpath(os.path.join(base, path)).replace(os.sep, "/")
    return target, fragment


def check_nav(files, result, expected_entries, spec=None):
    if "EPUB/nav.xhtml" not in files:
        result.fail("nav-tripartite-links", "EPUB/nav.xhtml is missing")
        return
    try:
        root = parse_xml(files["EPUB/nav.xhtml"])
    except ET.ParseError as exc:
        result.fail("nav-tripartite-links", f"nav.xhtml is not well-formed: {exc}")
        return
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
    if spec is not None:
        entries = sorted((item[2], (item[0], item[1])) for item in getattr(spec, "TOC", []))
        contents = next((page for page, (_, title) in entries
                         if "المحتويات" in title or "الفهرس" in title), None)
        expected = {"cover": entries[0][0] if entries else 1}
        if contents is not None:
            expected["toc"] = contents
            expected["bodymatter"] = next((page for page in sorted(dict(entries)) if page > contents), contents)
        for anchor in navs["landmarks"].iter(f"{XHTML}a"):
            kind = anchor.get(EPUB_TYPE, "")
            match = re.search(r"page-(\d+)\.xhtml", anchor.get("href", ""))
            if kind in expected and match and int(match.group(1)) != expected[kind]:
                result.fail("nav-tripartite-links",
                            f"landmark {kind!r} targets page {match.group(1)}, expected {expected[kind]}")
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
            if epub_type == "backmatter":
                # W3C EPUB SSV 1.1: the last page is `backmatter` (no doc-* role); `backcover` is not an SSV 1.1
                # term and raises EPUBCheck USAGE OPF-088.
                if tag != "section":
                    problems.append(f"{name}: backmatter on <{tag}>, expected section")
                if node.get("role", "").startswith("doc-"):
                    problems.append(f"{name}: backmatter section carries role {node.get('role')!r}")
            if epub_type == "backcover":
                problems.append(f"{name}: backcover is not an SSV 1.1 term; use backmatter")
    # The first and last pages are structurally distinct: page 1 is the cover, the last page the back matter.
    page_names = page_files(files)
    if page_names:
        try:
            first_root = parse_xml(files[page_names[0]])
            last_root = parse_xml(files[page_names[-1]])
        except ET.ParseError as exc:
            problems.append(f"cover/back-matter pages could not be parsed: {exc}")
        else:
            first_types = {node.get(EPUB_TYPE) for node in first_root.iter() if node.get(EPUB_TYPE)}
            last_types = {node.get(EPUB_TYPE) for node in last_root.iter() if node.get(EPUB_TYPE)}
            if "cover" not in first_types:
                problems.append(f"{page_names[0]}: no epub:type=\"cover\" section on the first page")
            if "backmatter" not in last_types:
                problems.append(f"{page_names[-1]}: no epub:type=\"backmatter\" section on the last page")
            if "cover" in last_types or "backcover" in last_types:
                problems.append(f"{page_names[-1]}: last page carries a cover/backcover type instead of backmatter")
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
        if not name.startswith("EPUB/text/page-"):
            continue
        page_levels = []
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                page_levels.append(int(tag[1]))
        if not page_levels:
            labelled = [n.get("aria-label", "").strip() for n in root.iter()
                        if (n.tag.rsplit("}", 1)[-1] if isinstance(n.tag, str) else "") in ("section", "main")]
            if not any(labelled):
                result.fail("heading-hierarchy", f"{name}: no heading; a content page must start with h1")
                return
            continue
        if page_levels[0] != 1:
            result.fail("heading-hierarchy", f"{name}: starts with h{page_levels[0]}, expected h1")
            return
        previous = 0
        for level in page_levels:
            if previous and level > previous + 1:
                result.fail("heading-hierarchy", f"{name}: h{previous} -> h{level} skips a level")
                return
            previous = level
        levels.extend((name, level) for level in page_levels)
    if not levels:
        result.fail("heading-hierarchy", "no headings found")
        return
    result.passed("heading-hierarchy", f"{len(levels)} headings")


def check_tables(files, result):
    tables = 0
    for name, root in body_texts(files):
        parents = {child: parent for parent in root.iter() for child in parent}
        for table in root.iter(f"{XHTML}table"):
            tables += 1
            caption = table.find(f"{XHTML}caption")
            if caption is None:
                result.fail("semantic-tables", f"{name}: table without <caption>")
                return
            table_label = (table.get("aria-label") or "").strip()
            if caption.get("data-source") and table_label != caption.get("data-source").strip():
                result.fail("semantic-tables", f"{name}: caption differs from its aria-label source")
                return
            if caption.get("data-generated") == "true" and not table_label:
                result.fail("semantic-tables", f"{name}: generated caption is empty")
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
    try:
        opf = parse_xml(files["EPUB/package.opf"])
    except ET.ParseError as exc:
        result.fail("rtl-lang-spine", f"package.opf is not well-formed: {exc}")
        return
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
        for bdi in root.iter(f"{XHTML}bdi"):
            if bdi.get("dir") != "ltr":
                continue
            text = "".join(bdi.itertext()).strip()
            if not WESTERN.search(text):
                continue
            bl = bdi.get("lang")
            bxl = bdi.get("{http://www.w3.org/XML/1998/namespace}lang")
            if bl != "en" or bxl != "en":
                result.fail("rtl-lang-spine",
                            f"{name}: <bdi dir=\"ltr\"> {text[:24]!r} has Latin/digits without lang=en xml:lang=en")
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
    if not re.search(r"body\s*\{[^}]*hyphens\s*:\s*none", css):
        problems.append("body does not declare hyphens: none")
    if not re.search(r"\.table-wrap\s*\{[^}]*overflow-x\s*:\s*auto", css):
        problems.append(".table-wrap does not declare overflow-x: auto")
    if re.search(r"direction\s*:", css):
        problems.append("CSS declares direction; EPUBCheck CSS-001 forbids it (use the dir attribute)")
    if problems:
        result.fail("arabic-css-hygiene", "; ".join(problems))
    else:
        result.passed("arabic-css-hygiene")


def pdf_body_coverage(pdf_path, spec):
    """Use the specification's furniture bands on the PDF: every body page must still carry text."""
    bands = tuple(getattr(spec, "FURNITURE_BANDS", ()) or ())
    if not bands:
        return []
    doc = pdfium.PdfDocument(pdf_path)
    problems = []
    for pno in range(len(doc)):
        if pno in (0, len(doc) - 1):
            continue
        page = doc[pno]
        tp = page.get_textpage()
        body = 0
        for i in range(tp.count_chars()):
            ch = tp.get_text_range(i, 1)
            if ch in ("\r", "\n"):
                continue
            import ctypes
            ox, oy = ctypes.c_double(), ctypes.c_double()
            raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(ox), ctypes.byref(oy))
            if not any(low <= oy.value <= high for low, high in bands):
                body += 1
        if body < 20:
            problems.append(f"PDF page {pno + 1} has {body} body chars outside the furniture bands")
    return problems


TOKEN = re.compile(r"[\w\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+")
WORD_EDGE = "\u060c\u061b\u061f.,:!?%\u066a()[]{}"


def _tokens_for_compare_list(text):
    """Ordered token list; 2+ character words AND single digits (a dropped ٠/٣ must fail)."""
    text = re.sub(r"(?<![\u0600-\u06FF])و(?=[A-Za-z])", "و ", text)
    out = []
    for word in TOKEN.findall(text):
        word = word.strip(WORD_EDGE)
        if len(word) >= 2 or word.isdigit():
            out.append(normalize_token(word))
    return out


def compare_page(source, epub):
    """One parity rule for the checker and the purity command: missing, extra AND out-of-order tokens.

    A multiset comparison cannot see a paragraph promoted above its predecessor (the h1-before-eyebrow
    defect kept every word); when the multisets agree, the token sequences must agree too.
    """
    source_list = _tokens_for_compare_list(source)
    epub_list = _tokens_for_compare_list(epub)
    source_counts = Counter(source_list)
    epub_counts = Counter(epub_list)
    order = None
    if source_counts == epub_counts and source_list != epub_list:
        index = next(i for i, (a, b) in enumerate(zip(source_list, epub_list)) if a != b)
        order = (f"reading order differs at token {index + 1}: source {source_list[index:index + 3]} "
                 f"vs EPUB {epub_list[index:index + 3]}")
    return source_counts - epub_counts, epub_counts - source_counts, order


def _latin_terms(text):
    return Counter(re.findall(r"#?[A-Za-z][A-Za-z0-9]*(?:[./+#_-][A-Za-z0-9]+)*", text))


FONT_SUFFIXES = {".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2"}


def font_problems(files, spec):
    """Embedded fonts: declared only, present in the archive AND manifest, parseable, and covering all text.

    An unsupported/undeclared font is refused by name. A spec with no `EPUB_EMBED_FONTS` must carry no font
    file and no `@font-face`; a spec that declares fonts must carry exactly those files (no extras), with a
    matching manifest media-type, a readable sfnt/woff face, a `@font-face` rule per declared face, and a
    glyph for every non-whitespace character of the EPUB's XHTML text. The checker reads the finished bytes;
    it never imports the generator.
    """
    problems = []
    declared = list(getattr(spec, "EPUB_EMBED_FONTS", None) or [])
    embedded = sorted(n for n in files
                      if n.startswith("EPUB/") and os.path.splitext(n)[1].lower() in FONT_SUFFIXES)
    css = files.get("EPUB/styles/reading.css", b"").decode("utf-8", errors="replace")
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", css)
    if not declared:
        if embedded:
            problems.append("embedded font files present but the spec declares no EPUB_EMBED_FONTS: "
                            + ", ".join(n[len("EPUB/"):] for n in embedded))
        if faces:
            problems.append("@font-face rule present but the spec declares no EPUB_EMBED_FONTS")
        return problems
    if "EPUB/package.opf" not in files:
        return ["EPUB/package.opf is missing; embedded fonts cannot be declared"]
    try:
        opf = parse_xml(files["EPUB/package.opf"])
    except ET.ParseError as exc:
        return [f"package.opf is not well-formed: {exc}"]
    manifest = {}
    for item in opf.iter("{http://www.idpf.org/2007/opf}item"):
        manifest[item.get("href", "")] = (item.get("id", ""), item.get("media-type", ""))
    expected = {font["href"]: font for font in declared}
    actual = {name[len("EPUB/"):] for name in embedded}
    missing = sorted(set(expected) - actual)
    extra = sorted(actual - set(expected))
    if missing:
        problems.append("declared font missing from archive: " + ", ".join(missing))
    if extra:
        problems.append("undeclared font file in archive: " + ", ".join(extra))
    manifest_fonts = {href for href, (_id, media) in manifest.items()
                      if media.startswith("font/") or os.path.splitext(href)[1].lower() in FONT_SUFFIXES}
    extra_manifest = sorted(manifest_fonts - set(expected))
    if extra_manifest:
        problems.append("undeclared font item in package.opf: " + ", ".join(extra_manifest))
    for href, font in expected.items():
        if href not in manifest:
            problems.append(f"font {href} is not listed in package.opf")
            continue
        _id, media = manifest[href]
        if media != font["media_type"]:
            problems.append(f"font {href} manifest media-type {media!r} != {font['media_type']!r}")
        if not _id:
            problems.append(f"font {href} manifest item has no id")
    # CSS @font-face rules must describe exactly the declared faces, and the body stack starts with that family.
    want_faces = {(f["family"], str(f["weight"]), f["style"], f["href"]) for f in declared}
    got_faces = set()
    for block in faces:
        fam = re.search(r'font-family\s*:\s*"([^"]+)"', block)
        src = re.search(r"url\(\s*[\"']?([^\"')]+)", block)
        weight = re.search(r"font-weight\s*:\s*(\d+)", block)
        style = re.search(r"font-style\s*:\s*([A-Za-z]+)", block)
        url = src.group(1) if src else ""
        href = url[3:] if url.startswith("../") else url
        if not fam:
            problems.append("@font-face has no quoted font-family")
            continue
        key = (fam.group(1), weight.group(1) if weight else "", style.group(1) if style else "", href)
        if key not in want_faces:
            problems.append(f"@font-face {key[0]!r} does not match a declared font (url {url!r})")
        got_faces.add(key)
    for family, weight, style, href in sorted(want_faces - got_faces):
        problems.append(f"missing @font-face for {family} {weight} ({href})")
    family_names = sorted({f["family"] for f in declared})
    body_rule = re.search(r"body\s*\{([^}]*)\}", css)
    body_font = re.search(r'font-family\s*:\s*([^;]+)', body_rule.group(1)) if body_rule else None
    if not body_font or not any(body_font.group(1).strip().startswith(f'"{name}"') for name in family_names):
        problems.append(f"body font-family does not start with the embedded family {family_names}")
    # Glyph coverage against the actual XHTML text (headings, paragraphs, nav, cover lines).
    chars = set()
    for _name, root in body_texts(files):
        chars.update(text_of(root))
    chars.update(text_of(parse_xml(files["EPUB/nav.xhtml"])) if "EPUB/nav.xhtml" in files else "")
    text_chars = sorted({c for c in chars if not c.isspace() and unicodedata.category(c)[0] != "C"})
    from fontTools.ttLib import TTFont
    for font in declared:
        name = "EPUB/" + font["href"]
        if name not in files:
            continue
        try:
            tt = TTFont(io.BytesIO(files[name]), lazy=False)
            cmap = tt.getBestCmap() or {}
        except Exception as exc:
            problems.append(f"font {font['href']} is not a readable sfnt/woff face: {type(exc).__name__}: {exc}")
            continue
        missing_chars = [c for c in text_chars if ord(c) not in cmap]
        if missing_chars:
            problems.append(f"font {font['href']} lacks {len(missing_chars)} EPUB char(s): "
                            + ", ".join(f"{c!r}(U+{ord(c):04X})" for c in missing_chars[:10]))
    return problems


def check_fonts(files, result, spec):
    problems = font_problems(files, spec)
    if problems:
        result.fail("embedded-fonts", "; ".join(problems[:4]))
    else:
        declared = list(getattr(spec, "EPUB_EMBED_FONTS", None) or [])
        result.passed("embedded-fonts",
                      f"{len(declared)} embedded font(s) cover the text" if declared else "no fonts declared")


IMAGE_SUFFIXES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def image_problems(files, spec):
    """Inline images: declared once in package.opf, present, alt non-empty, hrefs resolve, visual access mode."""
    problems = []
    opt_in = bool(getattr(spec, "EPUB_INLINE_IMAGES", False))
    archive = sorted(n for n in files if n.startswith("EPUB/")
                     and os.path.splitext(n)[1].lower() in IMAGE_SUFFIXES)
    if "EPUB/package.opf" not in files:
        return ["EPUB/package.opf is missing; inline images cannot be declared"]
    try:
        opf = parse_xml(files["EPUB/package.opf"])
    except ET.ParseError as exc:
        return [f"package.opf is not well-formed: {exc}"]
    manifest = {}
    for item in opf.iter("{http://www.idpf.org/2007/opf}item"):
        manifest[item.get("href", "")] = (item.get("id", ""), item.get("media-type", ""))
    manifest_images = {href for href, (_id, media) in manifest.items()
                       if media.startswith("image/") or os.path.splitext(href)[1].lower() in IMAGE_SUFFIXES}
    actual = {name[len("EPUB/"):] for name in archive}
    if not opt_in and (archive or manifest_images):
        problems.append("image files present but the spec declares no EPUB_INLINE_IMAGES")
    if opt_in and not archive:
        problems.append("EPUB_INLINE_IMAGES declared but the archive has no image asset")
    for href in sorted(manifest_images - actual):
        problems.append(f"image {href} is listed in package.opf but missing from archive")
    for href in sorted(actual - manifest_images):
        problems.append(f"undeclared image file in archive: {href}")
    for href in sorted(actual & manifest_images):
        _id, media = manifest[href]
        expected_media = IMAGE_SUFFIXES.get(os.path.splitext(href)[1].lower())
        if expected_media is None:
            problems.append(f"image {href} has an unsupported extension")
        elif media != expected_media:
            problems.append(f"image {href} manifest media-type {media!r} != {expected_media!r}")
        if not _id:
            problems.append(f"image {href} manifest item has no id")
    for name, data in files.items():
        if not name.endswith(".xhtml"):
            continue
        try:
            root = parse_xml(data)
        except ET.ParseError:
            continue
        for node in root.iter():
            if str(node.tag).split("}")[-1] != "img":
                continue
            src = (node.get("src") or "").strip()
            alt = (node.get("alt") or "").strip()
            if not alt:
                problems.append(f"{name}: <img> has empty alt")
            if not src:
                problems.append(f"{name}: <img> has no src")
                continue
            if src.startswith("data:"):
                problems.append(f"{name}: inline <img> still uses a data URI")
                continue
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), src))
            if resolved not in files:
                problems.append(f"{name}: image href {src!r} does not resolve to an archive file")
                continue
            if not resolved.startswith("EPUB/"):
                continue
            rel = resolved[len("EPUB/"):]
            if rel not in manifest_images:
                problems.append(f"{name}: image href {src!r} is not listed in package.opf")
    if archive:
        modes = {meta.text.strip() for meta in opf.iter("{http://www.idpf.org/2007/opf}meta")
                 if meta.get("property") == "schema:accessMode" and meta.text}
        if "visual" not in modes:
            problems.append("image assets present but schema:accessMode visual is missing")
    return problems


def check_images(files, result, spec):
    has_images = any(n.startswith("EPUB/") and os.path.splitext(n)[1].lower() in IMAGE_SUFFIXES for n in files)
    if not getattr(spec, "EPUB_INLINE_IMAGES", False) and not has_images:
        return
    problems = image_problems(files, spec)
    if problems:
        result.fail("inline-images", "; ".join(problems[:4]))
    else:
        count = len({n for n in files if n.startswith("EPUB/")
                     and os.path.splitext(n)[1].lower() in IMAGE_SUFFIXES})
        result.passed("inline-images", f"{count} image asset(s) declared and resolved")


def check_text(files, result, source_pdf=None, spec_name=None):
    problems = []
    parsed_pages = []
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
        parsed_pages.append((name, root))
        problems.extend(structure_problems(root, name))
    problems.extend(visual_problems(parsed_pages, files))

    if spec_name or source_pdf:
        spec = load_spec(spec_name or os.environ.get("PDF_SPEC", "nav_spec"))
        try:
            source_texts = source_pages(spec)
        except Exception as exc:
            problems.append(f"source pages could not be read: {exc}")
            source_texts = []
        epub_names = page_files(files)
        if source_texts and len(source_texts) != len(epub_names):
            problems.append(f"source has {len(source_texts)} pages, EPUB has {len(epub_names)}")
        for index, (source, name) in enumerate(zip(source_texts, epub_names), 1):
            try:
                root = parse_xml(files[name])
            except ET.ParseError as exc:
                problems.append(f"page {index}: invalid XML ({exc})")
                continue
            epub = page_text(root, skip_generated=True)
            missing, extra, order = compare_page(source, epub)
            if missing or extra:
                problems.append(f"page {index}: source words missing {sorted(missing.items())[:6]}; "
                                f"extra {sorted(extra.items())[:6]}")
            if order:
                problems.append(f"page {index}: {order}")
            source_quotes = "".join(ch for ch in source if ch in "«»")
            epub_quotes = "".join(ch for ch in epub if ch in "«»")
            if source_quotes != epub_quotes:
                problems.append(f"page {index}: guillemet order differs from the source")
            missing_terms = _latin_terms(source) - _latin_terms(epub)
            if missing_terms:
                problems.append(f"page {index}: Latin terms missing/reversed: {sorted(missing_terms.items())[:6]}")
        problems.extend(link_relation_problems(parsed_pages, spec))
        if source_pdf:
            try:
                if len(pdfium.PdfDocument(source_pdf)) != int(getattr(spec, "PAGES", 0)):
                    problems.append("source PDF page count differs from spec.PAGES")
            except Exception as exc:
                problems.append(f"source PDF could not be read: {exc}")
            problems.extend(pdf_body_coverage(source_pdf, spec))
    if problems:
        result.fail("text-integrity", "; ".join(problems[:5]))
    else:
        result.passed("text-integrity", f"{len(page_files(files))} pages match the source")


def check_source_text(files, result, spec_name):
    """Character-exact parity with the rendered source after N: zero missing, extra or wrong characters.

    Word-level text-integrity cannot see a stray space before punctuation or an extra letter inside a word
    that leaves the token multiset intact.  This guard compares every page's whole reading text with the
    rendered source page after the repository's one normalization N and reports character counts plus the
    difflib block count for both numbers.
    """
    try:
        spec = load_spec(spec_name or os.environ.get("PDF_SPEC", "nav_spec"))
        source_texts = source_pages(spec)
    except Exception as exc:
        result.fail("source-text-exact", f"source pages could not be read: {exc}")
        return
    epub_names = page_files(files)
    if len(source_texts) != len(epub_names):
        result.fail("source-text-exact", f"source has {len(source_texts)} pages, EPUB has {len(epub_names)}")
        return
    problems = []
    totals = {"missing": 0, "extra": 0, "wrong": 0, "blocks": 0}
    for index, (source, name) in enumerate(zip(source_texts, epub_names), 1):
        try:
            root = parse_xml(files[name])
        except ET.ParseError as exc:
            problems.append(f"page {index}: invalid XML ({exc})")
            continue
        expected = N(source)
        actual = N(page_text(root))
        if expected == actual:
            continue
        missing = extra = wrong = blocks = 0
        first = None
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, expected, actual, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            blocks += 1
            e, a = expected[i1:i2], actual[j1:j2]
            if first is None:
                first = (expected[max(0, i1 - 20):i2 + 20], actual[max(0, j1 - 20):j2 + 20])
            if tag == "delete":
                missing += len(e)
            elif tag == "insert":
                extra += len(a)
            else:
                wrong += min(len(e), len(a))
                missing += max(0, len(e) - len(a))
                extra += max(0, len(a) - len(e))
        for key, value in (("missing", missing), ("extra", extra), ("wrong", wrong), ("blocks", blocks)):
            totals[key] += value
        problems.append(f"page {index}: missing {missing} extra {extra} wrong {wrong} blocks {blocks} near {first!r}")
    if problems:
        result.fail("source-text-exact", "; ".join(problems[:4]) +
                    f" | totals missing {totals['missing']} extra {totals['extra']} wrong {totals['wrong']} blocks {totals['blocks']}")
    else:
        result.passed("source-text-exact",
                      f"{len(epub_names)} pages exact after N (0 missing, 0 extra, 0 wrong, 0 blocks)")


def run_tool(command, timeout=600):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    return done, (done.stdout or "") + (done.stderr or "")


def check_epubcheck(zf_path, result, jar, spec=None):
    if not jar:
        result.add("epubcheck-official", True, "not run here: CI runs w3c/epubcheck (no Java required locally)",
                   skipped=True)
        return
    done, output = run_tool(["java", "-jar", jar, "-u", zf_path])
    if done is None:
        result.fail("epubcheck-official", output)
        return
    match = re.search(r"Messages:\s*(\d+)\s+fatals?\s*/\s*(\d+)\s+errors?\s*/\s*(\d+)\s+warnings?"
                      r"(?:\s*/\s*(\d+)\s+infos?)?(?:\s*/\s*(\d+)\s+usage)?", output)
    if done.returncode != 0 or not match:
        result.fail("epubcheck-official", (output.strip().splitlines() or ["no output"])[-1])
        return
    fatals, errors, warnings, _infos, usage = (match.groups() + ("0", "0"))[:5]
    if any(int(value) for value in (fatals, errors, warnings)):
        result.fail("epubcheck-official",
                    f"{fatals} fatals / {errors} errors / {warnings} warnings / {usage} usage")
        return
    usage_ids = re.findall(r"^USAGE\(([A-Z0-9-]+)\)", output, re.M)
    declared_fonts = bool(getattr(spec, "EPUB_EMBED_FONTS", None))
    if int(usage):
        # EPUBCheck 5.4.0 reports ONE CSS-028 «Use of Font-face declaration» usage notice per descriptor inside
        # every @font-face rule (8 for two faces × four descriptors) — an unavoidable informational notice when
        # an EPUB embeds fonts, upstream w3c/epubcheck#1741. Any other usage is a failure; no silent skip.
        expected_css028 = 4 * len(getattr(spec, "EPUB_EMBED_FONTS", None) or [])
        css028_only = (declared_fonts and len(usage_ids) == int(usage) == expected_css028
                       and set(usage_ids) == {"CSS-028"})
        if not css028_only:
            result.fail("epubcheck-official",
                        f"{fatals} fatals / {errors} errors / {warnings} warnings / {usage} usage: "
                        f"{sorted(set(usage_ids))}")
            return
        result.passed("epubcheck-official",
                      f"{fatals} fatals / {errors} errors / {warnings} warnings / {usage} usage "
                      f"(CSS-028 @font-face notices only; w3c/epubcheck#1741)")
        return
    result.passed("epubcheck-official",
                  f"{fatals} fatals / {errors} errors / {warnings} warnings / {usage} usage")


def check_ace(zf_path, result, ace):
    if not ace:
        result.add("ace-by-daisy", True, "not run here: CI runs @daisy/ace (Node required)", skipped=True)
        return
    outdir = tempfile.mkdtemp(prefix="ace-reading-copy-")
    try:
        done, output = run_tool(shlex.split(ace) + ["-E", "-o", outdir, zf_path])
        report_path = os.path.join(outdir, "report.json")
        if done is None or not os.path.isfile(report_path):
            result.fail("ace-by-daisy", (output or "no report.json").strip().splitlines()[-1] if output else "no report.json")
            return
        with open(report_path, encoding="utf-8") as fh:
            report = json.load(fh)
        outcome = (report.get("earl:result") or {}).get("earl:outcome")
        assertions = report.get("assertions") or []
        failed = [row for row in assertions if (row.get("earl:result") or {}).get("earl:outcome") != "pass"]
        if done.returncode != 0 or outcome != "pass" or failed:
            result.fail("ace-by-daisy", f"outcome={outcome!r}, failed={len(failed)} of {len(assertions)}")
            return
        result.passed("ace-by-daisy", f"{len(assertions)}/{len(assertions)} assertions pass")
    finally:
        shutil.rmtree(outdir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("epub")
    parser.add_argument("--source-pdf", help="the printed PDF the reading copy was derived from")
    parser.add_argument("--json", help="write the per-check verdicts here")
    parser.add_argument("--epubcheck", help="path to epubcheck.jar (CI)")
    parser.add_argument("--ace", help="path to the Ace CLI (CI)")
    parser.add_argument("--spec", default=os.environ.get("PDF_SPEC", "nav_spec"),
                        help="document specification module (default: $PDF_SPEC or nav_spec)")
    parser.add_argument("--entries", type=int, default=None,
                        help="expected toc/page-list entries (default: len(spec.TOC))")
    parser.add_argument("--allow-skip", action="store_true",
                        help="allow a green exit when an external tool is not supplied; CI never uses this")
    args = parser.parse_args()

    spec = load_spec(args.spec)
    expected_entries = args.entries if args.entries is not None else len(getattr(spec, "TOC", {}))
    zf = zipfile.ZipFile(args.epub)
    files = {name: zf.read(name) for name in zf.namelist() if not name.endswith("/")}
    result = Result()
    check_mimetype(zf, result)
    check_container(zf, result, files)
    check_ascii(zf, result)
    check_wellformed(files, result)
    check_opf(files, result, spec, args.source_pdf)
    check_nav(files, result, expected_entries, spec)
    check_dpub(files, result)
    check_headings(files, result)
    check_tables(files, result)
    check_rtl(files, result)
    check_css(files, result)
    check_fonts(files, result, spec)
    check_images(files, result, spec)
    check_text(files, result, args.source_pdf, args.spec)
    check_source_text(files, result, args.spec)
    check_epubcheck(args.epub, result, args.epubcheck, spec)
    check_ace(args.epub, result, args.ace)

    failures = [row for row in result.rows if not row["ok"]]
    skips = [row for row in result.rows if row["skipped"]]
    for row in result.rows:
        status = "SKIP" if row["skipped"] else ("PASS" if row["ok"] else "FAIL")
        print(f"{status} {row['check']}" + (f" — {row['detail']}" if row["detail"] else ""))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result.rows, fh, ensure_ascii=False, indent=2)
    if skips and not args.allow_skip:
        print(f"REFUSED: {len(skips)} external guard(s) not run; pass --allow-skip for a local-only run")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
