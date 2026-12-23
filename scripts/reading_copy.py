#!/usr/bin/env python3
"""Build the EPUB reading copy from the rendered HTML that produced the PDF — not from the PDF text layer.

WHY THE SOURCE IS HTML
The PDF is the deliverable; its text layer is a lossy projection of the markup Chrome printed (torn words,
reversed Latin runs, one-line code blocks). The rendered HTML is the same document before that projection, and
`build.py` already seals it in `manifest.json:rendered_sha256`. The reading copy is therefore built from the
rendered markup and cryptographically bound to the built PDF: the hash in the PDF's own attachment must equal
`render_markup.markup_sha256(rendered)`, the page count must equal `len(pdf.pages) == spec.PAGES == len(spec.TOC)`,
and the EPUB metadata comes from the PDF (`/ModDate`, its digest, its filename). A source that does not match the
PDF is refused by name — never mapped by guess.

WHAT IS KEPT
Every reading element: headings, paragraphs, lists, tables, code, cover/divider/back text, the printed TOC rows,
bug-report rows, reference cards, live reference links, real form controls, and figure rows. Decoration is
dropped by the same class list the print source uses (`.nav`, `.nav-lbls`, `.running-cat`, `.foot`, `.corner`,
`.light-rule`, `.artbg`, `.cover-veil`, `.div-veil`, `.orn*`, `.tail`, `<svg>`, `aria-hidden="true"`).
`glyphbox` parts — including the dashed `.glyphbox.ghost` boxes, which are visible explanatory content, not
duplicates — are kept; their parentheses are visual only (`reading.css` ::before/::after), never readable text,
so the DOM text equals the authored source.  Decorative operation arrows are dropped, not turned into text.
The text is byte-exact with the rendered source after the checker's normalization N: no synthesized captions,
colons, bullets, page titles or glyph-box parentheses; accessible names live in aria-label instead.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html as html_lib
import importlib
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _path in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import pikepdf  # noqa: E402
import render_markup  # noqa: E402
from lxml import html as lxml_html  # noqa: E402

XHTML_NS = "http://www.w3.org/1999/xhtml"
EPUB_NS = "http://www.idpf.org/2007/ops"
ARABIC_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BLOCK_TAGS = HEADINGS | {"p", "div", "ul", "ol", "table", "figure", "pre", "section", "blockquote"}
SKIP_TAGS = {"svg", "script", "style", "link", "meta", "noscript"}
SKIP_CLASSES = {
    "nav", "nav-lbls", "running-cat", "foot", "corner", "light-rule", "artbg", "cover-veil",
    "div-veil", "orn", "orn-svg", "cover-orn", "div-orn", "tail", "toc-dot", "qr", "go",
    "presentation",
}
WRAPPERS = {
    "content", "cover-t", "toc-h", "div-title", "basmala-wrap", "basmala", "basmala-frame",
    "back-center", "back-foot", "ref-bottom", "form-note",
}
CARD_WRAPPERS = {"cards2", "cards3"}


class ReadingCopyError(RuntimeError):
    """A build that would produce a lying EPUB is refused by name, never repaired silently."""


def load_spec(name):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(name)


def esc(text):
    return html_lib.escape(text or "", quote=False)


def attr(text):
    return html_lib.escape(text or "", quote=True)


def is_skipped(el):
    """One predicate for decoration: skipped tag, skipped class, or aria-hidden."""
    if not isinstance(el.tag, str):
        return True
    classes = set((el.get("class") or "").split())
    return el.tag in SKIP_TAGS or bool(classes & SKIP_CLASSES) or el.get("aria-hidden") == "true"


# One token: a word/identifier/number, allowing internal connectors only when an alphanumeric follows
# (`PDF/A-3b`, `pdf.js`, `#22695`, `3b`, `4.5:1`, `0/0/0`).  Sentence punctuation directly after an
# LTR-edged phrase is absorbed into an rtl isolate (same glyph order; no tag boundary before punctuation).
LATIN_TOKEN = r"#?[A-Za-z0-9](?:[A-Za-z0-9]|[._/:+\-](?=[A-Za-z0-9]))*"
# A phrase is one or more tokens joined by whitespace or a visible separator (· → — –); parentheses
# wrapping a phrase stay inside it so `Preview (PDFKit)` reads as one LTR unit (W3C inline bidi markup:
# tightly wrap the entire opposite-direction phrase, never one isolate per word).
LATIN_RUN = re.compile(
    rf"(?<![A-Za-z0-9])(?P<phrase>\(?{LATIN_TOKEN}(?:(?:\s+|[ \t]*[·→—–][ \t]*)\(?{LATIN_TOKEN}\)?)*\)?)"
)
ARABIC = re.compile(r"[\u0600-\u06FF]")
PUNCT_AFTER = ".,،;:!?"
LTR_EDGE = re.compile(r"^[A-Za-z0-9\u00C0-\u024F\u1E00-\u1EFF].*[A-Za-z0-9\u00C0-\u024F\u1E00-\u1EFF]$")
# Latin letters (incl. accented Latin) and Western digits: a <bdi dir="ltr"> carrying these needs lang=en.
WESTERN = re.compile(r"[A-Za-z0-9\u00C0-\u024F\u1E00-\u1EFF]")


def isolate_latin(text):
    """Wrap each Latin/number phrase in one bdi; escaping happens per piece so `&` and `<` stay well-formed.

    A parenthesis with no partner inside the match is left in the Arabic flow instead of entering the
    isolate, so an enclosing `(...)` around Arabic+Latin keeps its mirroring on the paragraph side.
    """
    pieces = []
    position = 0
    for match in LATIN_RUN.finditer(text):
        start, end = match.span()
        token = match.group("phrase")
        left = 0
        while token.startswith("(") and token.count("(") > token.count(")"):
            token = token[1:]
            left += 1
        right = 0
        while token.endswith(")") and token.count(")") > token.count("("):
            token = token[:-1]
            right += 1
        if not re.search(r"[A-Za-z0-9]", token):
            continue
        pieces.append(esc(text[position:start + left]))
        lang = ' lang="en" xml:lang="en"' if WESTERN.search(token) else ""
        stop = end - right
        direction = "ltr"
        if right == 0 and stop < len(text) and text[stop] in PUNCT_AFTER and LTR_EDGE.match(token):
            # Keep sentence punctuation inside the isolate: a tag boundary right before punctuation makes
            # tag-stripping text extraction emit "digits ." instead of "digits."; dir=rtl renders identically
            # to the trailing outside-bdi punctuation for LTR-edged phrases (measured: same glyph order).
            token += text[stop]
            stop += 1
            direction = "rtl"
        pieces.append(f'<bdi dir="{direction}"{lang}>{esc(token)}</bdi>')
        position = stop
    pieces.append(esc(text[position:]))
    return "".join(pieces)


def take_trailing_punct(el):
    """Move a punctuation char immediately after an inline element into it (no tag boundary before .،:)."""
    tail = el.tail or ""
    if tail[:1] and tail[0] in PUNCT_AFTER:
        el.tail = tail[1:]
        return tail[0]
    return ""


ADJACENT_LTR = re.compile(r'(<bdi dir="ltr"(?: lang="en" xml:lang="en")?>)((?:(?!</?bdi\b).)*)</bdi>(\s*)\1', re.S)


def merge_ltr_phrase(markup):
    """Join LTR isolates that only whitespace separates: one phrase, one isolate.

    The print source isolates each name of an arrow chain so the arrows keep the line's direction. The reading
    copy drops the arrows, so the names are one phrase again (`structure_problems` rejects a split one).
    """
    merged = None
    while merged != markup:
        merged, markup = markup, ADJACENT_LTR.sub(r"\1\2\3", markup)
    return markup


def inline(node, code=False, isolate=True):
    """Inline XHTML for one element: phrases isolated, known inline tags preserved.

    Text is buffered across dropped decoration so a chain of Latin words separated only by a decorative
    arrow (the colophon's `HTML <svg/> Chrome <svg/> PyMuPDF`) is isolated as ONE phrase with `→` kept as
    its textual separator. A decoration dropped at the start of a flow also takes its dangling `·` with it,
    and empty inline wrappers (`<i></i>`) are never emitted.
    """
    if not isinstance(node.tag, str):
        return esc(node.tail or "")
    out = []
    pending = []

    def visible_so_far():
        if any(part.strip() for part in pending):
            return True
        return bool(re.sub(r"<[^>]+>", "", "".join(out)).strip())

    def flush():
        if not pending:
            return
        raw = "".join(pending)
        pending.clear()
        out.append(esc(raw) if code or not isolate else isolate_latin(raw))

    def add_text(raw):
        raw = (raw or "").replace("\u200f", "")      # `&rlm;` serves the printed line; EPUB isolates need no mark
        if raw:
            pending.append(raw if code else re.sub(r"\s+", " ", raw))

    if node.text:
        add_text(node.text)
    for child in node:
        tag = child.tag
        if not isinstance(tag, str):
            if child.tail:
                add_text(child.tail)
            continue
        classes = set((child.get("class") or "").split())
        if is_skipped(child):
            tail = child.tail or ""
            before = visible_so_far()
            is_sep = (not code and tag == "svg" and "verse-sep" in classes)
            if is_sep and before:
                # The separator is declared on the node (class="verse-sep"), not inferred from the absence
                # of a tail: emit the dash only when visible text follows it in this same flow.
                following = (child.tail or "")
                for sib in child.itersiblings():
                    if isinstance(sib.tag, str):
                        following += "".join(sib.itertext()) + (sib.tail or "")
                    else:
                        following += sib.tail or ""
                if following.strip():
                    pending.append(" — ")
            if tail:
                if not code and not before and tail.strip() == "·":
                    tail = ""
                add_text(tail)
            continue
        if tag == "br":
            flush()
            out.append("<br/>")
        elif tag in ("b", "strong", "i", "em", "sup", "sub", "small"):
            content = inline(child, code)
            if content.strip():
                flush()
                p = take_trailing_punct(child) if not code else ""
                out.append(f"<{tag}>{content}{esc(p)}</{tag}>")
        elif tag == "code":
            text = child.text_content()
            if text:
                flush()
                out.append(f"<code>{esc(text)}</code>")
        elif tag == "span":
            if "latin" in classes:
                content = inline(child, code, isolate=False)
                if content.strip():
                    flush()
                    text = child.text_content()
                    lang = ' lang="en" xml:lang="en"' if WESTERN.search(text) else ""
                    punct = take_trailing_punct(child) if not code and LTR_EDGE.match(text.strip()) else ""
                    direction = "rtl" if punct else "ltr"
                    out.append(f'<bdi dir="{direction}"{lang}>{content}{esc(punct)}</bdi>')
            else:
                content = inline(child, code)
                if "c" in classes and code:
                    flush()
                    out.append(f'<span class="c">{content}</span>')
                elif "loz" in classes:
                    if content.strip():
                        flush()
                        out.append(f'<span class="loz">{content}</span>')
                elif content.strip():
                    flush()
                    out.append(f'<span class="{attr(" ".join(sorted(classes)))}">{content}</span>' if classes else content)
        elif tag == "bdi":
            content = inline(child, code, isolate=False)
            if content.strip():
                flush()
                text = child.text_content()
                lang = ' lang="en" xml:lang="en"' if WESTERN.search(text) else ""
                punct = take_trailing_punct(child) if not code and LTR_EDGE.match(text.strip()) else ""
                direction = "rtl" if punct else "ltr"
                out.append(f'<bdi dir="{direction}"{lang}>{content}{esc(punct)}</bdi>')
        elif tag == "a":
            content = inline(child, code)
            if content.strip():
                flush()
                out.append(content)
        else:
            content = inline(child, code)
            if content.strip():
                flush()
                out.append(content)
        if child.tail:
            add_text(child.tail)
    flush()
    return merge_ltr_phrase("".join(out))


def collapse(markup):
    return re.sub(r"\s+", " ", markup).strip()


def has_block_children(el):
    return any(isinstance(c.tag, str) and c.tag in BLOCK_TAGS for c in el)


def plan_headings(page):
    """Promote a page's highest heading to h1 and close level jumps; one plan per page."""
    headings = [e for e in page.iter() if isinstance(e.tag, str) and e.tag in HEADINGS]
    if not headings:
        return {}
    base = min(int(e.tag[1]) for e in headings)
    levels = {}
    previous = 0
    for element in headings:
        level = max(1, int(element.tag[1]) - base + 1)
        if previous and level > previous + 1:
            level = previous + 1
        levels[element] = level
        previous = level
    return levels


@dataclass
class PageContext:
    spec: object
    page: int
    total: int
    title: str
    levels: dict
    images: dict


def render_heading(el, ctx):
    level = ctx.levels.get(el, int(el.tag[1]))
    content = collapse(inline(el))
    if not content:
        return ""
    classes = (el.get("class") or "").strip()
    class_attr = f' class="{attr(classes)}"' if classes else ""
    return f"<h{level}{class_attr}>{content}</h{level}>"


def render_children(el, ctx):
    """Render block children; consecutive sibling rows of one list kind become ONE list.

    `toc-row`, `ref-row` and `ts-row` appear either directly on the page or inside `.toc`/`.refs`/`.ts-table`
    containers; both routes go through this one collector, so a row kind has one owner (WCAG 1.3.1) — seven
    one-item `<ul>`s on the report TOC become one list, and the type-scale rows become one `<ul>` with one
    continuous line per row (no `<dd>` browser-indent gap in Android WebView).
    A `.flabel` pairs with the following `.fline`/`.fbox` as a real labelled form control, and reference rows
    receive their live URL from `spec.REF_URLS` in row order.
    """
    parts = []
    run_kind = None
    run_items = []
    wrappers = {"toc-row": ("ul", "toc"), "ref-row": ("ul", "refs"), "ts-row": ("ul", "ts-table")}

    def flush_run():
        nonlocal run_kind, run_items
        if run_kind and run_items:
            tag, class_name = wrappers[run_kind]
            parts.append(f'<{tag} class="{class_name}">\n' + "\n".join(run_items) + f"\n</{tag}>")
        run_kind, run_items = None, []

    pending_label = None
    for child in el:
        kind = None
        if isinstance(child.tag, str):
            classes = set((child.get("class") or "").split())
            kind = next((candidate for candidate in wrappers if candidate in classes), None)
        if kind:
            if run_kind != kind:
                flush_run()
                run_kind = kind
            if kind == "ref-row":
                urls = list(getattr(ctx.spec, "REF_URLS", []) or [])
                url = urls[len(run_items)] if len(run_items) < len(urls) else None
                item = render_ref_item(child, url)
            elif kind == "toc-row":
                item = render_toc_row(child, ctx.total)
            else:
                item = render_ts_row(child)
            if item:
                run_items.append(item)
            pending_label = None
            continue
        classes = set((child.get("class") or "").split()) if isinstance(child.tag, str) else set()
        if "flabel" in classes:
            flush_run()
            content = collapse(inline(child))
            if content:
                parts.append(f'<p class="field-label">{content}</p>')
                pending_label = content
            else:
                pending_label = None
            continue
        if classes & {"fline", "fbox"}:
            flush_run()
            if pending_label:
                if "fline" in classes:
                    parts.append(f'<input type="text" aria-label="{attr(pending_label)}"/>')
                else:
                    parts.append(f'<textarea aria-label="{attr(pending_label)}" rows="4"></textarea>')
            pending_label = None
            continue
        pending_label = None
        flush_run()
        block = render_block(child, ctx)
        if block:
            parts.append(block)
    flush_run()
    return "\n".join(parts)


def render_table(el, ctx):
    rows = [c for c in el if isinstance(c.tag, str) and (
        "zr" in (c.get("class") or "").split() or "mr" in (c.get("class") or "").split()
        or c.get("role") == "row")]
    if not rows and el.tag == "table":
        for section in el:
            if isinstance(section.tag, str) and section.tag in ("thead", "tbody", "tfoot"):
                rows.extend(c for c in section if isinstance(c.tag, str) and c.tag == "tr")
        if not rows:
            rows = [c for c in el if isinstance(c.tag, str) and c.tag == "tr"]
    if not rows:
        return ""
    label = (el.get("aria-label") or "").strip()
    generated = not label
    caption = label or ctx.title
    caption_attr = 'data-generated="true"' if generated else f'data-source="{attr(label)}"'
    # Accessible name via aria-label on the table; the caption element stays empty so no title text the
    # author did not print becomes readable text (the source tables carry aria-label/role=table, not captions).
    out = ['<div class="table-wrap" dir="rtl">', f'<table aria-label="{attr(caption)}">',
           f"<caption {caption_attr}></caption>"]
    header = rows[0]
    header_cells = [c for c in header if isinstance(c.tag, str) and c.tag in ("div", "td", "th")]
    is_header = "h" in (header.get("class") or "").split() or any(
        c.get("role") == "columnheader" for c in header_cells)
    if is_header:
        out.append("<thead><tr>")
        for cell in header_cells:
            out.append(f'<th scope="col">{collapse(inline(cell))}</th>')
        out.append("</tr></thead>")
        body_rows = rows[1:]
    else:
        body_rows = rows
    out.append("<tbody>")
    for row in body_rows:
        cells = [c for c in row if isinstance(c.tag, str) and c.tag in ("div", "td", "th")]
        out.append("<tr>" + "".join(f"<td>{collapse(inline(cell))}</td>" for cell in cells) + "</tr>")
    out.append("</tbody></table></div>")
    return "\n".join(out)


def render_code(el):
    text = el.text_content()
    text = re.sub(r"^\n+|\n+$", "", text)
    return f'<pre dir="ltr" lang="en" xml:lang="en"><code>{esc(text)}</code></pre>'


def render_toc_row(row, total):
    def child_text(name):
        found = row.xpath(f'.//*[contains(concat(" ",normalize-space(@class)," ")," {name} ")]')
        return collapse(inline(found[0])) if found else ""

    number = child_text("n")
    title = child_text("t")
    page = child_text("p")
    if not title:
        return ""
    digits = page.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    if not digits.isdigit() or not 1 <= int(digits) <= total:
        raise ReadingCopyError(f"TOC row {title!r} has no resolvable page number: {page!r}")
    target = int(digits)
    num = f'<span class="toc-num">{number}</span> ' if number else ""
    page_span = f' <span class="toc-page">{page}</span>' if page else ""
    content = f'{num}<span class="toc-title">{title}</span>{page_span}'
    return f'<li><a href="page-{target:02d}.xhtml#page-{target}">{content}</a></li>'


def render_bug_list(el):
    rows = el.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," brow ")]')
    items = []
    for row in rows:
        fields = []
        for name, cls in (("beng", "bug-engine"), ("bissue", "bug-issue"), ("bid", "bug-id")):
            found = row.xpath(f'.//*[contains(concat(" ",normalize-space(@class)," ")," {name} ")]')
            value = collapse(inline(found[0])) if found else ""
            if value:
                fields.append(f'<p class="{cls}">{value}</p>')
        if fields:
            items.append("<li>" + "".join(fields) + "</li>")
    return '<ul class="bug-list">\n' + "\n".join(items) + "\n</ul>" if items else ""


def render_ref_item(row, url=None):
    fields = []
    for name, cls in (("nm", "ref-title"), ("sb", "ref-sub")):
        found = row.xpath(f'.//*[contains(concat(" ",normalize-space(@class)," ")," {name} ")]')
        value = collapse(inline(found[0])) if found else ""
        if value:
            fields.append(f'<p class="{cls}">{value}</p>')
    if not fields:
        return ""
    if url:
        return f'<li><a href="{attr(url)}">' + "".join(fields) + "</a></li>"
    return "<li>" + "".join(fields) + "</li>"


def render_ts_row(row):
    """A type-scale row: the sample text is the term, its `.spec` the definition, on one continuous line.

    A    `<dt>`/`<dd>` pair left the `<dd>` shifted by the browser default `margin-inline-start: 40px` in Android
    WebView/@Voice; one `<li><b>term</b> definition</li>` keeps the sample and its description together
    (WCAG 1.3.1 meaningful relationship, no visual gap) without adding punctuation to the authored text.
    """
    spec = next((c for c in row if isinstance(c.tag, str) and "spec" in (c.get("class") or "").split()), None)
    if spec is None:
        raise ReadingCopyError("ts-row has no .spec; refusing to guess the description")
    pieces = []
    if row.text and row.text.strip():
        pieces.append(collapse(isolate_latin(row.text)))
    for child in row:
        if child is spec or not isinstance(child.tag, str):
            continue
        if is_skipped(child):
            continue
        value = collapse(inline(child))
        if value:
            pieces.append(value)
    name = " ".join(pieces).strip()
    description = collapse(inline(spec))
    if not name or not description:
        return ""
    return f"<li><b>{name}</b> {description}</li>"


def _descendant_by_class(el, name):
    found = el.xpath(f'.//*[contains(concat(" ",normalize-space(@class)," ")," {name} ")]')
    return found[0] if found else None


def render_clean_list(items, list_class):
    return f'<ul class="{list_class}">\n' + "\n".join(items) + "\n</ul>" if items else ""


def render_pairs(el, list_class, label_name, value_name, sep="", strict=False):
    """Short label/value cards merge into one clean list (`<li><b>label</b> value</li>`); no added punctuation."""
    items = []
    for child in el:
        if not isinstance(child.tag, str):
            continue
        label_node = _descendant_by_class(child, label_name)
        value_node = _descendant_by_class(child, value_name)
        if label_node is None or value_node is None:
            if strict:
                return None
            continue
        label = collapse(inline(label_node))
        value = collapse(inline(value_node))
        if label and value:
            items.append(f"<li><b>{label}{sep}</b> {value}</li>")
    return render_clean_list(items, list_class)


def render_figure(el):
    caption = el.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," fig-cap ")]')
    rows = [r for r in el if isinstance(r.tag, str) and "fig-row" in (r.get("class") or "").split()]
    parts = ["<figure>"]
    if caption:
        parts.append(f"<figcaption>{collapse(inline(caption[0]))}</figcaption>")
    for row in rows:
        pieces = []
        if row.text and row.text.strip():
            pieces.append(collapse(isolate_latin(row.text)))
        for child in row:
            if is_skipped(child):
                continue
            classes = set((child.get("class") or "").split())
            if "glyphbox" in classes:
                value = collapse(inline(child))
                if value:
                    pieces.append(f'<span class="glyphbox">{value}</span>')
                continue
            if "op" in classes:
                value = collapse(inline(child))
                if value:
                    pieces.append(f'<span class="op">{value}</span>')
                continue
            value = collapse(inline(child))
            if value:
                pieces.append(value)
        content = " ".join(piece for piece in pieces if piece)
        if content:
            parts.append(f'<p class="fig-row">{content}</p>')
    parts.append("</figure>")
    return "\n".join(parts)


def render_cover_chips(el):
    items = []
    for child in el:
        if not isinstance(child.tag, str):
            continue
        content = collapse(inline(child))
        if content:
            items.append(f"<li>{content}</li>")
    return '<ul class="chips">\n' + "\n".join(items) + "\n</ul>" if items else ""


def render_cover_tags(el):
    parts = [collapse(inline(child)) for child in el if isinstance(child.tag, str)]
    parts = [part for part in parts if part]
    return f'<p class="tags">{" ".join(parts)}</p>' if parts else ""


def render_joined(el, cls):
    pieces = []
    if el.text:
        pieces.append(collapse(isolate_latin(el.text)))
    for child in el:
        if not isinstance(child.tag, str):
            continue
        if is_skipped(child):
            continue
        value = collapse(inline(child))
        if value:
            pieces.append(value)
    content = " ".join(piece for piece in pieces if piece)
    return f'<p class="{cls}">{content}</p>' if content else ""


def render_insight(el):
    return render_joined(el, "insight")


def _image_markup(el, ctx):
    """One meaningful panel `<img>` as an EPUB `<img>`; the data URI is decoded into `EPUB/images/`."""
    if not getattr(ctx.spec, "EPUB_INLINE_IMAGES", False):
        return ""
    classes = set((el.get("class") or "").split())
    if "panel-bleed" not in classes:
        return ""
    alt = (el.get("alt") or "").strip()
    if not alt:
        return ""
    src = el.get("src") or ""
    match = re.fullmatch(r"data:(image/(?:jpeg|png));base64,(.+)", src, re.S)
    if not match:
        raise ReadingCopyError(f"page {ctx.page}: image with alt has no embedded JPEG/PNG data URI")
    mime, payload = match.group(1), match.group(2)
    data = base64.b64decode(payload)
    ext = "jpg" if mime == "image/jpeg" else "png"
    rel = f"images/{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
    ctx.images["EPUB/" + rel] = data
    return f'<img src="../{rel}" alt="{attr(alt)}"/>'


def render_inline_image(el, ctx):
    """A standalone panel `<img>` with alt becomes `<figure><img/></figure>`; decoration stays skipped."""
    image = _image_markup(el, ctx)
    return f'<figure class="panel-figure">{image}</figure>' if image else ""


def render_panel_figure(el, ctx):
    """One real `<figure>` owns its image, word and caption; the display is identical to print order."""
    if not getattr(ctx.spec, "EPUB_INLINE_IMAGES", False) or is_skipped(el):
        return ""
    images = [child for child in el.iter() if isinstance(child.tag, str) and child.tag == "img"]
    if not images:
        return ""
    image = _image_markup(images[0], ctx)
    if not image:
        return ""
    word_node = el.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," big ")]')
    caption_node = el.xpath(".//figcaption")
    parts = [f'<figure class="panel-figure">{image}']
    if word_node:
        word = collapse(inline(word_node[0]))
        if word:
            parts.append(f"<p>{word}</p>")
    if caption_node:
        caption = collapse(inline(caption_node[0]))
        if caption:
            parts.append(f"<figcaption>{caption}</figcaption>")
    parts.append("</figure>")
    return "\n".join(parts)


def render_block(el, ctx):
    if not isinstance(el.tag, str):
        return ""
    tag = el.tag
    classes = set((el.get("class") or "").split())
    if is_skipped(el):
        return ""
    if tag == "img":
        return render_inline_image(el, ctx)
    if tag == "figure" and "panel-figure" in classes:
        return render_panel_figure(el, ctx)
    if tag in HEADINGS:
        return render_heading(el, ctx)
    if "toc-cols" in classes:
        parts = [collapse(inline(child)) for child in el if isinstance(child.tag, str)]
        content = " ".join(part for part in parts if part) or collapse(inline(el))
        return f'<p class="toc-cols">{content}</p>' if content else ""
    if "toc-hint" in classes:
        content = collapse(inline(el))
        return f'<p class="toc-hint">{content}</p>' if content else ""
    if "insight" in classes:
        return render_insight(el)
    if "g-row" in classes:
        return render_joined(el, "g-row")
    if tag == "p":
        content = collapse(inline(el))
        return f"<p>{content}</p>" if content else ""
    if tag in ("ul", "ol"):
        items = []
        for child in el:
            if isinstance(child.tag, str) and child.tag == "li":
                content = collapse(inline(child))
                if content:
                    items.append(f"<li>{content}</li>")
        return f"<{tag}>" + "".join(items) + f"</{tag}>" if items else ""
    if tag == "table":
        return render_table(el, ctx)
    if tag == "blockquote":
        content = render_children(el, ctx)
        return f"<blockquote>{content}</blockquote>" if content else ""
    if tag == "div" and classes & {"toc", "refs", "ts-table"}:
        return render_children(el, ctx)
    if "ztable" in classes or "mtable" in classes:
        return render_table(el, ctx)
    if "code" in classes:
        return render_code(el)
    if "figure" in classes:
        return render_figure(el)
    if "blist" in classes:
        return render_bug_list(el)
    if "cover-chips" in classes:
        return render_cover_chips(el)
    if "cover-tags" in classes:
        return render_cover_tags(el)
    if "toc-summary" in classes:
        return render_pairs(el, "toc-summary", "ts-lbl", "ts-val")
    if "sw-row" in classes:
        return render_pairs(el, "swatches", "cnm", "chex")
    if "brow" in classes:
        return ""
    if classes & WRAPPERS:
        if not has_block_children(el):
            content = collapse(inline(el))
            if not content:
                return ""
            class_attr = f' class="{attr(" ".join(sorted(classes)))}"' if classes else ""
            return f"<p{class_attr}>{content}</p>"
        return render_children(el, ctx)
    if classes & CARD_WRAPPERS:
        metrics = render_pairs(el, "metrics", "big", "cap", sep="", strict=True)
        if metrics:
            return metrics
        return f'<div class="cards">\n{render_children(el, ctx)}\n</div>'
    if "card" in classes:
        return f'<div class="card">\n{render_children(el, ctx)}\n</div>'
    if tag in ("div", "section"):
        if has_block_children(el):
            class_attr = f' class="{attr(" ".join(sorted(classes)))}"' if classes else ""
            return f"<div{class_attr}>\n{render_children(el, ctx)}\n</div>"
        content = collapse(inline(el))
        if not content:
            return ""
        class_attr = f' class="{attr(" ".join(sorted(classes)))}"' if classes else ""
        return f"<p{class_attr}>{content}</p>"
    content = collapse(inline(el))
    return f"<p>{content}</p>" if content else ""


def page_kind(page_number, total, toc):
    if page_number == 1:
        return "cover"
    if page_number == total:
        return "backmatter"
    level = toc.get(page_number, (0, ""))[0]
    if level != 1:
        return "chapter"
    for page in sorted(toc):
        if page <= page_number:
            continue
        if toc[page][0] > 1:
            return "part"
        if toc[page][0] <= 1:
            break
    return "chapter"


def page_xhtml(page_number, body, spec, toc, total, aria_title=None):
    kind = page_kind(page_number, total, toc)
    title = toc.get(page_number, (0, f"{spec.DOC_TITLE} — صفحة {page_number}"))[1]
    label = str(page_number).translate(ARABIC_DIGITS)
    role_attr = f' role="doc-{kind}"' if kind in ("chapter", "part") else ""
    aria_attr = f' aria-label="{attr(aria_title)}"' if aria_title else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_NS}" lang="ar" xml:lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>{esc(title)}</title>
  <link rel="stylesheet" type="text/css" href="../styles/reading.css"/>
</head>
<body>
<section epub:type="{kind}"{role_attr}>
  <span epub:type="pagebreak" role="doc-pagebreak" aria-label="صفحة {label}" id="page-{page_number}"></span>
  <main{aria_attr}>
{body}
  </main>
</section>
</body>
</html>
"""


def _toc_list(entries, level):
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
        lines.append(f'<li><a href="text/page-{page:02d}.xhtml#page-{page}">{esc(title)}</a>')
        if children:
            lines.append(_toc_list(children, item_level + 1))
        lines.append("</li>")
        index = following
    lines.append("</ol>")
    return "\n".join(lines)


def nav_xhtml(spec, toc, total):
    entries = sorted(toc.items())
    toc_markup = _toc_list(entries, entries[0][1][0] if entries else 1)
    contents_page = next((page for page, (_, title) in entries
                          if "المحتويات" in title or "الفهرس" in title), None)
    if contents_page is None:
        contents_page = min(toc) if toc else 1
    bodymatter = next((page for page in sorted(toc) if page > contents_page), contents_page)
    pages = []
    for page in sorted(toc):
        label = str(page).translate(ARABIC_DIGITS)
        pages.append(f'<li><a href="text/page-{page:02d}.xhtml#page-{page}">{label}</a></li>')

    return f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_NS}" lang="ar" xml:lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <title>الفهرس — {esc(spec.DOC_TITLE)}</title>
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
    <li><a epub:type="bodymatter" href="text/page-{bodymatter:02d}.xhtml#page-{bodymatter}">المتن</a></li>
  </ol>
</nav>
</body>
</html>
"""


def package_opf(spec, toc, total, modified, identifier, source_name, fonts=(), images=()):
    manifest = ['    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '    <item id="css" href="styles/reading.css" media-type="text/css"/>']
    for font in fonts:
        manifest.append(f'    <item id="{attr(font["id"])}" href="{attr(font["href"])}" '
                        f'media-type="{attr(font["media_type"])}"/>')
    for n, name in enumerate(images, 1):
        mime = "image/jpeg" if name.endswith((".jpg", ".jpeg")) else "image/png"
        manifest.append(f'    <item id="img-{n:02d}" href="{attr(name)}" media-type="{mime}"/>')
    spine = []
    for page in range(1, total + 1):
        manifest.append(f'    <item id="page-{page:02d}" href="text/page-{page:02d}.xhtml" '
                        f'media-type="application/xhtml+xml"/>')
        spine.append(f'    <itemref idref="page-{page:02d}"/>')
    language = getattr(spec, "XMP_LANGUAGE", "ar")
    summary = ("نسخة قراءة نصية مشتقة من الترميز نفسه الذي طُبع إلى PDF: العناوين والجداول والفهرس وترقيم "
               "الصفحات محفوظة دلاليًا، والنص العربي بترتيبه المنطقي، والقراءات اللاتينية معزولة.")
    author = getattr(spec, "DOC_AUTHOR", "")
    access_visual = '\n    <meta property="schema:accessMode">visual</meta>' if images else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="{language}">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{identifier}</dc:identifier>
    <dc:title>{esc(spec.DOC_TITLE)}</dc:title>
    <dc:language>{language}</dc:language>
    <dc:creator>{esc(author)}</dc:creator>
    <dc:source>{esc(source_name)}</dc:source>
    <meta property="dcterms:modified">{modified}</meta>
    <meta property="dcterms:conformsTo">EPUB Accessibility 1.1 - WCAG 2.1 Level AA</meta>
    <meta property="a11y:certifiedBy">pdf-gold-standard reading-copy gate</meta>
    <meta property="pageBreakSource">{esc(source_name)}</meta>
    <meta property="schema:accessMode">textual</meta>{access_visual}
    <meta property="schema:accessModeSufficient">textual</meta>
    <meta property="schema:accessibilityFeature">structuralNavigation</meta>
    <meta property="schema:accessibilityFeature">tableOfContents</meta>
    <meta property="schema:accessibilityFeature">pageNavigation</meta>
    <meta property="schema:accessibilityFeature">pageBreakMarkers</meta>
    <meta property="schema:accessibilityFeature">readingOrder</meta>
    <meta property="schema:accessibilityHazard">none</meta>
    <meta property="schema:accessibilitySummary">{esc(summary)}</meta>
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
h1, h2, h3, h4, h5, h6 { line-height: 1.65; text-align: start; margin: 1.1em 0 0.5em; }
p { line-height: 1.7; margin: 0 0 0.9em; text-align: start; }
ul, ol { line-height: 1.7; padding-inline-start: 1.4em; }
li { margin: 0 0 0.35em; }
.table-wrap { margin: 1em 0; overflow-x: auto; }
table { border-collapse: collapse; width: 100%; line-height: 1.65; }
caption { font-weight: bold; text-align: start; padding: 0.35em 0; }
th, td { border: 1px solid currentColor; padding: 0.4em; text-align: start; vertical-align: top; }
th { font-weight: bold; }
nav ol { line-height: 1.7; }
pre { text-align: left; white-space: pre-wrap; line-height: 1.65; margin: 1em 0; }
code { font-family: "SFMono-Regular", "Menlo", monospace; }
figure { margin: 1em 0; }
figcaption { font-weight: bold; margin-bottom: 0.5em; }
.fig-row { line-height: 1.9; }
.glyphbox::before { content: "("; }
.glyphbox::after { content: ")"; }
.field-label { font-weight: bold; margin-top: 1em; }
.toc-page { margin-inline-start: 0.6em; font-weight: bold; }
.toc-num { margin-inline-end: 0.4em; }
.chips, .refs, .bug-list, .ts-table, .metrics, .swatches, .toc-summary { list-style: none; padding-inline-start: 0; }
.ts-table, .metrics, .swatches, .toc-summary { line-height: 1.7; }
dl, dt, dd { margin: 0; padding: 0; }
.bug-engine { font-weight: bold; margin-bottom: 0.15em; }
.bug-issue { margin-bottom: 0.15em; }
.bug-id { font-size: 0.9em; }
"""


FONT_FACE_TEMPLATE = '@font-face {{ font-family: "{family}"; src: url("../{href}") format("truetype"); font-weight: {weight}; font-style: {style}; }}'


def _font_declarations(spec):
    """Validate the optional `EPUB_EMBED_FONTS` list declared by a spec; absent means no embedding."""
    declared = getattr(spec, "EPUB_EMBED_FONTS", None) or []
    if not isinstance(declared, (list, tuple)):
        raise ReadingCopyError("EPUB_EMBED_FONTS must be a list of font declarations")
    out = []
    seen_ids, seen_hrefs = set(), set()
    for item in declared:
        if not isinstance(item, dict):
            raise ReadingCopyError("EPUB_EMBED_FONTS entries must be objects")
        for key in ("id", "href", "source", "media_type", "family", "weight", "style"):
            if key not in item:
                raise ReadingCopyError(f"EPUB_EMBED_FONTS entry missing {key!r}: {item!r}")
        if item["id"] in seen_ids or item["href"] in seen_hrefs:
            raise ReadingCopyError(f"EPUB_EMBED_FONTS duplicates id/href: {item['id']!r} / {item['href']!r}")
        if not item["href"].startswith("fonts/") or ".." in item["href"].split("/") or not item["href"].isascii():
            raise ReadingCopyError(f"EPUB_EMBED_FONTS href must be an ASCII path under fonts/: {item['href']!r}")
        if not item["href"].lower().endswith(".ttf") or item["media_type"] != "font/ttf":
            raise ReadingCopyError("EPUB_EMBED_FONTS currently embeds TrueType only (href .ttf + media_type font/ttf): "
                                   f"{item['href']!r} / {item['media_type']!r}")
        if not isinstance(item["weight"], int) or isinstance(item["weight"], bool):
            raise ReadingCopyError(f"EPUB_EMBED_FONTS weight must be an integer: {item['weight']!r}")
        if item["style"] not in ("normal", "italic"):
            raise ReadingCopyError(f"EPUB_EMBED_FONTS style must be normal/italic: {item['style']!r}")
        if not os.path.isfile(item["source"]):
            raise ReadingCopyError(f"EPUB_EMBED_FONTS source font is missing: {item['source']!r}")
        seen_ids.add(item["id"]); seen_hrefs.add(item["href"])
        out.append(dict(item))
    return out


def _xhtml_chars(files):
    """Every character of the generated XHTML text (pages, nav) — the subset's unicode input."""
    chars = set()
    for name, data in files.items():
        if not name.endswith(".xhtml"):
            continue
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        text = re.sub(r"<[^>]+>", "", text)
        chars.update(html_lib.unescape(text))
    return chars


def _subset_font(source_path, chars):
    """A deterministic TTF subset of one Najd face covering every non-whitespace EPUB character."""
    from fontTools import subset
    from fontTools.ttLib import TTFont

    wanted = sorted({c for c in chars if not c.isspace() and unicodedata.category(c)[0] != "C"})
    options = subset.Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    options.notdef_outline = True
    options.recommended_glyphs = True
    options.recalc_timestamp = False
    font = TTFont(source_path)
    font.recalcTimestamp = False          # keep the face's own head.created/modified: deterministic output
    original_created, original_modified = font["head"].created, font["head"].modified
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=[ord(c) for c in wanted])
    subsetter.subset(font)
    font["head"].created = original_created
    font["head"].modified = original_modified
    cmap = font.getBestCmap() or {}
    missing = [c for c in wanted if ord(c) not in cmap]
    if missing:
        raise ReadingCopyError(
            f"embedded font {os.path.basename(source_path)} does not cover {len(missing)} EPUB character(s): "
            + ", ".join(f"{c!r}(U+{ord(c):04X})" for c in missing[:12]))
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def reading_css(fonts=(), images=()):
    """Base CSS unchanged when no fonts/images are declared; optional assets append their own rules."""
    image_css = "\nfigure img { max-width: 100%; height: auto; }" if images else ""
    if not fonts:
        return CSS + image_css
    faces = "\n".join(
        FONT_FACE_TEMPLATE.format(family=font["family"], href=font["href"], weight=font["weight"], style=font["style"])
        for font in fonts)
    body_marker = 'font-family: "Noto Naskh Arabic", "Amiri", "Geeza Pro", "Damascus", serif;'
    if body_marker not in CSS:
        raise ReadingCopyError("reading CSS body font-family marker not found")
    body = CSS.replace(body_marker, f'font-family: "{fonts[0]["family"]}", "Noto Naskh Arabic", "Amiri", "Geeza Pro", "Damascus", serif;', 1)
    return faces + "\n" + body + image_css


def modified_from_pdf(pdf_path):
    """The EPUB date comes from the PDF itself: `/ModDate` first, then its XMP `MetadataDate`.

    The built PDFs carry `xmp:MetadataDate` and no `/ModDate` (measured on the CI build), so the fallback is
    the same file's XMP timestamp, not the clock. A PDF with neither is refused rather than dated by guess.
    """
    with pikepdf.open(pdf_path) as pdf:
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
        raise ReadingCopyError(f"{pdf_path}: no usable /ModDate or xmp:MetadataDate — refusing to invent a date")
    year, month, day, hour, minute, second = match.groups()
    values = [int(year), int(month), int(day), int(hour or 0), int(minute or 0), int(second or 0)]
    if not (1 <= values[1] <= 12 and 1 <= values[2] <= 31 and values[3] <= 23
            and values[4] <= 59 and values[5] <= 59):
        raise ReadingCopyError(f"{pdf_path}: /ModDate is out of range: {raw!r}")
    return f"{values[0]:04d}-{values[1]:02d}-{values[2]:02d}T{values[3]:02d}:{values[4]:02d}:{values[5]:02d}Z"


def read_binding(pdf_path, spec, rendered, html_pages):
    """Cryptographic and structural binding to the built PDF; any mismatch refuses the build."""
    with pikepdf.open(pdf_path) as pdf:
        page_count = len(pdf.pages)
        if "manifest.json" not in pdf.attachments:
            raise ReadingCopyError(f"{pdf_path}: no manifest.json attachment — the PDF cannot vouch for its markup")
        manifest = json.loads(pdf.attachments["manifest.json"].get_file().read_bytes())
    expected = str(manifest.get("rendered_sha256") or "")
    actual = render_markup.markup_sha256(rendered)
    if not expected or expected != actual:
        raise ReadingCopyError(
            f"rendered markup {actual[:12]} != manifest rendered_sha256 {expected[:12] or '<missing>'} — "
            "this HTML is not the document the PDF was printed from")
    declared = int(getattr(spec, "PAGES", 0))
    if not (page_count == declared == len(html_pages) == len(spec.TOC)):
        raise ReadingCopyError(
            f"page counts differ: pdf={page_count} spec.PAGES={declared} html={len(html_pages)} "
            f"TOC={len(spec.TOC)} — refusing to map pages by guess")
    if manifest.get("pages") not in (None, page_count):
        raise ReadingCopyError(f"manifest pages {manifest.get('pages')} != pdf pages {page_count}")
    digest = hashlib.sha256(open(pdf_path, "rb").read()).hexdigest()
    return page_count, digest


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


def _source_ready(spec, spec_name):
    source_path = os.path.join(ROOT, getattr(spec, "SOURCE_HTML", ""))
    if not os.path.isfile(source_path):
        raise ReadingCopyError(f"{spec_name}.SOURCE_HTML not found: {source_path}")
    raw_html = open(source_path, encoding="utf-8").read()
    rendered = render_markup.rendered_markup(spec, raw_html)
    if "{{" in rendered:
        raise ReadingCopyError("rendered markup still carries an unresolved {{placeholder}}")
    document = lxml_html.fromstring(rendered)
    pages = document.xpath('//div[contains(concat(" ", normalize-space(@class), " "), " page ")]')
    return rendered, pages


def _write_epub(out_path, spec, spec_name, rendered, pages, page_count, source_name, identifier, modified):
    toc = {int(page): (int(level), str(title)) for level, title, page in spec.TOC}
    if sorted(toc) != list(range(1, page_count + 1)):
        raise ReadingCopyError(f"{spec_name}.TOC does not cover every page: {sorted(toc)}")
    files = {}
    page_words = 0
    table_count = 0
    heading_count = 0
    images = {}
    for number, page in enumerate(pages, 1):
        ctx = PageContext(spec=spec, page=number, total=page_count,
                          title=toc[number][1], levels=plan_headings(page), images={})
        body = render_children(page, ctx)
        for asset, payload in ctx.images.items():
            if asset in files and files[asset] != payload:
                raise ReadingCopyError(f"EPUB image asset collision: {asset}")
            files[asset] = payload
            images[asset[len("EPUB/"):]] = payload
        if not re.search(r"<h1[\s>]", body):
            # The TOC title names the page for assistive tech (aria-label), never as readable text the
            # author did not write (najd back cover "الغلاف الخلفي", basmala pages).
            ctx.labelled_title = toc[number][1]
        if not re.sub(r"<[^>]+>", " ", body).strip():
            raise ReadingCopyError(f"page {number} rendered empty — refusing to ship a blank reading page")
        page_words += len(re.sub(r"<[^>]+>", " ", body).split())
        table_count += len(re.findall(r"<table[\s>]", body))
        heading_count += len(re.findall(r"<h[1-6][ >]", body))
        files[f"EPUB/text/page-{number:02d}.xhtml"] = page_xhtml(
            number, body, spec, toc, page_count, aria_title=getattr(ctx, "labelled_title", None))
    files["META-INF/container.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '  <rootfiles>\n'
        '    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>\n'
        '  </rootfiles>\n'
        '</container>\n')
    files["EPUB/nav.xhtml"] = nav_xhtml(spec, toc, page_count)
    fonts = _font_declarations(spec)
    if fonts:
        chars = _xhtml_chars(files)
        for font in fonts:
            files["EPUB/" + font["href"]] = _subset_font(font["source"], chars)
    files["EPUB/package.opf"] = package_opf(spec, toc, page_count, modified, identifier, source_name,
                                            fonts=fonts, images=sorted(images))
    files["EPUB/styles/reading.css"] = reading_css(fonts, images=sorted(images))
    write_epub(out_path, files, modified)
    result = {"pages": page_count, "tables": table_count, "headings": heading_count,
              "words": page_words, "bytes": os.path.getsize(out_path), "identifier": identifier,
              "modified": modified, "rendered_sha256": render_markup.markup_sha256(rendered)}
    if fonts:
        result["fonts"] = [font["href"] for font in fonts]
    if images:
        result["images"] = sorted(images)
    return result


def build_from_source(out_path, spec_name, pdf_name):
    """Build the reading copy from the rendered source BEFORE any PDF exists (embedded in the PDF).

    Identity and date are deterministic (rendered-markup hash + spec.EPUB_MODIFIED), so this EPUB is
    byte-identical to the copy the post-PDF reading-copy job regenerates for release.
    """
    spec = load_spec(spec_name)
    if not getattr(spec, "EPUB_MODIFIED", None):
        raise ReadingCopyError(f"{spec_name} declares no EPUB_MODIFIED — a pre-PDF reading copy has no "
                               "PDF to take its identifier/date from")
    rendered, pages = _source_ready(spec, spec_name)
    page_count = len(pages)
    declared = int(getattr(spec, "PAGES", 0))
    if not (page_count == declared == len(spec.TOC)):
        raise ReadingCopyError(f"page counts differ: spec.PAGES={declared} html={page_count} "
                               f"TOC={len(spec.TOC)} — refusing to map pages by guess")
    identifier = render_markup.reading_copy_identifier(spec, rendered)
    modified = render_markup.reading_copy_modified(spec)
    return _write_epub(out_path, spec, spec_name, rendered, pages, page_count, os.path.basename(pdf_name),
                       identifier, modified)


def build(pdf_path, out_path, spec_name):
    spec = load_spec(spec_name)
    if not os.path.isfile(pdf_path):
        raise ReadingCopyError(f"PDF not found: {pdf_path}")
    rendered, pages = _source_ready(spec, spec_name)
    page_count, digest = read_binding(pdf_path, spec, rendered, pages)
    if getattr(spec, "EPUB_MODIFIED", None):
        # Source-derived identity: the same bytes as build_from_source before the PDF was printed.
        identifier = render_markup.reading_copy_identifier(spec, rendered)
        modified = render_markup.reading_copy_modified(spec)
    else:
        identifier = f"urn:uuid:{uuid5(NAMESPACE_URL, f'pdf-gold-standard:{spec.DOC_TITLE}:{digest}')}"
        modified = modified_from_pdf(pdf_path)
    return _write_epub(out_path, spec, spec_name, rendered, pages, page_count, os.path.basename(pdf_path),
                       identifier, modified)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", help="the built PDF (guide-v3-ar.pdf, report.pdf, report-print.pdf)")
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
          f"words={result['words']} bytes={result['bytes']} rendered={result['rendered_sha256'][:12]}"
          + (f" fonts={','.join(result['fonts'])}" if result.get("fonts") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
