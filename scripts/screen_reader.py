#!/usr/bin/env python3
"""The screen-reader gate: at-read, actualtext-exact, no-ctrl-in-word, draw-order, roles, parent-tree,
annot-shared, header-artifact — a gate that must FAIL on the base.

Usage:
    python3 scripts/screen_reader.py guide-v3-ar.pdf [--json out.json]
    PDF_SPEC=report_spec python3 scripts/screen_reader.py report.pdf

This is stage 1 of docs/layers/CONTRACT.md: the checks below are defined so that the measured defects of
`1c3a991` make them fail, before any fix is attempted. They are deliberately separate from `verify_pdf.gate`
until stage 2 makes the documents pass; the delivery gate then consumes this module (one definition, two
callers), so a check cannot drift into two spellings.

Checks (names are the contract's):
  at-read          walk the structure tree depth-first; a structure element with /ActualText (or /Alt on a
                   Figure) replaces every MCID beneath it, otherwise take the MCID's text (/ActualText on
                   marked content included), convert the visual order back to logical with a round-trip
                   check, and compare the word sequence to the DOM (visible text plus alt/aria-label).
                   Threshold 1.0: every block contiguous in the DOM and the concatenated sequence identical.
                   No tashkeel or formatting character is removed before the comparison (NFC + whitespace
                   only); a formatting character inside a word is itself a failure, checked on the RAW
                   text before any bidi pass.
  no-ctrl-in-word  zero formatting characters between two Arabic word characters (letters or marks) in every
                   REQUIRED reader (PDFium, MuPDF, poppler, pdf.js) and in the at-read text. A required
                   reader that cannot load FAILS by name.
  actualtext-exact  every /Span /ActualText carries exactly the punctuation of the glyphs it replaces and
                   is a contiguous segment of the displayed source (BPG §5.5.3). at-read counts words; this
                   counts the marks a tree-walking reader speaks, which the word count cannot see.
  draw-order       per page, adjacent inversions between the structure order and the draw order, on the
                   TEXT-BEARING MCID subsequence, classified by glyph origin (text matrix × CTM):
                   (a) hard — a lower line before a higher one, or a left word before a right word on one
                   line; (b) declared — the same-line RTL paint class, pinned per spec in
                   `docs/layers/draw-order-baseline.json` and bound to SOURCE_HTML's sha256: the cap must
                   equal the measured count, the baseline carries its `history` and `previous` seats, and
                   it may not rise between two seats on the same source. unplaced fails.
                   A text search anchor is not used: a common word lands on another line.
  roles            every text-bearing MCID has an ancestor in TEXT_ROLES; every block role (P, LI, Lbl, LBody,
                   H1..H6, TH, TD) carries the same word runs in the tree as in the source (one population;
                   a /P-only comparison let a block leave the guard when phase 1 changed its role); the
                   declared visual tables (.ztable) are /Table with TR/TH/TD; lists are /L with LI; page
                   furniture (.running-cat) is not in the structure tree.
  block-granularity  one block per source block: a /P may not merge several source blocks (the chips) and a
                   source list item may not be split across separate tree blocks (a number card's number
                   separated from its caption).
  mark-position    a DECLARED MEASUREMENT, not a success condition: where each required reader's copy puts
                   the percent sign and the guillemets relative to the source (PDFium copies «٥٩٪» as
                   «٪٥٩» and «الأتمتة» as »الأتمتة«; reported, not gated).
  label-position   no declared list number is copied INSIDE its own sentence by a required reader (see
                   label_position.py); positions already so are declared one by one and may only disappear.
  parent-tree      every MCID and OBJR resolves in /ParentTree to its DIRECT parent (ISO 32000-1 §14.7.4.4).
                   veraPDF does not check this; a green UA-1 file can still point 49/53 entries at /LI.
  annot-shared     no annotation dictionary is referenced from more than one page's /Annots, and every
                   annotation's /P names the page that carries it (ISO 32000-1 §12.5.2; /P is our stronger project rule). The producer was
                   ours: PyMuPDF's save(garbage=3) merged the two page-independent nav buttons into one
                   object per button (13 pages each); see `structure_repair.split_shared_annotations`.
  header-artifact  every running-header MCID is /Artifact /Pagination /Subtype /Header, out of the tree; a
                   leftover tagged copy is found at the TEXT-order page edge (first three, last two).

Exit 0 only when every check passes. A check that cannot read its input FAILS by name, never passes.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from html.parser import HTMLParser

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, PROJ)

import ctrl_chars  # noqa: E402
import logical_order  # noqa: E402
import page_text  # noqa: E402  (one PDF-side text reader, shared with the producer)
import render_markup  # noqa: E402
import spec_loader  # noqa: E402
import label_position  # noqa: E402
import text_contract  # noqa: E402

read_pages = page_text.read_pages
text_origins = page_text.text_origins

NS = spec_loader.load()  # noqa: E402
FURNITURE_CLASSES = text_contract.FURNITURE_CLASSES
TEXT_ROLES = text_contract.TEXT_ROLES


# ------------------------------------------------------------------ the DOM side
def rendered_markup():
    source = open(os.path.join(PROJ, NS.SOURCE_HTML), encoding="utf-8").read()
    return render_markup.rendered_markup(NS, source, PROJ)


def dom_text(markup: str, keep_furniture: bool = False) -> str:
    """The accessible DOM text — one definition, in text_contract, shared with the producer."""
    return text_contract.dom_text(markup, keep_furniture)


ARABIC_MARKS = text_contract.ARABIC_MARKS
WORD_RUN = text_contract.WORD_RUN


def words(text: str) -> list[str]:
    """Word runs after NFC — the tokeniser lives in text_contract, where the producer reads it too."""
    return text_contract.words(text)


def dom_words(markup: str) -> list[str]:
    return words(dom_text(markup))


def dom_semantics(markup: str) -> dict:
    """Element counts the tree's roles must agree with, including ARIA roles Chrome honours in the tag tree
    (measured: role=table on the .ztable div produced /Table, /TR, /TH and /TD with zero pixel change)."""
    tags = {}
    for tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol"):
        tags[tag] = len(re.findall(r"<%s[ >]|role=\"%s\"" % (tag, tag), markup, flags=re.I))
    tags["p"] = len(re.findall(r"<p[ >]|role=\"paragraph\"", markup, flags=re.I))
    tags["ul"] = len(re.findall(r"<ul[ >]|role=\"list\"", markup, flags=re.I))
    tags["ztable"] = len(re.findall(r'class="[^"]*\bztable\b', markup, flags=re.I))
    return tags


def dom_paragraphs(markup: str) -> list[tuple[str, ...]]:
    """The word runs of every source paragraph: <p> and every role="paragraph" element, in source order.

    A paragraph's text includes nested inline text; a nested paragraph starts its own run, so the invalid
    `<p><span role="paragraph">…</span></p>` shape is visible instead of silently merging. A tag boundary
    becomes a space, matching `text_contract.dom_text` (two block elements do not make one word).
    """
    class _ParagraphParser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.elements = []          # [tag, is_paragraph, text_buffer]
            self.paragraphs = []
            self.skip = 0               # inside style/script/svg

        def _add(self, value):
            for _tag, is_paragraph, buffer in reversed(self.elements):
                if is_paragraph:
                    buffer.append(value)
                    return

        def handle_starttag(self, tag, attrs):
            role = dict(attrs).get("role", "").strip().lower()
            if tag in ("style", "script", "svg"):
                self.skip += 1
            self._add(" ")
            self.elements.append([tag, tag == "p" or role == "paragraph", []])
            if self.elements[-1][1]:
                self.paragraphs.append(self.elements[-1][2])

        def handle_startendtag(self, tag, attrs):
            self._add(" ")

        def handle_endtag(self, tag):
            if tag in ("style", "script", "svg"):
                self.skip = max(0, self.skip - 1)
            self._add(" ")
            for index in range(len(self.elements) - 1, -1, -1):
                if self.elements[index][0] == tag:
                    del self.elements[index:]
                    break

        def handle_data(self, data):
            if not self.skip:
                self._add(data)

    parser = _ParagraphParser()
    parser.feed(markup)
    runs = []
    for buffer in parser.paragraphs:
        value = tuple(words(" ".join(buffer)))
        if value:
            runs.append(value)
    return runs


BLOCK_ROLES = ("/P", "/LI", "/Lbl", "/LBody", "/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/TH", "/TD")


def tree_blocks(pdf, texts) -> dict:
    """Word runs of every block-role structure element (BLOCK_ROLES) in depth-first structure order.

    A block's run is its whole subtree as a reader hears it: a structure-level /ActualText replaces its
    descendants, a raw MCID is converted with the same logical-order conversion as at-read, and a nested
    block's text belongs to both the nested block and its ancestor (an /LI reads its /Lbl and /LBody).
    Comparing only /P let a heading, a table cell or a list item leave the guard the moment the source
    marks it as one; the block roles are one population, not a paragraph-only check.
    """
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: index for index, page in enumerate(pages)}
    found = {role: [] for role in BLOCK_ROLES}

    def collect(node, page, stack):
        if isinstance(node, pikepdf.Array):
            for child in node:
                collect(child, page, stack)
            return
        if isinstance(node, int):
            if stack:
                raw = texts.get(page, {}).get(int(node), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer in stack:
                        buffer.append(logical if logical is not None else raw)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/OBJR":
            return
        if kind == "/MCR":
            if "/MCID" in node and stack:
                raw = texts.get(page, {}).get(int(node.MCID), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer in stack:
                        buffer.append(logical if logical is not None else raw)
            return
        role = str(node["/S"]) if "/S" in node else None
        opened = role in BLOCK_ROLES
        if opened:
            stack.append([])
        actual = _text_value(node["/ActualText"]) if "/ActualText" in node else None
        if actual is not None:
            for buffer in stack:
                buffer.append(actual)
        else:
            if "/MCID" in node and stack:
                raw = texts.get(page, {}).get(int(node.MCID), "")
                if raw.strip():
                    logical, _why = logical_order.invert_verified(raw)
                    for buffer in stack:
                        buffer.append(logical if logical is not None else raw)
            if "/K" in node:
                collect(node["/K"], page, stack)
        if opened:
            buffer = stack.pop()
            runs = tuple(words(" ".join(buffer)))
            if runs:
                found[role].append(runs)

    collect(pdf.Root.StructTreeRoot["/K"], None, [])
    return found


def tree_paragraphs(pdf, texts) -> list[tuple[str, ...]]:
    """The word runs of every /P element (the former paragraph-only view of `tree_blocks`)."""
    return tree_blocks(pdf, texts).get("/P", [])


def dom_blocks(markup: str) -> dict:
    """Word runs per block role from the source DOM: /P, /H1../H6, /LI, /TH, /TD — and /Lbl plus /LBody
    from `text_contract.list_item_blocks` (a list item's label is the element carrying `data-list-label`;
    its body is the rest, or the whole item when it declares no label).

    A block's run is all text under its element (nested block text belongs to both, the shape the tree
    mirrors). Only the source declares which runs are expected; the tree must carry the same ones.
    """
    class _BlockParser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack = []             # [tag, role, text_buffer]
            self.blocks = []
            self.skip = 0

        def _add(self, value):
            for _tag, _role, buffer in self.stack:
                buffer.append(value)

        def handle_starttag(self, tag, attrs):
            role = dict(attrs).get("role", "").strip().lower()
            if tag in ("style", "script", "svg"):
                self.skip += 1
            self._add(" ")
            block = None
            if tag == "p" or role == "paragraph":
                block = "/P"
            elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                block = "/" + tag.upper()
            elif tag == "li" or role == "listitem":
                block = "/LI"
            elif tag == "th" or role == "columnheader":
                block = "/TH"
            elif tag == "td" or role == "cell":
                block = "/TD"
            self.stack.append([tag, block, []])
            if block is not None:
                self.blocks.append((block, self.stack[-1][2]))

        def handle_startendtag(self, tag, attrs):
            self._add(" ")

        def handle_endtag(self, tag):
            if tag in ("style", "script", "svg"):
                self.skip = max(0, self.skip - 1)
            self._add(" ")
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index][0] == tag:
                    del self.stack[index:]
                    break

        def handle_data(self, data):
            if not self.skip:
                self._add(data)

    parser = _BlockParser()
    parser.feed(markup)
    out = {role: [] for role in BLOCK_ROLES}
    for role, buffer in parser.blocks:
        value = tuple(words(" ".join(buffer)))
        if value:
            out[role].append(value)
    items = text_contract.list_item_blocks(markup)
    out["/Lbl"] = [tuple(item["label"]) for item in items if item["has_label"]]
    out["/LBody"] = [tuple(item["body"]) for item in items]
    return out


def paragraph_text_problems(source_paragraphs, tree_paragraphs, limits=()):
    """The source and the tree must carry the same paragraph word runs.

    Strict: a paragraph is its word sequence; structure order and DOM order are independent, so paragraphs
    are compared as a multiset of runs, not in document order. A paragraph that mixes direction can come
    back visually ordered from the raw tool reader (the Arabic word reversed, the Latin runs moved). Those
    are declared ONE BY ONE in `docs/layers/paragraph-reader-limits.json` with the source and tree runs and
    the reason — a blanket "any mixed paragraph may differ" would stop the check from guarding 72 of the
    report's 119 paragraphs. `at-read` holds the word-order claim for the same text.
    """
    source = Counter(tuple(run) for run in source_paragraphs)
    tree = Counter(tuple(run) for run in tree_paragraphs)
    missing, extra = source - tree, tree - source
    for limit in limits:
        source_run, tree_run = tuple(limit["source"]), tuple(limit["tree"])
        if missing.get(source_run) and extra.get(tree_run):
            missing[source_run] -= 1
            extra[tree_run] -= 1
            if not missing[source_run]:
                del missing[source_run]
            if not extra[tree_run]:
                del extra[tree_run]
    problems = []
    for run, count in missing.items():
        problems.append("paragraph text missing from the tree (%d): %s" % (count, " ".join(run)[:120]))
    for run, count in extra.items():
        problems.append("tree paragraph without a source paragraph (%d): %s" % (count, " ".join(run)[:120]))
    return problems


def block_text_problems(source_blocks, tree_blocks, limits=()):
    """Every block role carries the same word runs in the tree as in the source.

    The phase-1 tag work turned paragraphs into list items and list labels into /Lbl and /LBody, and a
    /P-only comparison would have let every one of those blocks leave the guard the moment it changed role.
    One population for /P, /LI, /Lbl, /LBody, /H1../H6, /TH and /TD; the declared reader limits keep
    applying to /P alone (the index row exception), and `at-read` holds the word-order claim for all text.
    """
    problems = []
    for role in BLOCK_ROLES:
        source = [tuple(run) for run in source_blocks.get(role, ())]
        tree = [tuple(run) for run in tree_blocks.get(role, ())]
        for message in paragraph_text_problems(source, tree, limits if role == "/P" else ()):
            problems.append("%s %s" % (role, message))
    return problems


def _concatenates(target, runs):
    """True when `target` splits into two or more of `runs` end to end (word by word)."""
    runs = [tuple(run) for run in runs if run]
    if not runs:
        return False
    best = {0: 0}                      # word index -> fewest pieces reaching it
    for start in range(len(target) + 1):
        if start not in best:
            continue
        for run in runs:
            if tuple(target[start:start + len(run)]) == run:
                end = start + len(run)
                if end == start:
                    continue
                pieces = best[start] + 1
                if pieces < best.get(end, 99):
                    best[end] = pieces
    return best.get(len(target), 0) >= 2


def block_granularity_problems(source_blocks, tree_blocks):
    """One block per source block: a /P may not gather several source blocks, and a source list item may
    not be split across separate tree blocks.

    Two shapes the 2026-12-23 x-ray found: the cover chips were three independent blocks in the source
    held in one /P (and the report split a number from its caption into two paragraphs instead of one
    list item). `block_text_problems` sees both as missing/extra runs; this check names the shape.
    """
    problems = []
    source_runs = [tuple(run) for role in BLOCK_ROLES for run in source_blocks.get(role, ())]
    source_p = {tuple(run) for run in source_blocks.get("/P", ())}
    tree_runs = [tuple(run) for role in BLOCK_ROLES for run in tree_blocks.get(role, ())]
    for run in tree_blocks.get("/P", ()):
        run = tuple(run)
        if run in source_p:
            continue
        if _concatenates(run, source_runs):
            problems.append("a paragraph merges several source blocks: %s" % " ".join(run)[:120])
    tree_list = {tuple(run) for run in tree_blocks.get("/LI", ())}
    tree_list |= {tuple(run) for run in tree_blocks.get("/LBody", ())}
    for run in source_blocks.get("/LI", ()):
        run = tuple(run)
        if run in tree_list:
            continue
        if _concatenates(run, tree_runs):
            problems.append("a source list item is split across tree blocks: %s" % " ".join(run)[:120])
    return problems


BASELINE_PATH = os.path.join(PROJ, "docs", "layers", "screen-reader-baseline.json")
PARAGRAPH_LIMITS_PATH = os.path.join(PROJ, "docs", "layers", "paragraph-reader-limits.json")


def spec_name() -> str:
    """The document this run judges — the NS bound by `main()` (or the pure import load)."""
    return NS.__name__


def _load_json(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return {}


def paragraph_limits(spec=None):
    return _load_json(PARAGRAPH_LIMITS_PATH).get(spec or spec_name(), [])


def document_baseline(spec=None):
    return _load_json(BASELINE_PATH).get(spec or spec_name(), {})


def at_read_baseline_problems(state, expected):
    """P1-9: the declared broken blocks are the ceiling, by name.

    A new broken block, a different block count, or a changed sequence fails. A fixed block also fails —
    an improvement is adopted by a deliberate `--write-baseline` after review, never silently. This is the
    draw-order pattern: the gate is green while only declared defects remain, so a new one cannot hide.
    """
    if not expected:
        return ["no at-read baseline for this document (P1-9): measure it once with --write-baseline, then review"]
    problems = []
    if state["blocks"] != expected.get("blocks"):
        problems.append("at-read block count %d vs baseline %d" % (state["blocks"], expected.get("blocks")))
    if state["sequence"] != expected.get("sequence"):
        problems.append("at-read sequence %s vs baseline %s" % (state["sequence"], expected.get("sequence")))
    if state["controls"] != expected.get("controls"):
        problems.append("at-read controls-in-word %d vs baseline %d" % (state["controls"], expected.get("controls")))
    got = Counter((block["page"], block["mcid"], block["why"]) for block in state["bad"])
    want = Counter((block["page"], block["mcid"], block["why"]) for block in expected.get("bad", []))
    for (page, mcid, why), _count in sorted((got - want).items()):
        problems.append("new broken at-read block p%s mc%s: %s" % (page, mcid, why))
    for (page, mcid, why), _count in sorted((want - got).items()):
        problems.append("at-read block fixed p%s mc%s: %s — re-measure with --write-baseline" % (page, mcid, why))
    return problems


def no_ctrl_baseline_problems(state, expected):
    """The per-reader in-word counts are the declared ceiling; any movement needs a deliberate re-seat."""
    if not expected:
        return ["no no-ctrl baseline for this document (P1-9): measure it once with --write-baseline, then review"]
    problems = []
    want = expected.get("readers", {})
    for name in REQUIRED_READERS:
        if name not in state["readers"]:
            continue
        got = state["readers"][name]["in_word"]
        if name not in want:
            problems.append("baseline has no %s count" % name)
        elif got != want[name]:
            direction = "higher" if got > want[name] else "lower"
            problems.append("%s in-word %d vs baseline %d (%s — re-measure with --write-baseline)"
                            % (name, got, want[name], direction))
    if state["at_read"] != expected.get("at_read"):
        problems.append("at-read controls %d vs baseline %d" % (state["at_read"], expected.get("at_read")))
    return problems


def struct_leaves(pdf):
    """[(page, mcid, role)] in depth-first structure order."""
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: i for i, page in enumerate(pages)}
    leaves = []

    def walk(node, page, role=None):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, role)
            return
        if isinstance(node, int):
            leaves.append((page, int(node), role))
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/MCR":
            if "/MCID" in node:
                leaves.append((page, int(node.MCID), role))
            return
        if kind == "/OBJR":
            return
        role = str(node["/S"]) if "/S" in node else role
        if "/MCID" in node:
            leaves.append((page, int(node.MCID), role))
        if "/K" in node:
            walk(node["/K"], page, role)

    walk(pdf.Root.StructTreeRoot["/K"], None)
    return leaves


# ------------------------------------------------------------------ the five checks
def _text_value(value):
    """A structure /ActualText or /Alt as text, or None when the value is not a string."""
    try:
        return str(value) if isinstance(value, (pikepdf.String, str)) else None
    except Exception:
        return None


def _first_mcid(node):
    """The first MCID under a structure element, for reporting a structure-level ActualText unit."""
    if isinstance(node, pikepdf.Array):
        for child in node:
            found = _first_mcid(child)
            if found is not None:
                return found
    elif isinstance(node, int):
        return int(node)
    elif isinstance(node, pikepdf.Dictionary):
        if "/MCID" in node:
            return int(node.MCID)
        if "/K" in node:
            return _first_mcid(node["/K"])
    return None


def struct_units(pdf):
    """Units in depth-first structure order. A structure element with /ActualText (or /Alt on a Figure)
    replaces every MCID under it and the descendants are not visited: that is what the reader speaks and
    skips. Each unit: {page, mcid, role, text (override), source}."""
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: i for i, page in enumerate(pages)}
    units = []

    def walk(node, page, role=None):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, role)
            return
        if isinstance(node, int):
            units.append({"page": page, "mcid": int(node), "role": role, "text": None, "source": "mcid"})
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/MCR":
            if "/MCID" in node:
                units.append({"page": page, "mcid": int(node.MCID), "role": role, "text": None, "source": "mcid"})
            return
        if kind == "/OBJR":
            return
        role = str(node["/S"]) if "/S" in node else role
        actual = _text_value(node["/ActualText"]) if "/ActualText" in node else None
        if actual is None and role == "/Figure" and "/Alt" in node:
            actual = _text_value(node["/Alt"])
        if actual is not None:
            units.append({"page": page, "mcid": _first_mcid(node), "role": role, "text": actual,
                          "source": "structure-actualtext" if "/ActualText" in node else "figure-alt"})
            return
        if "/MCID" in node:
            units.append({"page": page, "mcid": int(node.MCID), "role": role, "text": None, "source": "mcid"})
        if "/K" in node:
            walk(node["/K"], page, role)

    walk(pdf.Root.StructTreeRoot["/K"], None)
    return units


def blocks_from_units(units, texts):
    """(blocks, round-trip failures, controls) from structure units. An override text is logical as written;
    a raw MCID is converted with `invert_verified`. The reader's text is the unit's text, not a guess."""
    blocks, bad, controls = [], [], []
    for unit in units:
        page, mcid = unit["page"], unit["mcid"]
        if page is None:
            continue
        if unit["text"] is not None:
            raw = unit["text"]
            for violation in ctrl_chars.violations(raw, arabic_only=True):
                controls.append({"page": page + 1, "mcid": mcid, "source": unit["source"], **violation})
            logical = raw
        else:
            if mcid is None:
                continue
            raw = texts.get(page, {}).get(mcid, "")
            if not raw.strip():
                continue
            for violation in ctrl_chars.violations(raw, arabic_only=True):
                controls.append({"page": page + 1, "mcid": mcid, "source": unit["source"], **violation})
            logical, why = logical_order.invert_verified(raw)
            if logical is None:
                bad.append({"page": page + 1, "mcid": mcid, "why": why})
                continue
        block_words = words(logical)
        if block_words:
            blocks.append({"page": page, "mcid": mcid, "words": block_words, "source": unit["source"]})
    return blocks, bad, controls


def actualtext_exact_findings(units, source_text):
    """Pure comparison: an ActualText must carry exactly the punctuation of the glyphs it replaces and be a
    contiguous, non-overlapping segment of the displayed source in tree order (BPG §5.5.3). `units` are
    `{actual, painted, page, mcid}`. A monotonic source cursor rejects two adjacent spans that both claim
    the same source mark — the case a per-unit count cannot see."""
    source = " ".join(unicodedata.normalize("NFC", source_text).split())
    problems = []
    cursor = 0
    for unit in units:
        actual = " ".join(unicodedata.normalize("NFC", unit["actual"]).split())
        painted = unit.get("painted", "")
        if text_contract.punctuation_counts(actual) != text_contract.punctuation_counts(painted):
            problems.append({"why": "punctuation differs", "page": unit.get("page"),
                             "mcid": unit.get("mcid"), "actual": actual,
                             "painted": " ".join(unicodedata.normalize("NFC", painted).split())})
        if not actual:
            continue
        pos = source.find(actual, cursor)
        if pos < 0:
            why = "overlaps the previous ActualText" if source.find(actual) >= 0 else "not a contiguous source segment"
            problems.append({"why": why, "page": unit.get("page"),
                             "mcid": unit.get("mcid"), "actual": actual})
        else:
            cursor = pos + len(actual)
    return problems


def _span_mcids(node):
    if isinstance(node, pikepdf.Array):
        return [mcid for child in node for mcid in _span_mcids(child)]
    if isinstance(node, int):
        return [int(node)]
    if not isinstance(node, pikepdf.Dictionary):
        return []
    if "/MCID" in node:
        return [int(node.MCID)]
    return _span_mcids(node.get("/K", []))


def actualtext_units(pdf, texts=None):
    if texts is None:
        texts = read_pages(pdf)[2]
    page_of = {page.obj.objgen: index for index, page in enumerate(pdf.pages)}
    units = []

    def walk(node):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        role = str(node.get("/S", ""))
        if role == "/Span" and "/ActualText" in node:
            mcids = _span_mcids(node.get("/K", []))
            page = page_of.get(node.get("/Pg").objgen) if node.get("/Pg") is not None else None
            painted = "".join(texts.get(page, {}).get(mcid, "") for mcid in mcids) if page is not None else ""
            units.append({"actual": str(node.ActualText), "painted": painted,
                          "page": page + 1 if page is not None else None,
                          "mcid": mcids[0] if mcids else None})
            return
        walk(node.get("/K", []))

    walk(pdf.Root.StructTreeRoot.get("/K", []))
    return units


def check_actualtext_exact(pdf, markup):
    units = actualtext_units(pdf)
    problems = actualtext_exact_findings(units, dom_text(markup))
    detail = ("every ActualText matches its glyphs' punctuation and a contiguous DOM segment (%d)"
              % len(units))
    if problems:
        first = problems[0]
        detail = "%d ActualText problem(s); first p%s mc%s (%s)" % (
            len(problems), first.get("page"), first.get("mcid"), first.get("why"))
    return {"name": "actualtext-exact", "ok": not problems, "detail": detail,
            "data": {"count": len(problems), "problems": problems[:20]}}


def check_at_read(pdf, markup, baseline=None):
    dom = dom_words(markup)
    _draw, _spoken, texts, _artifacts = read_pages(pdf)
    units = struct_units(pdf)
    blocks, bad, controls = blocks_from_units(units, texts)
    positions = [(block["page"], block["mcid"]) for block in blocks for _word in block["words"]]
    for block in blocks:
        if not _contiguous(block["words"], dom):
            bad.append({"page": block["page"] + 1, "mcid": block["mcid"],
                        "why": "block words are not contiguous in the DOM"})
    sequence = [word for block in blocks for word in block["words"]]
    diffs = _first_diffs(dom, sequence, positions)
    contiguous_failures = len([row for row in bad if "contiguous" in row["why"]])
    sequence_text = ("identical" if sequence == dom
                     else "%.3f" % difflib.SequenceMatcher(None, dom, sequence).ratio())
    state = {"blocks": len(blocks), "sequence": sequence_text, "controls": len(controls), "bad": bad}
    if baseline is None:
        baseline = document_baseline().get("at_read", {})
    problems = ([] if blocks else ["at-read found no blocks"]) + at_read_baseline_problems(state, baseline)
    detail = ("blocks %d/%d contiguous · sequence %s · controls-in-word %d · structure-actualtext %d"
              % (len(blocks) - contiguous_failures, len(blocks), sequence_text,
                 len(controls), len([unit for unit in units if unit["source"] == "structure-actualtext"])))
    if baseline:
        detail += " · declared broken: %d" % len(baseline.get("bad", []))
    if problems:
        detail += " · " + " · ".join(problems[:6])
    return {"name": "at-read", "ok": not problems, "detail": detail,
            "data": {"blocks": len(blocks), "bad": bad, "controls": controls[:20], "controls_count": len(controls),
                     "sequence": sequence_text, "diffs": diffs[:20],
                     "structure_actualtext": len([unit for unit in units if unit["source"] == "structure-actualtext"]),
                     "figure_alt": len([unit for unit in units if unit["source"] == "figure-alt"]),
                     "baseline_problems": problems}}


def _contiguous(block: list[str], dom: list[str]) -> bool:
    if not block:
        return True
    for start in range(0, len(dom) - len(block) + 1):
        if dom[start:start + len(block)] == block:
            return True
    return False


def _first_diffs(dom: list[str], sequence: list[str], positions) -> list[dict]:
    out = []
    matcher = difflib.SequenceMatcher(None, dom, sequence)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        page, mcid = positions[j1] if j1 < len(positions) else (None, None)
        out.append({"kind": tag, "dom": dom[i1:i2][:6], "pdf": sequence[j1:j2][:6],
                    "page": (page + 1) if page is not None else None, "mcid": mcid})
        if len(out) >= 20:
            break
    return out


REQUIRED_READERS = ("pdfium", "mupdf", "poppler", "pdfjs")


def missing_reader_problems(missing):
    """A required reader that could not be loaded is a FAIL by name — silence is not a pass."""
    return ["required reader unavailable: %s" % name for name in REQUIRED_READERS if name in missing]


def check_no_ctrl(pdf, texts, file_pdf=None, baseline=None):
    """Zero formatting characters between two Arabic word characters in every REQUIRED reader, and in
    at-read — compared to the declared per-reader ceiling (P1-9), not to zero: the poppler RLM limit is a
    declared defect, and a new one must still fail. A reader that fails to load is a named failure."""
    counts, missing = {}, {}
    for name in REQUIRED_READERS:
        try:
            from conformance import readers
            module = readers.load(name)
            pages = module.pages_many([pdf])[0] if hasattr(module, "pages_many") else [module.text(pdf)]
            total = sum(len(ctrl_chars.violations(page, arabic_only=True)) for page in pages)
            counts[name] = {"version": module.version(), "in_word": total}
        except Exception as exc:
            missing[name] = f"{type(exc).__name__}: {exc}"
    # What a structure reader actually speaks: a unit overridden by /ActualText is judged on the override,
    # not on the painted MCID text it replaces. The engines below still read the painted text — the two
    # numbers are different because the two readers are (STAGE2-DECISION §2).
    units = struct_units(file_pdf) if file_pdf is not None else []
    at_read_total = len(blocks_from_units(units, texts)[2]) if units else sum(
        len(ctrl_chars.violations(text, arabic_only=True))
        for page in texts.values() for text in page.values())
    state = {"readers": {name: {"in_word": row["in_word"], "version": row["version"]}
                         for name, row in counts.items()},
             "at_read": at_read_total}
    if baseline is None:
        baseline = document_baseline().get("no_ctrl", {})
    problems = missing_reader_problems(missing)
    problems += no_ctrl_baseline_problems(state, baseline)
    detail = " · ".join("%s %d" % (name, row["in_word"]) for name, row in counts.items())
    detail += " · at-read %d (override-aware)" % at_read_total
    if baseline:
        detail += " · declared: " + " · ".join(
            "%s %d" % (name, baseline.get("readers", {}).get(name, -1)) for name in REQUIRED_READERS
            if name in baseline.get("readers", {}))
    if counts.get("poppler"):
        detail += " · poppler %s" % counts["poppler"]["version"]
    if missing:
        detail += " · missing: " + ", ".join(missing)
    if problems:
        detail += " · " + " · ".join(problems[:6])
    return {"name": "no-ctrl-in-word", "ok": not problems, "detail": detail,
            "data": {"readers": counts, "missing": missing, "at_read": at_read_total,
                     "required": list(REQUIRED_READERS), "problems": problems,
                     "baseline_problems": problems}}


def inversions(by_page, position, spoken):
    """(text-bearing inversions, all-MCID inversions) — a pure function so the selftest can plant a swap."""
    text_found, all_found = [], []
    for page, sequence in by_page.items():
        for label, keep in (("all", lambda _page, _mcid: True),
                            ("text", lambda page, mcid: mcid in spoken.get(page, ()))):
            filtered = [item for item in sequence if keep(page, item[0])]
            found = text_found if label == "text" else all_found
            for a, b in zip(filtered, filtered[1:]):
                pa, pb = position.get(page, {}).get(a[0]), position.get(page, {}).get(b[0])
                if pa is None or pb is None or pa <= pb:
                    continue
                found.append({"page": page + 1, "before": a[0], "after": b[0], "draw": (pa, pb)})
    return text_found, all_found


def classify_draw_order(by_page, position, spoken, origins):
    """Split paint-order inversions by the glyph positions of their two MCIDs.

    hard: the tree itself reads wrong — a lower line before a higher one, or a left word before a right
    word on the same line. declared: the tree reads right-to-left and Chrome paints left-to-right, which a
    tag-aware reader ignores and a paint-order reader (MuPDF) hears reversed. unplaced: an inversion whose
    glyph origin could not be read — a gate may not call that clean.
    """
    hard, declared, unplaced = [], [], []
    for page, sequence in by_page.items():
        text = [mcid for mcid, _role in sequence if mcid in spoken.get(page, ())]
        for a, b in zip(text, text[1:]):
            pa, pb = position.get(page, {}).get(a), position.get(page, {}).get(b)
            oa, ob = origins.get(page, {}).get(a), origins.get(page, {}).get(b)
            row = {"page": page + 1, "before": a, "after": b, "draw": (pa, pb)}
            if pa is None or pb is None or oa is None or ob is None:
                unplaced.append(dict(row, kind="unplaced"))
                continue
            if pa <= pb:
                continue
            tolerance = max(2.0, max(oa[2], ob[2]) * 0.6)
            if abs(oa[1] - ob[1]) > tolerance:
                if oa[1] < ob[1]:          # PDF y grows upwards: 'before' sits on the lower line
                    hard.append(dict(row, kind="cross-line", y=(oa[1], ob[1])))
            elif oa[0] < ob[0]:            # 'before' sits to the left of 'after' on one line
                hard.append(dict(row, kind="same-line-ltr", x=(oa[0], ob[0])))
            else:                           # right-to-left reading; paint order is the visual left-to-right
                declared.append(dict(row, kind="same-line-rtl", x=(oa[0], ob[0])))
    return hard, declared, unplaced


def current_source_sha256(spec=None):
    """SHA-256 of the spec's SOURCE_HTML — the content identity a draw-order baseline is bound to."""
    ns = spec_loader.load(spec) if spec else NS
    with open(os.path.join(PROJ, ns.SOURCE_HTML), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


HEX64 = re.compile(r"^[0-9a-f]{64}\Z")


def _valid_seat(item):
    return (isinstance(item, dict) and isinstance(item.get("source_sha256"), str)
            and bool(HEX64.match(item["source_sha256"]))
            and isinstance(item.get("same_line_rtl"), int)
            and not isinstance(item.get("same_line_rtl"), bool)
            and item["same_line_rtl"] >= 0)


def _git_show_bytes(refpath):
    try:
        proc = subprocess.run(["git", "-C", PROJ, "show", refpath],
                              capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def committed_draw_order_base(spec=None):
    """The bound seat history at origin/main: its baseline cap plus the SOURCE_HTML content at that ref.

    Pre-merge origin/main may carry the newer schema or the legacy schema without a source hash; in the
    legacy case the source file at origin/main (the current name or the pre-rename guide name) is hashed
    so the cap is bound to the content it was measured on. Missing base fails closed with a named problem."""
    spec = spec or NS.__name__
    raw = _git_show_bytes("origin/main:docs/layers/draw-order-baseline.json")
    if raw is None:
        return None, "cannot read origin/main:docs/layers/draw-order-baseline.json"
    try:
        entry = json.loads(raw.decode("utf-8")).get(spec)
    except (ValueError, UnicodeDecodeError) as exc:
        return None, f"origin/main baseline is unreadable: {exc}"
    if entry is None:
        # A document that did not exist at origin/main: its seat history starts on this branch. The anchor
        # is ABSENT, not unknown — and only for a spec this branch actually declares: an unknown name (a
        # typo, or a caller probing an absent spec) still fails closed. The caller requires the first seat
        # to be verified against the measured count (declared=), so the cap cannot be edited without one.
        try:
            spec_loader.load(spec)
        except Exception:
            return None, f"origin/main baseline has no entry for {spec!r}"
        return {"absent": True, "history": []}, None
    if not isinstance(entry, dict) or not isinstance(entry.get("same_line_rtl"), int):
        return None, f"origin/main baseline has no usable entry for {spec!r}"
    cap = int(entry["same_line_rtl"])
    bound = entry.get("source_sha256")
    if not isinstance(bound, str) or not HEX64.match(bound):
        ns = spec_loader.load(spec)
        candidates = [ns.SOURCE_HTML]
        if spec == "nav_spec":
            candidates.append("guide-" + "v2.html")
        bound = None
        for name in candidates:
            content = _git_show_bytes(f"origin/main:{name}")
            if content is not None:
                bound = hashlib.sha256(content).hexdigest()
                break
        if bound is None:
            return None, f"cannot read origin/main source file for {spec!r}"
    hist = entry.get("history")
    if isinstance(hist, list) and hist and all(_valid_seat(item) for item in hist):
        if hist[-1]["source_sha256"] != bound or hist[-1]["same_line_rtl"] != cap:
            return None, "origin/main baseline history does not end at its own seat"
        base_history = [{"source_sha256": item["source_sha256"], "same_line_rtl": item["same_line_rtl"]}
                        for item in hist]
    else:
        base_history = [{"source_sha256": bound, "same_line_rtl": cap}]
    return {"source_sha256": bound, "same_line_rtl": cap, "history": base_history}, None


_AUTO_BASE = object()


def draw_order_baseline_problems(entry, current_sha=None, base=_AUTO_BASE, declared=None):
    """Mechanical rules for a baseline entry: the bound source hash must match, the cap must equal the
    last recorded seat (and the measured count when given), and the seat history must preserve the
    origin/main bound seat history as a prefix — a content re-seat appends one seat, and a cap may not
    rise on an unchanged source. A cap edit without a seat is refused before any PDF is measured; a
    missing anchor fails closed with a named problem."""
    problems = []
    if not isinstance(entry, dict) or "same_line_rtl" not in entry:
        return ["baseline entry is not an object with same_line_rtl"]
    cap = entry["same_line_rtl"]
    if not isinstance(cap, int) or cap < 0:
        problems.append("same_line_rtl is not a non-negative integer")
    if declared is not None and isinstance(cap, int) and cap != declared:
        problems.append("declared %d does not equal the pinned cap %d — re-measure and lower or re-seat "
                        "with a new source hash" % (declared, cap))
    sha = current_sha if current_sha is not None else current_source_sha256()
    bound = entry.get("source_sha256")
    if not isinstance(bound, str) or not HEX64.match(bound):
        problems.append("baseline has no valid source_sha256 — bind the cap to SOURCE_HTML")
    elif bound != sha:
        problems.append("baseline source_sha256 %s does not match current %s — re-measure the build"
                        % (bound[:12], sha[:12]))
    previous = entry.get("previous")
    if not _valid_seat(previous):
        problems.append("baseline has no valid previous seat (source_sha256 + same_line_rtl)")
        previous = None
    history = entry.get("history")
    if not isinstance(history, list) or not history or not all(_valid_seat(item) for item in history):
        problems.append("baseline has no valid history of seats (source_sha256 + same_line_rtl)")
        history = []
    if history and isinstance(cap, int):
        last = history[-1]
        if last["source_sha256"] != bound or last["same_line_rtl"] != cap:
            problems.append("entry does not match the last history seat (cap or source hash edited without a seat)")
        for before, after in zip(history, history[1:]):
            if before["source_sha256"] == after["source_sha256"] and after["same_line_rtl"] > before["same_line_rtl"]:
                problems.append("cap rises %d -> %d on unchanged source_sha256 %s — the cap may only go down "
                                "for the same source" % (before["same_line_rtl"], after["same_line_rtl"],
                                                         after["source_sha256"][:12]))
        expected = history[-2] if len(history) >= 2 else history[-1]
        if previous is not None and (previous["source_sha256"], previous["same_line_rtl"]) != (
                expected["source_sha256"], expected["same_line_rtl"]):
            problems.append("previous seat does not match the recorded history")
    anchor = base
    if anchor is _AUTO_BASE:
        anchor, err = committed_draw_order_base()
        if err:
            problems.append("cannot anchor draw-order baseline against origin/main: " + err)
            anchor = None
    if anchor is not None:
        if anchor.get("absent"):
            # New document: there is no seat history at origin/main to preserve; the first seat must be
            # verified against the measured count instead of merely declared.
            if declared is None:
                problems.append("a document absent from origin/main must verify its first seat against the "
                                "measured count (declared=)")
        else:
            base_history = [{"source_sha256": item["source_sha256"], "same_line_rtl": item["same_line_rtl"]}
                            for item in anchor.get("history", []) if _valid_seat(item)]
            pairs = lambda seq: [(item["source_sha256"], item["same_line_rtl"]) for item in seq]
            if not base_history or pairs(history)[:len(base_history)] != pairs(base_history):
                problems.append("history does not preserve the origin/main seat history as a prefix")
            if (isinstance(bound, str) and anchor.get("source_sha256") == bound
                    and isinstance(cap, int) and cap > int(anchor.get("same_line_rtl", -1))):
                problems.append("cap rises %d -> %d against committed origin/main baseline on unchanged "
                                "source_sha256 %s" % (int(anchor["same_line_rtl"]), cap, bound[:12]))
            if bound != anchor.get("source_sha256") and declared is None:
                problems.append("a new-source seat must be verified against the measured count (declared=)")
    return problems


def draw_order_limit(spec=None, declared=None):
    """The declared cap for the RTL paint-order class, per document spec, bound to its SOURCE_HTML's hash."""
    path = os.path.join(PROJ, "docs", "layers", "draw-order-baseline.json")
    try:
        with open(path, encoding="utf-8") as fh:
            baseline = json.load(fh)
    except (OSError, ValueError):
        return None, "the draw-order baseline is missing or unreadable: %s" % path, []
    spec = spec or NS.__name__
    entry = baseline.get(spec)
    if not isinstance(entry, dict) or "same_line_rtl" not in entry:
        return None, "no draw-order baseline for spec %r in %s" % (spec, path), []
    sha = current_source_sha256(spec)
    anchor, err = committed_draw_order_base(spec)
    problems = []
    if err:
        problems.append("cannot anchor draw-order baseline against origin/main: " + err)
    problems += draw_order_baseline_problems(entry, current_sha=sha, base=anchor, declared=declared)
    return int(entry["same_line_rtl"]), spec, problems


def check_draw_order(pdf):
    draw, spoken, _texts, _artifacts = read_pages(pdf)
    leaves = struct_leaves(pdf)
    by_page = defaultdict(list)
    for page, mcid, role in leaves:
        if page is not None:
            by_page[page].append((mcid, role))
    position = {page: {mcid: i for i, mcid in enumerate(order)} for page, order in draw.items()}
    origins = text_origins(pdf)
    hard, declared, unplaced = classify_draw_order(by_page, position, spoken, origins)
    limit, info, baseline_problems = draw_order_limit(declared=len(declared))
    spec = info if limit is not None else NS.__name__
    detail = ("declared same-line RTL %d/%s · hard %d (cross-line %d · same-line LTR %d) · unplaced %d"
              % (len(declared), limit if limit is not None else "?",
                 len(hard),
                 len([row for row in hard if row["kind"] == "cross-line"]),
                 len([row for row in hard if row["kind"] == "same-line-ltr"]), len(unplaced)))
    if limit is None:
        detail = info
    if baseline_problems:
        detail += " · " + " · ".join(baseline_problems)
    ok = (limit is not None and not hard and not unplaced and len(declared) == limit
          and not baseline_problems)
    return {"name": "draw-order", "ok": ok, "detail": detail,
            "data": {"spec": spec, "limit": limit, "declared": len(declared), "hard": hard[:20],
                     "unplaced": unplaced[:20], "same_line_rtl": declared[:20],
                     "baseline_problems": baseline_problems}}


def text_without_semantic(pdf, spoken):
    """Text-bearing MCIDs whose ancestor chain has no TEXT_ROLES role: NonStruct/Div/Document alone is not
    a paragraph, and a reader that trusts the tree has nothing to announce as a block."""
    pages = list(pdf.pages)
    page_index = {page.obj.objgen: i for i, page in enumerate(pages)}
    bad = []

    def record(page, mcid, chain):
        if page is None or mcid is None:
            return
        if int(mcid) not in spoken.get(page, ()):
            return
        if not any(role in TEXT_ROLES for role in chain):
            bad.append({"page": page + 1, "mcid": int(mcid), "chain": chain})

    def walk(node, page, chain):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, chain)
            return
        if isinstance(node, int):
            record(page, node, chain)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        kind = str(node.get("/Type", ""))
        if kind == "/MCR":
            if "/MCID" in node:
                record(page, node.MCID, chain)
            return
        if kind == "/OBJR":
            return
        role = str(node["/S"]) if "/S" in node else None
        new_chain = chain + [role] if role else chain
        if "/MCID" in node:
            record(page, node.MCID, new_chain)
        if "/K" in node:
            walk(node["/K"], page, new_chain)

    walk(pdf.Root.StructTreeRoot["/K"], None, [])
    return bad


def paragraph_heading_problems(pdf):
    """Every /P that has an /H1../H6 descendant. A heading inside a paragraph is a block boundary the
    tag tree hides: the reader speaks one paragraph, so a visual title and its sentence run together
    (the 2026-12-11 band defect, S2). The producer now emits the band title as its own /H2; this check
    refuses a regression that puts it back inside the band's /P."""
    problems = []

    def headings_below(node):
        found = []
        def walk(current):
            if isinstance(current, pikepdf.Array):
                for child in current:
                    walk(child)
                return
            if not isinstance(current, pikepdf.Dictionary):
                return
            role = str(current.get("/S", "")) if "/S" in current else ""
            if role in TEXT_ROLES and role.startswith("/H") and len(role) == 3 and role[2].isdigit():
                found.append(role)
            if "/K" in current:
                walk(current["/K"])
        walk(node)
        return found

    def first_mcid(node):
        if isinstance(node, pikepdf.Array):
            for child in node:
                value = first_mcid(child)
                if value is not None:
                    return value
        elif isinstance(node, int):
            return int(node)
        elif isinstance(node, pikepdf.Dictionary):
            if "/MCID" in node:
                return int(node["/MCID"])
            if "/K" in node:
                return first_mcid(node["/K"])
        return None

    def walk(node):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        role = str(node.get("/S", "")) if "/S" in node else ""
        if role == "/P":
            headings = headings_below(node.get("/K"))
            if headings:
                problems.append({"mcid": first_mcid(node), "headings": sorted(set(headings))})
        if "/K" in node:
            walk(node["/K"])

    walk(pdf.Root.StructTreeRoot["/K"])
    return problems


def role_problems(semantic, roles, table_rows, list_items, furniture, without_semantic=0,
                  paragraph_mismatches=(), paragraph_headings=0):
    """The rules of `roles`, pure so the selftest can plant a missing role, a div-only table, a paragraph
    with different text, or a text MCID with no semantic ancestor."""
    problems = []
    # The source and the tree must agree on paragraphs, and on their text: a nested <p><span
    # role="paragraph"> used to hide an outer paragraph from Chrome's tagger while the source still counted
    # it. The count is not a substitute for the text check below; both are required.
    if semantic["p"] != roles["/P"]:
        problems.append("p %d vs /P %d" % (semantic["p"], roles["/P"]))
    for tag, role in (("table", "/Table"),):
        if semantic[tag] != roles[role]:
            problems.append("%s %d vs %s %d" % (tag, semantic[tag], role, roles[role]))
    if semantic["ul"] + semantic["ol"] != roles["/L"]:
        problems.append("lists %d vs /L %d" % (semantic["ul"] + semantic["ol"], roles["/L"]))
    for level in range(1, 7):
        if semantic["h%d" % level] != roles["/H%d" % level]:
            problems.append("h%d %d vs /H%d %d" % (level, semantic["h%d" % level], level, roles["/H%d" % level]))
    if semantic.get("ztable", 0) and semantic["ztable"] != roles["/Table"]:
        # The guide declares its visual table by class AND role=table; the rule only has a population when
        # the class is present. A report that declares its tables by role alone is covered by the table rule
        # above — the earlier unconditional compare read that legitimate declaration as a defect.
        problems.append("visual tables %d vs /Table %d" % (semantic.get("ztable", 0), roles["/Table"]))
    if roles["/Table"] and table_rows["with_rows"] != roles["/Table"]:
        problems.append("%d table(s) without TR" % (roles["/Table"] - table_rows["with_rows"]))
    if roles["/Table"] and table_rows["with_cells"] != roles["/Table"]:
        problems.append("%d table(s) without TH/TD in every row" % (roles["/Table"] - table_rows["with_cells"]))
    if roles["/L"] and list_items["with_items"] != roles["/L"]:
        problems.append("%d list(s) without LI" % (roles["/L"] - list_items["with_items"]))
    if paragraph_headings:
        problems.append("%d paragraph(s) contain a heading" % paragraph_headings)
    if without_semantic:
        problems.append("%d text MCID(s) without a semantic ancestor" % without_semantic)
    for mismatch in paragraph_mismatches:
        problems.append(mismatch)
    if furniture:
        problems.append("%d running-header MCID(s) inside the structure tree" % furniture)
    return problems


def _table_shape(node):
    """(has a TR anywhere below, every TR has a TH/TD child)."""
    rows = []

    def collect(current):
        if isinstance(current, pikepdf.Array):
            for child in current:
                collect(child)
            return
        if not isinstance(current, pikepdf.Dictionary):
            return
        if str(current.get("/S")) == "/TR":
            rows.append(current)
        if "/K" in current:
            collect(current["/K"])

    collect(node)
    every_row_has_cell = bool(rows)
    for row in rows:
        kids = row.get("/K", [])
        kids = list(kids) if isinstance(kids, pikepdf.Array) else [kids]
        if not any(isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) in ("/TD", "/TH") for kid in kids):
            every_row_has_cell = False
    return bool(rows), every_row_has_cell


def check_roles(pdf, markup, limits=None):
    roles = Counter()
    table_rows = Counter()
    list_items = Counter()

    def walk(node):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        kind = str(node.get("/Type", ""))
        if kind in ("/MCR", "/OBJR"):
            return
        role = str(node.get("/S")) if "/S" in node else None
        if role:
            roles[role] += 1
            if role == "/Table":
                table_rows["tables"] += 1
                has_rows, has_cells = _table_shape(node)
                table_rows["with_rows"] += int(has_rows)
                table_rows["with_cells"] += int(has_cells)
            if role == "/L":
                list_items["lists"] += 1
                kids = node.get("/K", [])
                kids = list(kids) if isinstance(kids, pikepdf.Array) else [kids]
                if any(str(k.get("/S")) == "/LI" for k in kids if isinstance(k, pikepdf.Dictionary)):
                    list_items["with_items"] += 1
        if "/K" in node:
            walk(node["/K"])

    walk(pdf.Root.StructTreeRoot["/K"])
    semantic = dom_semantics(markup)
    _draw, spoken, texts, _artifacts = read_pages(pdf)
    without_semantic = text_without_semantic(pdf, spoken)
    furniture = _furniture_in_tree(pdf, markup)
    if limits is None:
        limits = paragraph_limits()
    paragraph_mismatches = block_text_problems(dom_blocks(markup), tree_blocks(pdf, texts), limits)
    paragraph_headings = paragraph_heading_problems(pdf)
    problems = role_problems(semantic, roles, table_rows, list_items, furniture, len(without_semantic),
                             paragraph_mismatches, len(paragraph_headings))
    ok = not problems
    detail = "; ".join(problems) or (
        "every text MCID has a semantic ancestor · p %d vs /P %d · every block's words match the tree · "
        "no paragraph contains a heading · tables/lists/headings agree" % (semantic["p"], roles["/P"]))
    if limits:
        detail += " · declared paragraph reader limits: %d" % len(limits)
    return {"name": "roles", "ok": ok, "detail": detail,
            "data": {"problems": problems, "roles": dict(roles), "semantic": semantic,
                     "table_rows": dict(table_rows), "furniture_in_tree": furniture,
                     "text_without_semantic": len(without_semantic),
                     "text_without_semantic_sample": without_semantic[:10],
                     "paragraph_mismatches": paragraph_mismatches[:10],
                     "paragraph_headings": paragraph_headings[:10],
                     "paragraph_limits": len(limits)}}


def check_block_granularity(pdf, markup):
    """One block per source block: a /P may not merge several source blocks and a list item may not be
    split across separate tree blocks. Names the shapes the block-text comparison sees as missing runs."""
    texts = read_pages(pdf)[2]
    problems = block_granularity_problems(dom_blocks(markup), tree_blocks(pdf, texts))
    return {"name": "block-granularity", "ok": not problems,
            "detail": ("one block per source block: no /P merges source blocks and no list item is split"
                       if not problems else "; ".join(problems[:4])),
            "data": {"problems": problems[:20]}}


def _mark_stats(text: str) -> dict:
    """Where the percent sign and the guillemets sit: before/after a digit for ٪, and a paired «» or a
    mirrored »« for the brackets."""
    digits = set("0123456789" + "٠١٢٣٤٥٦٧٨٩")
    ok = reversed_ = other = 0
    for index, char in enumerate(text):
        if char != "٪":
            continue
        before = text[index - 1] if index else ""
        after = text[index + 1] if index + 1 < len(text) else ""
        if before in digits and after not in digits:
            ok += 1
        elif after in digits and before not in digits:
            reversed_ += 1
        else:
            other += 1
    brackets = [char for char in text if char in "«»"]
    pair_ok = pair_mirrored = pair_other = 0
    for index in range(0, len(brackets) - 1, 2):
        pair = brackets[index] + brackets[index + 1]
        if pair == "«»":
            pair_ok += 1
        elif pair == "»«":
            pair_mirrored += 1
        else:
            pair_other += 1
    if len(brackets) % 2:
        pair_other += 1
    return {"percent_ok": ok, "percent_reversed": reversed_, "percent_other": other,
            "brackets_ok": pair_ok, "brackets_mirrored": pair_mirrored, "brackets_other": pair_other}


def check_mark_position(pdf_path, markup):
    """A DECLARED MEASUREMENT, not a success condition: where each reader's copy puts the percent sign
    and the guillemets relative to the source. PDFium copies «٥٩٪» as «٪٥٩» (report p6) and «الأتمتة» as
    »الأتمتة«, and no check caught it; the numbers are reported for the reviewer to decide on."""
    source = _mark_stats(dom_text(markup))
    measured = {}
    for name in REQUIRED_READERS:
        try:
            from conformance import readers
            module = readers.load(name)
            pages = module.pages_many([pdf_path])[0] if hasattr(module, "pages_many") else [module.text(pdf_path)]
            measured[name] = _mark_stats("\n".join(pages))
        except Exception as exc:
            measured[name] = {"error": "%s: %s" % (type(exc).__name__, exc)}
    detail = ("declared measurement (not a condition) · source percent %d ok · brackets «» %d ok · "
              % (source["percent_ok"], source["brackets_ok"])
              + " · ".join("%s pct reversed %d, brackets mirrored %d"
                           % (name, row.get("percent_reversed", -1), row.get("brackets_mirrored", -1))
                           for name, row in measured.items()))
    return {"name": "mark-position", "ok": True, "detail": detail,
            "data": {"source": source, "readers": measured, "condition": False}}


def check_label_position(pdf_path, markup, spec=None):
    """A declared list number never lands inside its own sentence, in any required reader's copy."""
    from conformance import readers
    pages, failed = {}, []
    for name in REQUIRED_READERS:
        try:
            pages[name] = readers.load(name).pages_many([pdf_path])[0]
        except Exception as exc:
            failed.append("required reader failed: %s (%s)" % (name, type(exc).__name__))
    rows = label_position.measure(markup, pages)
    limits = label_position.declared_limits(spec or spec_name())
    problems = failed + label_position.problems(rows, limits)
    detail = ("; ".join(problems[:6]) + (" … %d more" % (len(problems) - 6) if len(problems) > 6 else "")
              if problems else "%d labelled item(s) × %d reader(s) · declared positions: %d"
              % (len(label_position.labelled_items(markup)), len(pages), len(limits)))
    return {"name": "label-position", "ok": not problems, "detail": detail,
            "data": {"problems": problems, "declared": len(limits),
                     "inside": [row for row in rows if row["status"] == "inside"]}}


def _furniture_texts(markup):
    """The `.running-cat` strings as word runs — the extraction lives in render_markup, so the producer
    that converts them to /Header artifacts and this check read the same source definition."""
    return [" ".join(words(text)) for text in render_markup.furniture_texts(markup)]


def _furniture_in_tree(pdf, markup):
    """Count running headers that are in the tree, page by page: only the first/last text MCIDs in the
    page's draw order can be page furniture, so a title repeated in the body or the TOC is not counted."""
    draw, spoken, texts, artifacts = read_pages(pdf)
    needles = [words(text) for text in _furniture_texts(markup)]
    found = []
    for page, edge in page_text.edge_mcids(draw, spoken).items():
        for mcid in edge:
            raw = texts.get(page, {}).get(mcid, "")
            if not raw.strip():
                continue
            guess, _why = logical_order.invert_verified(raw)
            hay = words(guess if guess else raw)
            if any(hay[i:i + len(needle)] == needle
                   for needle in needles if needle
                   for i in range(len(hay) - len(needle) + 1)):
                found.append((page + 1, mcid))
    return len(found)


def _number_tree_items(node):
    if isinstance(node, pikepdf.Dictionary):
        nums = node.get("/Nums")
        if nums is not None:
            for index in range(0, len(nums) - 1, 2):
                yield int(nums[index]), nums[index + 1]
        for kid in node.get("/Kids", []):
            yield from _number_tree_items(kid)


def _same_object(left, right):
    try:
        return left.objgen == right.objgen
    except Exception:
        return left == right


def parent_tree_problems(pdf):
    """Every MCID and OBJR must find its DIRECT parent in the ParentTree (ISO 32000-1 §14.7.4.4).

    Chrome writes most /LI children as bare integers; a wrapper that moves them into /LBody must update the
    entry too. veraPDF does not see this, so it is a gate check: 49/53 were still pointing at /LI in 2c.
    """
    root = pdf.Root.get("/StructTreeRoot")
    if root is None:
        return []
    parent_tree = root.get("/ParentTree")
    if parent_tree is None:
        return [{"kind": "missing-parent-tree", "detail": "a structure tree without /ParentTree"}]
    tables = dict(_number_tree_items(parent_tree))
    page_keys = {}
    page_numbers = {}
    for index, page in enumerate(pdf.pages):
        page_numbers[page.obj.objgen] = index + 1
        key = page.obj.get("/StructParents")
        if key is not None:
            page_keys[page.obj.objgen] = int(key)

    def page_of(node, inherited):
        if isinstance(node, pikepdf.Dictionary) and "/Pg" in node:
            try:
                return node["/Pg"].objgen
            except Exception:
                return inherited
        return inherited

    def role_of(value):
        if isinstance(value, pikepdf.Dictionary):
            return str(value.get("/S", value.get("/Type", "/?")))
        return type(value).__name__

    def check_mcid(owner, page, mcid):
        if owner is None:
            return
        key = page_keys.get(page)
        array = tables.get(key) if key is not None else None
        if array is not None and mcid < len(array):
            actual = array[mcid]
            if _same_object(actual, owner):
                return
            problems.append({"kind": "mcid", "page": page_numbers.get(page), "mcid": mcid,
                             "expected": role_of(owner), "actual": role_of(actual)})
            return
        # No page key (or no array): the direct parent can still be proven if exactly one table maps the
        # MCID to this owner. Otherwise the entry is missing and the gate says so by name.
        hits = [array[index] for array in tables.values() if mcid < len(array)
                for index in (mcid,) if _same_object(array[index], owner)]
        if len(hits) == 1:
            return
        problems.append({"kind": "mcid", "page": page_numbers.get(page), "mcid": mcid,
                         "expected": role_of(owner), "actual": "missing"})

    def check_objr(owner, node):
        obj = node.get("/Obj")
        key = obj.get("/StructParent") if obj is not None else None
        if key is None:
            problems.append({"kind": "objr", "page": None, "mcid": None,
                             "expected": role_of(owner), "actual": "no-StructParent"})
            return
        actual = tables.get(int(key))
        if actual is None or not _same_object(actual, owner):
            problems.append({"kind": "objr", "page": None, "mcid": None,
                             "expected": role_of(owner), "actual": role_of(actual) if actual is not None else "missing"})

    def walk(node, owner, page):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, owner, page)
            return
        if isinstance(node, int):
            check_mcid(owner, page, int(node))
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        page = page_of(node, page)
        if "/MCID" in node:
            check_mcid(owner, page, int(node.MCID))
            return
        if str(node.get("/Type", "")) == "/OBJR":
            check_objr(owner, node)
            return
        if "/S" in node or str(node.get("/Type", "")) == "/StructElem":
            walk(node.get("/K", []), node, page)

    problems = []
    walk(root.get("/K", []), None, None)
    return problems


def parent_link_problems(pdf):
    """ISO 32000-1 §14.7.2 Table 323: /P is required and shall name the immediate parent (the StructTreeRoot
    for a top-level element). Walk /K and compare every /P with the element whose /K holds it; a missing /P
    is a problem too. This catches a Span whose /P says /LBody while its /K sits in a /NonStruct — the
    ParentTree check cannot see that."""
    st = pdf.Root.get("/StructTreeRoot")
    if st is None:
        return []
    problems = []

    def walk(node, parent):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, parent)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if str(node.get("/Type", "")) == "/StructElem" or "/S" in node:
            stamp = node.get("/P")
            expected = parent if parent is not None else st
            if stamp is None or stamp.objgen != expected.objgen:
                problems.append({"role": str(node.get("/S", "?")),
                                 "P": list(stamp.objgen) if stamp is not None else None,
                                 "parent": list(expected.objgen)})
        walk(node.get("/K", []), node)

    walk(st.get("/K", []), None)
    return problems


def check_parent_tree(pdf):
    problems = parent_tree_problems(pdf)
    links = parent_link_problems(pdf)
    return {"name": "parent-tree", "ok": not problems and not links,
            "detail": ("ParentTree and /P point at the direct parent for every MCID, OBJR and StructElem"
                       if not problems and not links else
                       "%d ParentTree mismatch(es) · %d /P link(s)" % (len(problems), len(links))),
            "data": {"count": len(problems) + len(links), "mismatches": problems[:20], "links": links[:20]}}


def annotation_sharing_problems(pdf):
    """ISO 32000-1 §12.5.2: an annotation dictionary shall be referenced from the /Annots array of only one
    page. /P must name that page — a stronger project rule (ISO Table 164 lists /P as optional). A shared object gives the tag tree one /Link whose /Pg is the first
    page; a reader walking pages 5..16 then cannot find the link in its own page — the structure says the
    control lives on page 4. veraPDF and the ParentTree check both pass on that shape, so it is its own
    check, not a clause of link-tagging.
    """
    refs, problems = {}, []
    for pi, page in enumerate(pdf.pages):
        for annot in page.obj.get("/Annots", []):
            if annot.objgen != (0, 0):
                refs.setdefault(annot.objgen, []).append(pi + 1)
            stamp = annot.get("/P")
            if stamp is None:
                problems.append({"kind": "no-P", "page": pi + 1, "annot": annot.objgen,
                                 "detail": 'annotation has no /P (project rule; ISO 32000-1 Table 164)'})
            elif not _same_object(stamp, page.obj):
                problems.append({"kind": "wrong-P", "page": pi + 1, "annot": annot.objgen,
                                 "detail": "/P names another page"})
    for key, pages in refs.items():
        if len(pages) > 1:
            problems.append({"kind": "shared", "pages": [pages[0], pages[-1]], "count": len(pages),
                             "annot": key,
                             "detail": "one annotation dictionary referenced from %d pages" % len(pages)})
    return problems


def check_annotation_sharing(pdf):
    problems = annotation_sharing_problems(pdf)
    shared = [row for row in problems if row["kind"] == "shared"]
    unowned = [row for row in problems if row["kind"] in ("no-P", "wrong-P")]
    detail = "every annotation belongs to one page and /P names it"
    if problems:
        detail = "%d shared annotation(s); %d without a correct /P" % (len(shared), len(unowned))
    return {"name": "annot-shared", "ok": not problems, "detail": detail,
            "data": {"count": len(problems), "shared": len(shared), "unowned": len(unowned),
                     "problems": problems[:20]}}


def header_artifact_findings(want, got, tagged, doubled=(), wrong_type=()):
    """Pure comparison for the header check: DOM header strings vs painted Header artifacts vs tagged text.

    `want` and `got` are page-ordered lists: the k-th `.running-cat` belongs to the k-th page that carries
    one, so a header painted on the wrong page fails even when the global multiset matches. Separated so the
    selftest can plant a missing header, an extra one, a wrong page, a wrong /Type and a leftover tagged copy
    without building a font-mapped PDF."""
    want, got = list(want), list(got)
    problems = []
    for page in doubled:
        problems.append("p%d: more than one Header artifact on one page" % page)
    for page in wrong_type:
        problems.append("p%d: Header artifact without /Type /Pagination" % page)
    missing, extra = Counter(want) - Counter(got), Counter(got) - Counter(want)
    if missing:
        problems.append("%d running header(s) not found as a Header artifact" % sum(missing.values()))
    if extra:
        problems.append("%d Header artifact(s) that no DOM .running-cat declares" % sum(extra.values()))
    if not missing and not extra and want != got:
        problems.append("header artifacts are on the wrong pages (same multiset, different page order)")
    for page, mcid, text in tagged:
        if text in want:
            problems.append("p%d mc%d still carries the running header as tagged content" % (page, mcid))
    return problems


def header_artifact_problems(pdf, markup):
    """The running header must be `/Artifact` with `/Type /Pagination /Subtype /Header` — not tagged content.

    The check reads the painted text back out of each Header artifact and compares the page-ordered sequence
    with the `.running-cat` strings of the DOM, so an artifact that carries the wrong words or sits on the
    wrong page fails, and a header left in the tag tree (or dropped entirely) fails as well. A Header
    artifact on a page with no `.running-cat` is extra by the same comparison. The "still tagged" scan is
    limited to page-edge MCIDs, the same rule the producer and the roles detector use: a body or TOC copy of
    a header string is legitimate tagged content and must not fail. The sequence comparison assumes the k-th
    `.running-cat` belongs to the k-th page that carries one; a uniform page shift is not distinguishable
    without a page mapping in the DOM (declared limit).
    """
    draw, spoken, texts, artifacts = read_pages(pdf)
    want = [" ".join(words(text)) for text in _furniture_texts(markup)]
    edge = page_text.edge_mcids(draw, spoken)
    got, doubled, wrong_type = [], [], []
    for page in sorted(artifacts):
        rows = artifacts[page]
        if len([row for row in rows if row[0] == "Header"]) > 1:
            doubled.append(page + 1)
        for subtype, kind, raw in rows:
            if subtype != "Header":
                continue
            logical, _why = logical_order.invert_verified(raw)
            got.append(" ".join(words(logical if logical is not None else raw)))
            if kind != "Pagination":
                wrong_type.append(page + 1)
    return header_artifact_findings(want, got, tagged_header_copies(texts, edge, want),
                                    doubled, wrong_type)


def tagged_header_copies(texts, edge, want):
    """Page-edge MCIDs whose decoded text is a DOM header string — the "still tagged" half of header-artifact,
    separated so a fixture can plant a copy behind untagged MCIDs without a font-mapped PDF."""
    tagged = []
    for page, per in texts.items():
        for mcid, raw in per.items():
            if mcid not in edge.get(page, ()):
                continue
            logical, _why = logical_order.invert_verified(raw)
            text = " ".join(words(logical if logical is not None else raw))
            if text in want:
                tagged.append((page + 1, mcid, text))
    return tagged


def check_header_artifact(pdf, markup):
    problems = header_artifact_problems(pdf, markup)
    dom = len(_furniture_texts(markup))
    return {"name": "header-artifact", "ok": not problems,
            "detail": ("%d running header(s): /Artifact /Pagination /Subtype /Header, none in the tree" % dom
                       if not problems else "; ".join(problems[:4])),
            "data": {"dom_headers": dom, "count": len(problems), "problems": problems[:20]}}


# ------------------------------------------------------------------ CLI
def evaluate(path, baseline=True):
    pdf = pikepdf.open(path)
    markup = rendered_markup()
    draw, spoken, texts, artifacts = read_pages(pdf)
    entry = document_baseline() if baseline else None
    at_baseline = entry.get("at_read", {}) if entry is not None else {}
    nc_baseline = entry.get("no_ctrl", {}) if entry is not None else {}
    return [check_at_read(pdf, markup, at_baseline), check_actualtext_exact(pdf, markup),
            check_no_ctrl(path, texts, pdf, nc_baseline),
            check_draw_order(pdf), check_roles(pdf, markup), check_block_granularity(pdf, markup),
            check_mark_position(path, markup), check_label_position(path, markup),
            check_parent_tree(pdf),
            check_annotation_sharing(pdf), check_header_artifact(pdf, markup)]


def write_baseline(pdf_path, results, destination=None):
    """Seat the measured at-read blocks and no-ctrl counts. Deliberate: run once, then review the file."""
    rows = {row["name"]: row for row in results}
    at = rows["at-read"]["data"]
    nc = rows["no-ctrl-in-word"]["data"]
    entry = {
        "document": os.path.basename(pdf_path),
        "at_read": {"blocks": at["blocks"], "sequence": at["sequence"], "controls": at["controls_count"],
                    "bad": at["bad"]},
        "no_ctrl": {"readers": {name: row["in_word"] for name, row in nc["readers"].items()},
                    "reader_versions": {name: row["version"] for name, row in nc["readers"].items()},
                    "at_read": nc["at_read"]},
    }
    path = destination or BASELINE_PATH
    data = _load_json(path)
    data[spec_name()] = entry
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
    print("baseline written: %s -> %s · at-read %d block(s), %d declared broken · no-ctrl %s"
          % (spec_name(), path, at["blocks"], len(at["bad"]),
             " ".join("%s %d" % (name, nc["readers"][name]["in_word"])
                      for name in REQUIRED_READERS if name in nc["readers"])))
    return 0


def main() -> int:
    global NS
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", nargs="?", default=None, help="built PDF (default: the spec's OUTPUT_PDF)")
    spec_loader.add_spec_flag(parser)
    parser.add_argument("--json")
    parser.add_argument("--write-baseline", nargs="?", const="", default=None,
                        help="seat this document's at-read blocks and no-ctrl counts (review afterwards)")
    args = parser.parse_args()
    NS = spec_loader.load(args.spec)
    args.pdf = args.pdf or spec_loader.default_pdf(NS)
    write = args.write_baseline is not None
    try:
        results = evaluate(args.pdf, baseline=not write)
    except Exception as exc:
        print("screen_reader: cannot judge %s: %s: %s" % (os.path.basename(args.pdf), type(exc).__name__, exc),
              file=sys.stderr)
        return 2
    if write:
        return write_baseline(args.pdf, results, args.write_baseline or None)
    for row in results:
        print(("PASS " if row["ok"] else "FAIL ") + row["name"] + " - " + row["detail"])
        for diff in row.get("data", {}).get("diffs", [])[:20]:
            print("   %-8s p%s mc%s dom=%r pdf=%r" % (diff["kind"], diff["page"], diff["mcid"],
                                                      " ".join(diff["dom"]), " ".join(diff["pdf"])))
        for block in row.get("data", {}).get("bad", [])[:20]:
            print("   block p%s mc%s: %s" % (block.get("page"), block.get("mcid"), block.get("why")))
    payload = json.dumps({"pdf": os.path.basename(args.pdf), "results": results}, ensure_ascii=False, indent=2)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            handle.write(payload + "\n")
    return 0 if all(row["ok"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
