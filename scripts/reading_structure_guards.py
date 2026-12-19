"""Per-page XHTML structural guards for the reading-copy gate — one owner for every structural rule.

`check_reading_copy.py` keeps the independent-gate contract (it never imports the generator) and delegates
the per-page structural checks here so each guard family has one named owner and the checker stays under
its file-size gate.
"""
from __future__ import annotations

import os
import re

XHTML = "{http://www.w3.org/1999/xhtml}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
LETTER = re.compile(r"[A-Za-z\u0621-\u064A]")
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _text(node):
    return "".join(node.itertext())


def _classes(node):
    return set((node.get("class") or "").split())


def _tag_name(node):
    return node.tag.rsplit("}", 1)[-1] if isinstance(node.tag, str) else ""


def structure_problems(root, name):
    """All per-page XHTML structure rules inside the named `text-integrity` contract."""
    problems = []
    for parent in root.iter():
        kids = [child for child in parent if isinstance(child.tag, str)]
        for index in range(len(kids) - 1):
            first, second = kids[index], kids[index + 1]
            if (first.tag == f"{XHTML}bdi" and second.tag == f"{XHTML}bdi"
                    and first.get("dir") == "ltr" and second.get("dir") == "ltr"
                    and not (first.tail or "").strip()):
                problems.append(f"{name}: adjacent <bdi dir=\"ltr\"> split one phrase: "
                                f"{_text(first)[:16]!r} / {_text(second)[:16]!r}")
                break
        previous_list = None
        for child in kids:
            is_list = child.tag in (f"{XHTML}ul", f"{XHTML}ol")
            if is_list:
                key = (child.tag, tuple(sorted(_classes(child))))
                if key == previous_list:
                    problems.append(f"{name}: consecutive sibling <ul>/<ol> split one list")
                    break
                previous_list = key
            else:
                previous_list = None

    inline_tags = {f"{XHTML}{tag}" for tag in
                   ("b", "strong", "i", "em", "sup", "sub", "small", "span", "bdi", "code")}
    for node in root.iter():
        if node.tag not in inline_tags:
            continue
        if node.tag == f"{XHTML}span" and node.get(EPUB_TYPE) == "pagebreak":
            continue
        if not _text(node).strip():
            problems.append(f"{name}: empty inline <{_tag_name(node)}>")
            break

    for node in root.iter():
        if node.tag not in {f"{XHTML}p", f"{XHTML}li", f"{XHTML}dt", f"{XHTML}dd",
                            f"{XHTML}h1", f"{XHTML}h2", f"{XHTML}h3", f"{XHTML}h4",
                            f"{XHTML}h5", f"{XHTML}h6"}:
            continue
        if _text(node).strip() == "·":
            problems.append(f"{name}: dangling separator '·' at block start: {_text(node)[:30]!r}")
            break

    for row in root.iter(f"{XHTML}p"):
        if "fig-row" not in _classes(row):
            continue
        boxes = [c for c in row.iter(f"{XHTML}span") if "glyphbox" in _classes(c)]
        if not boxes:
            problems.append(f"{name}: figure row has no glyph boxes: {_text(row)[:30]!r}")
            break

    for li in root.iter(f"{XHTML}li"):
        titles = [p for p in li.iter(f"{XHTML}p") if "ref-title" in _classes(p)]
        if not titles:
            continue
        links = [a for a in li.iter(f"{XHTML}a") if (a.get("href") or "").strip()]
        if len(links) != 1:
            problems.append(f"{name}: reference row has {len(links)} links, expected 1: "
                            f"{_text(titles[0])[:30]!r}")
            break
        members = set(links[0].iter())
        if not all(p in members for p in li.iter(f"{XHTML}p")
                   if _classes(p) & {"ref-title", "ref-sub"}):
            problems.append(f"{name}: reference link does not wrap the whole row: "
                            f"{_text(titles[0])[:30]!r}")
            break

    toc_bad = False
    for ul in root.iter(f"{XHTML}ul"):
        if "toc" not in _classes(ul):
            continue
        for li in [c for c in ul if isinstance(c.tag, str) and c.tag == f"{XHTML}li"]:
            links = [a for a in li.iter(f"{XHTML}a") if (a.get("href") or "").strip()]
            page_spans = [s for s in li.iter(f"{XHTML}span") if "toc-page" in _classes(s)]
            page_text = _text(page_spans[0]).strip() if page_spans else ""
            digits = page_text.translate(ARABIC_DIGITS)
            expected = f"page-{int(digits):02d}.xhtml#page-{int(digits)}" if digits.isdigit() else ""
            if len(links) != 1 or not expected or links[0].get("href") != expected:
                problems.append(f"{name}: TOC row link missing or wrong: expected {expected!r}, "
                                f"got {[a.get('href') for a in links]!r}")
                toc_bad = True
                break
        if toc_bad:
            break

    for parent in root.iter():
        kids = [child for child in parent if isinstance(child.tag, str)]
        audit = False
        for index, child in enumerate(kids):
            if child.tag == f"{XHTML}p" and "field-label" in _classes(child):
                following = kids[index + 1] if index + 1 < len(kids) else None
                label = _text(child).strip()
                if (following is None or following.tag not in (f"{XHTML}input", f"{XHTML}textarea")
                        or (following.get("aria-label") or "").strip() != label):
                    problems.append(f"{name}: field label is not paired with its control: {label[:30]!r}")
                    audit = True
                    break
            if child.tag in (f"{XHTML}input", f"{XHTML}textarea"):
                aria = (child.get("aria-label") or "").strip()
                previous = kids[index - 1] if index else None
                if (not aria or previous is None or previous.tag != f"{XHTML}p"
                        or "field-label" not in _classes(previous) or _text(previous).strip() != aria):
                    problems.append(f"{name}: form control is not paired with its label: {aria[:30]!r}")
                    audit = True
                    break
        if audit:
            break

    for table in root.iter(f"{XHTML}table"):
        for cell in list(table.iter(f"{XHTML}td")) + list(table.iter(f"{XHTML}th")):
            value = _text(cell).strip()
            if value.endswith("\u060c"):
                problems.append(f"{name}: F-5 separator leaked into a cell: {value[:30]!r}")
                break

    for node in root.iter():
        if node.tag not in {f"{XHTML}p", f"{XHTML}h1", f"{XHTML}h2", f"{XHTML}h3",
                            f"{XHTML}h4", f"{XHTML}h5", f"{XHTML}h6", f"{XHTML}td", f"{XHTML}th"}:
            continue
        value = _text(node)
        if value.count("(") != value.count(")"):
            problems.append(f"{name}: unbalanced parentheses: {value[:30]!r}")
            break

    # A span cuts a word only when the actual adjacent text (parent.text / prev.tail / span.tail) touches it.
    # The old check read an empty sibling element and flagged every TOC page number; this reads the text.
    parents = {child: parent for parent in root.iter() for child in parent}
    for span in root.iter(f"{XHTML}span"):
        if span.get(EPUB_TYPE) == "pagebreak":
            continue
        classes = _classes(span)
        if classes & {"latin", "toc-page", "toc-num", "pagebreak"} or span.get("dir") == "ltr":
            continue
        inside = _text(span).strip()
        if not inside or not (ARABIC.search(inside[0]) or ARABIC.search(inside[-1])):
            continue
        parent = parents.get(span)
        if parent is None:
            continue
        parent_children = list(parent)
        position = parent_children.index(span)
        previous = parent_children[position - 1] if position > 0 else None
        following = parent_children[position + 1] if position + 1 < len(parent_children) else None
        before_text = (parent.text or "") if previous is None else (
            previous.tail if previous.tail is not None else _text(previous))
        after_text = span.tail if span.tail is not None else (following.text or "" if following is not None else "")
        before_char = before_text[-1] if before_text else ""
        after_char = after_text[0] if after_text else ""
        if (ARABIC.search(inside[0]) and before_char and LETTER.search(before_char) and not before_char.isspace()) or \
           (ARABIC.search(inside[-1]) and after_char and LETTER.search(after_char) and not after_char.isspace()):
            problems.append(f"{name}: inline span splits an Arabic word: {inside[:20]!r}")
            break
    return problems


def visual_problems(pages, files):
    """Android WebView/@Voice visual polish: no orphan metric paragraphs, dd reset present in reading.css."""
    problems = []
    css = files.get("EPUB/styles/reading.css", b"").decode("utf-8", errors="replace")
    rule = re.search(r"dl\s*,\s*dt\s*,\s*dd\s*\{([^}]*)\}", css)
    body = rule.group(1) if rule else ""
    if not (re.search(r"margin\s*:\s*0\s*;", body) and re.search(r"padding\s*:\s*0\s*;", body)):
        problems.append("EPUB/styles/reading.css: missing dl/dt/dd margin:0 padding:0 reset")
    for sel, ch, label in ((".glyphbox::before", "(", "before"), (".glyphbox::after", ")", "after")):
        block = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", css)
        if not block or not re.search(r"content\s*:\s*" + re.escape('"' + ch + '"'), block.group(1)):
            problems.append(f"EPUB/styles/reading.css: glyph box is not delimited ({label} missing)")
    for name, root in pages:
        for node in root.iter(f"{XHTML}p"):
            classes = _classes(node)
            if "big" in classes or "cap" in classes:
                kind = "big" if "big" in classes else "cap"
                problems.append(f"{name}: isolated metric <p class=\"{kind}\">: {_text(node)[:24]!r}")
                break
        for node in root.iter(f"{XHTML}dl"):
            if "ts-table" in _classes(node):
                problems.append(f"{name}: type-scale table is still a <dl>")
                break
    return problems


def link_relation_problems(pages, spec):
    """Cross-page link relations: external hrefs in spine order equal `spec.REF_URLS`, TOC targets resolve."""
    problems = []
    by_name = {name: root for name, root in pages}
    page_order = sorted(name for name in by_name
                        if name.startswith("EPUB/text/page-") and name.endswith(".xhtml"))
    external = []
    for name in page_order:
        for anchor in by_name[name].iter(f"{XHTML}a"):
            href = (anchor.get("href") or "").strip()
            if href.startswith(("http://", "https://")):
                external.append(href)
                continue
            if not href or href.startswith("#"):
                continue
            target_rel, _, fragment = href.partition("#")
            if not target_rel.endswith(".xhtml"):
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(name), target_rel)).replace(os.sep, "/")
            if target not in by_name:
                problems.append(f"{name}: link target {href!r} is not a spine page")
                continue
            if fragment and not any(node.get("id") == fragment for node in by_name[target].iter()):
                problems.append(f"{name}: link target {href!r} has no id {fragment!r}")
    expected = list(getattr(spec, "REF_URLS", []) or [])
    if expected and external != expected:
        problems.append(f"reference hrefs do not match spec.REF_URLS: got {external!r}")
    return problems
