"""Structure and annotation repair that must move no ink: one annotation per page, the running header as
an artifact, and /ActualText for the blocks the painted text layer cannot place in the DOM.

These passes run inside `postprocess.apply` after the stage-5 features and before `pdfua`; they are split
from `postprocess.py` because they own a different question (the tag tree's shape) from metadata and
features, and because the file had crossed the project's size line when they lived in it.
"""
import os
import sys
import types
import unicodedata
from collections import Counter, defaultdict

import pikepdf

import page_text
import render_markup
import text_contract
from stream_ops import unparse_hex_text as _unparse_hex_text

_SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import ctrl_chars  # noqa: E402
import logical_order  # noqa: E402
import spec_loader  # noqa: E402

PROJ = os.path.dirname(os.path.abspath(__file__))


def _extend_end(text: str, end: int, need) -> int:
    i = end
    while need:
        j = i
        while j < len(text) and text[j].isspace():
            j += 1
        if j >= len(text) or need.get(text[j], 0) <= 0:
            break
        need[text[j]] -= 1
        if need[text[j]] <= 0:
            del need[text[j]]
        i = j + 1
    return i


def _extend_start(text: str, start: int, need) -> int:
    i = start
    while need:
        j = i - 1
        while j >= 0 and text[j].isspace():
            j -= 1
        if j < 0 or need.get(text[j], 0) <= 0:
            break
        need[text[j]] -= 1
        if need[text[j]] <= 0:
            del need[text[j]]
        i = j
    return i


def page_index(pdf) -> dict:
    """{page object objgen: zero-based page number} — the one index used by the tree walkers."""
    return {page.obj.objgen: i for i, page in enumerate(pdf.pages)}


def _parent_array(pdf, page):
    """The page's ParentTree array (StructParents key → [MCID] → structure element), or None.

    `/Nums` may sit at the root or under `/Kids` (large files keep intermediate nodes); both are read.
    """
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/ParentTree" not in st:
        return None
    sp = page.obj.get("/StructParents")
    if sp is None:
        return None

    def walk(node):
        if not isinstance(node, pikepdf.Dictionary):
            return None
        nums = node.get("/Nums")
        if nums is not None:
            for index in range(0, len(nums) - 1, 2):
                if int(nums[index]) == int(sp):
                    return nums[index + 1]
        for kid in node.get("/Kids", []):
            found = walk(kid)
            if found is not None:
                return found
        return None

    return walk(st.ParentTree)


def split_shared_annotations(pdf) -> int:
    """ISO 32000-1 §12.5.2 (Adobe PDF Reference 1.7 §8.4.1): an annotation dictionary shall be referenced
    from only ONE page's /Annots. `/P` naming that page is our stronger project rule — ISO Table 164 lists
    `/P` as optional.

    The sharing is ours, not Chrome's: the raw file Chrome prints has zero annotations; PyMuPDF's
    `save(garbage=3)` in `build.interactivize` deduplicates identical link dictionaries, so the two
    page-independent nav buttons become one object referenced by 13 pages (measured 2026-12-10:
    garbage=3 → 2 shared, garbage=2 → 0 shared, raw Chrome → 0 annots). A shared annotation gives the
    reader one /Link element for 13 pages, whose /Pg is page 4. Split the object per page before anything
    tags it; /P is stamped in `normalise`.
    """
    owners = defaultdict(list)
    for pi, page in enumerate(pdf.pages):
        for index, annot in enumerate(page.obj.get("/Annots", [])):
            if annot.objgen == (0, 0):
                continue                             # a direct dictionary cannot be shared: it lives in one array
            owners[annot.objgen].append((pi, index))

    clones = 0
    for key, refs in owners.items():
        if len(refs) < 2:
            continue
        for pi, index in refs[1:]:                       # the first page keeps the object
            page = pdf.pages[pi]
            original = page.obj["/Annots"][index]
            copy = pikepdf.Dictionary()
            for name, value in original.items():
                copy[name] = value
            page.obj["/Annots"][index] = pdf.make_indirect(copy)
            clones += 1
    return clones


def _detach_mcid(pdf, page_obj, mcid) -> bool:
    """Remove the structure leaf that paints (page, mcid); drop a /NonStruct left with no content.

    The running header sits as a bare integer under a /NonStruct element whose /Pg is the page (measured
    2026-12-10: owner `/S /NonStruct`, `/K 32`). Removing the integer and its empty wrapper is what takes
    the header out of the tag tree; the ParentTree slot is nulled by the caller.
    """
    page_key = page_obj.objgen

    def prune(node, page):
        if isinstance(node, pikepdf.Array):
            children, changed = [], False
            for child in node:
                new, child_changed = prune(child, page)
                changed = changed or child_changed
                if new is not None:
                    children.append(new)
            if not changed:
                return node, False
            return (pikepdf.Array(children) if children else None), True
        if isinstance(node, int):
            return (None, True) if page == page_key and int(node) == mcid else (node, False)
        if not isinstance(node, pikepdf.Dictionary):
            return node, False
        if "/Pg" in node:
            try:
                page = node["/Pg"].objgen
            except Exception:
                pass
        if "/MCID" in node and page == page_key:
            try:
                if int(node.MCID) == mcid:
                    if str(node.get("/S", "")) == "/NonStruct":
                        kids = node.get("/K")
                        if isinstance(kids, int) and int(kids) == mcid:
                            return None, True
                        if isinstance(kids, pikepdf.Array):
                            rest = [kid for kid in kids
                                    if not (isinstance(kid, int) and int(kid) == mcid)]
                            if not rest:
                                return None, True
                            node["/K"] = rest
                            del node["/MCID"]      # the header MCID leaves; the wrapper and its siblings stay
                            return node, True
                        if isinstance(kids, pikepdf.Dictionary) and str(kids.get("/Type", "")) == "/MCR" \
                                and int(kids.get("/MCID", -1)) == mcid:
                            return None, True
                        return node, True
                    # a semantic element carrying the header MCID keeps its identity and its other children;
                    # only the MCID leaves the reading order.
                    del node["/MCID"]
                    return node, True
            except Exception:
                pass
        if "/K" in node:
            new_k, changed = prune(node["/K"], page)
            if changed:
                if new_k is None:
                    # only an untyped grouping with nothing left is droppable; a semantic element with no
                    # content is a different decision, and this feature does not make it silently.
                    if str(node.get("/S", "")) == "/NonStruct" and "/Alt" not in node and "/ActualText" not in node:
                        return None, True
                    del node["/K"]
                else:
                    node["/K"] = new_k
                return node, True
        return node, False

    _new, changed = prune(pdf.Root.StructTreeRoot["/K"], None)
    return changed


def feature_header_artifact(pdf, spec=None) -> None:
    """Turn the running header into `/Artifact /Pagination /Subtype /Header`, out of the tag tree.

    Chrome tags `.running-cat` as ordinary marked content (10 MCIDs on the guide); the reader then speaks
    "القسم الأول · الجذور والهوية" as body text on every page, after the content it belongs to. The
    producer and the gate read the SAME rendered markup (`render_markup.rendered_markup` →
    `render_markup.furniture_texts`, tokenised by `text_contract.words`), and only an MCID at a page edge
    (first three / last two text MCIDs) is eligible — the same rule the gate's furniture detector uses, so
    a body or TOC copy of the same string cannot be converted by mistake. The pass rewrites the page's
    content stream with only the header BDC operands changed (the glyphs and their positions are untouched;
    `render_sha --same` is the proof).
    """
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    source = os.path.join(PROJ, getattr(NS, "SOURCE_HTML", ""))
    if not getattr(NS, "SOURCE_HTML", "") or not os.path.exists(source):
        return
    markup = render_markup.rendered_markup(NS, open(source, encoding="utf-8").read(), PROJ)
    headers = {" ".join(text_contract.words(text)) for text in render_markup.furniture_texts(markup)}
    if not headers:
        return
    draw, spoken, texts, _artifacts = page_text.read_pages(pdf)
    edges = page_text.edge_mcids(draw, spoken)
    converted = 0
    for pi, page in enumerate(pdf.pages):
        edge = edges.get(pi, set())
        targets = set()
        for mcid, raw in texts.get(pi, {}).items():
            if mcid not in edge:
                continue
            logical, _why = logical_order.invert_verified(raw)
            if logical is not None and " ".join(text_contract.words(logical)) in headers:
                targets.add(mcid)
        if not targets:
            continue
        out = []
        for operands, operator in pikepdf.parse_content_stream(page):
            if (str(operator) == "BDC" and len(operands) > 1 and "/MCID" in operands[1]
                    and int(operands[1]["/MCID"]) in targets):
                out.append(pikepdf.ContentStreamInstruction(
                    [pikepdf.Name("/Artifact"),
                     pikepdf.Dictionary(Type=pikepdf.Name("/Pagination"), Subtype=pikepdf.Name("/Header"))],
                    pikepdf.Operator("BDC")))
            else:
                out.append(pikepdf.ContentStreamInstruction(operands, pikepdf.Operator(str(operator))))
        page.Contents = pdf.make_stream(_unparse_hex_text(out))
        parent_array = _parent_array(pdf, page)
        for mcid in sorted(targets):
            _detach_mcid(pdf, page.obj, mcid)
            if parent_array is not None and mcid < len(parent_array):
                parent_array[mcid] = None
            converted += 1
    if converted:
        print(f"      header: {converted} running header MCID(s) converted to /Artifact /Pagination /Subtype /Header")


def _dom_text_and_words(NS):
    """The rendered markup, the accessible text the gate compares against, and their word spans (NFC)."""
    source = os.path.join(PROJ, getattr(NS, "SOURCE_HTML", ""))
    if not getattr(NS, "SOURCE_HTML", "") or not os.path.exists(source):
        return None, None, None
    markup = render_markup.rendered_markup(NS, open(source, encoding="utf-8").read(), PROJ)
    text = unicodedata.normalize("NFC", text_contract.dom_text(markup))
    spans = [match.span() for match in text_contract.WORD_RUN.finditer(text)]
    return text, text_contract.words(text), spans


def feature_actualtext(pdf, spec=None) -> None:
    """Wrap every at-read block that is not contiguous in the DOM in a `/Span /ActualText` holding the DOM
    window's own text.

    Chrome paints Arabic words in visual order and merges lines at element boundaries, so blocks decode as a
    rotation/merge of the source (measured 2026-12-10: 54 non-contiguous of 333, plus 12 that never
    round-trip and 14 whose only defect is a control inside a word; e.g. "حللت صفحة بعد صفحةصفحة"). The engines ignore structure /ActualText (STAGE2-DECISION §2), but at-read and a structure
    walker honour it — that is the declared scope of this fix. The window is chosen by a character-multiset
    match (letters, digits and marks only) from a monotonic cursor: a logical block takes the first window at
    or after the cursor (the ambiguity is resolved by reading position, not by a guess), while a block that
    does not round-trip is accepted only when its window is unique. A block with no window at/after the
    cursor is left as it is and stays visible in at-read.
    """
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    dom_text, dom_words, spans = _dom_text_and_words(NS)
    if not dom_words:
        return
    texts = page_text.read_pages(pdf)[2]
    page_of = page_index(pdf)
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/K" not in st:
        return

    # collect leaves in structure order: (page, mcid, node, owner)
    leaves = []

    def collect(node, page, owner):
        if isinstance(node, pikepdf.Array):
            for child in node:
                collect(child, page, owner)
            return
        if isinstance(node, int):
            leaves.append((page, int(node), node, owner))
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        if str(node.get("/Type", "")) == "/MCR":
            if "/MCID" in node:
                leaves.append((page, int(node.MCID), node, owner))
            return
        if "/MCID" in node and "/K" not in node:
            leaves.append((page, int(node.MCID), node, owner))
            return
        if "/K" in node:
            collect(node["/K"], page, node if "/S" in node or "/Type" in node else owner)

    collect(st["/K"], None, None)

    cursor = 0
    targets = {}
    for page, mcid, node, owner in leaves:
        if page is None:
            continue
        raw = texts.get(page, {}).get(mcid, "")
        if not raw.strip():
            continue
        logical, _why = logical_order.invert_verified(raw)
        # A block that does not round-trip is still a block: the character-multiset match is order-free, so
        # its visual text finds the same DOM window and the /ActualText carries the DOM's own reading.
        words = text_contract.words(logical) if logical else text_contract.words(raw)
        if not words:
            continue
        contiguous = any(dom_words[start:start + len(words)] == words
                         for start in range(0, len(dom_words) - len(words) + 1))
        # A block that does not round-trip never becomes an at-read unit (blocks_from_units drops it), and a
        # control inside a word is a failure of the unit's raw text even when its words are contiguous.
        # Both are fixed by the same /ActualText: the DOM text carries no U+2060.
        has_ctrl = bool(ctrl_chars.violations(raw, arabic_only=True))
        if contiguous and logical is not None and not has_ctrl:
            for start in range(cursor, len(dom_words) - len(words) + 1):
                if dom_words[start:start + len(words)] == words:
                    cursor = start + len(words)
                    break
            continue
        target = Counter("".join(words))
        # A block that does not round-trip has no logical reading to place at the cursor; its Latin/number
        # runs are searched from the top and accepted only when the window is unique. Everything else starts
        # at the cursor, so two blocks cannot claim the same DOM text.
        search_from = 0 if logical is None else cursor
        hits = []
        for start in range(search_from, len(dom_words)):
            for end in range(start + max(1, len(words) - 2), min(len(dom_words), start + len(words) + 10) + 1):
                if Counter("".join(dom_words[start:end])) == target:
                    hits.append((start, end))
            if hits and logical is not None:
                break
            if len(hits) > 1:
                break
        if not hits or (logical is None and len(hits) != 1):
            continue
        start, end = hits[0]
        # The word match fixes the words; punctuation belongs to the sentence and is part of the replacement
        # text (BPG §5.5.3: ActualText is the exact replacement). Extend over the closing punctuation after the
        # last word and the opening punctuation before the first, never across whitespace.
        char_start, char_end = spans[start][0], spans[end - 1][1]
        # Match the punctuation the Span actually paints, not a guessed class: take exactly the missing
        # marks from the DOM, across the spaces that separate a dash or an opener from its word. A mark the
        # DOM does not have stays missing and the gate's actualtext-exact check will say so.
        need = text_contract.punctuation_counts(raw) - text_contract.punctuation_counts(dom_text[char_start:char_end])
        char_end = _extend_end(dom_text, char_end, need)
        char_start = _extend_start(dom_text, char_start, need)
        actual = " ".join(dom_text[char_start:char_end].split())
        targets[(page, mcid)] = actual
        if end > cursor:
            cursor = end

    if not targets:
        return
    applied = 0

    def make_span(text, page, mcid, parent, child=None):
        """Outer /Span carries the /ActualText; a plain inner /Span owns the MCR.

        Acrobat's word extractor expands a structure /ActualText once per text-showing operator when the
        MCID's DIRECT structure owner carries it (measured 2026-12-10, guide pages 2 and 10: an 11-character
        sentinel came back 341 times for 365 show operators, and the real text came back reversed and
        duplicated — 298/1226 words against 76/232 after the override moved one level up). Acrobat reads a
        plain direct owner once, while at-read still sees the ancestor's /ActualText and the ParentTree names
        the direct owner. Both constructions name a /Span as the MCID's owner; only the override moves off
        the extraction link.
        """
        mcr = child if child is not None else pikepdf.Dictionary(
            Type=pikepdf.Name("/MCR"), Pg=pdf.pages[page].obj, MCID=int(mcid))
        inner = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=pdf.pages[page].obj, K=mcr))
        span = pikepdf.Dictionary(
            Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=pdf.pages[page].obj,
            ActualText=pikepdf.String(text), K=inner)
        if parent is not None:
            span["/P"] = parent
        span = pdf.make_indirect(span)
        inner["/P"] = span
        return span

    def make_paragraph(parent, page, child):
        paragraph = pikepdf.Dictionary(
            Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/P"), Pg=pdf.pages[page].obj, K=child)
        if parent is not None:
            paragraph["/P"] = parent
        return pdf.make_indirect(paragraph)

    def semantic_of(node):
        if not isinstance(node, pikepdf.Dictionary):
            return None
        return node if str(node.get("/S", "")) in text_contract.TEXT_ROLES else None

    def wrap(node, page, owner, semantic=None, parent=None):
        nonlocal applied
        if isinstance(node, pikepdf.Array):
            for index, child in enumerate(node):
                node[index] = wrap(child, page, owner, semantic, parent)
            return node
        if isinstance(node, int):
            key = (page, int(node))
            if key not in targets:
                return node
            # A bare MCID inherits its parent's role. Only a semantic parent may become the Span's /P; under a
            # /NonStruct with no semantic ancestor the block stays unwrapped and visible in at-read rather than
            # shipping an /ActualText no reader can attribute (WTPDF 1.0 §8.5.2).
            applied += 1
            # With a semantic ancestor anywhere, the actual parent is the only correct /P (Table 323); the
            # "enclosed within" reading covers the roleless wrapper. With no semantic ancestor at all, a /P
            # fallback is the least-invented container (WTPDF 1.0 §8.5.2) and takes the int's place.
            if semantic is not None:
                return make_span(targets[key], page, key[1], parent)
            span = make_span(targets[key], page, key[1], None)
            paragraph = make_paragraph(parent if parent is not None else owner, page, span)
            span["/P"] = paragraph
            return paragraph
        if not isinstance(node, pikepdf.Dictionary):
            return node
        if "/Pg" in node:
            try:
                page = page_of.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        own_semantic = semantic_of(node)
        if own_semantic is not None:
            semantic = own_semantic
        # A /NonStruct that is the sole container of one painted MCID adds no meaning; move the Span up to the
        # nearest semantic ancestor instead of parenting it to the roleless wrapper.
        if (str(node.get("/S", "")) == "/NonStruct" and isinstance(node.get("/K"), int)
                and semantic is not None):
            key = (page, int(node["/K"]))
            if key in targets:
                applied += 1
                return make_span(targets[key], page, key[1], parent if parent is not None else semantic)
        if str(node.get("/Type", "")) == "/MCR" and "/MCID" in node:
            key = (page, int(node.MCID))
            if key not in targets:
                return node
            applied += 1
            if semantic is not None:
                return make_span(targets[key], page, key[1], parent, child=node)
            span = make_span(targets[key], page, key[1], None, child=node)
            paragraph = make_paragraph(parent if parent is not None else owner, page, span)
            span["/P"] = paragraph
            return paragraph
        if "/MCID" in node and "/K" in node:
            node["/K"] = wrap(node["/K"], page, node, own_semantic or semantic, node)
            return node
        if "/MCID" in node:
            key = (page, int(node.MCID))
            if key in targets and "/K" not in node:
                mcr = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"),
                                         Pg=node.get("/Pg", pdf.pages[page].obj), MCID=int(node.MCID))
                del node["/MCID"]
                applied += 1
                if own_semantic is not None:
                    node["/K"] = make_span(targets[key], page, key[1], node, child=mcr)
                else:
                    # A roleless element cannot parent /ActualText; a /P inside it can.
                    span = make_span(targets[key], page, key[1], None, child=mcr)
                    paragraph = make_paragraph(node, page, span)
                    span["/P"] = paragraph
                    node["/K"] = paragraph
            return node
        if "/K" in node:
            node["/K"] = wrap(node["/K"], page, node, semantic, node)
        return node

    st["/K"] = wrap(st["/K"], None, None, None, st)

    def lift(node, semantic=None, parent=None):
        """Move /ActualText Spans out of roleless containers: a /NonStruct whose subtree is nothing but such
        Spans adds no meaning, so the Spans take its place under the nearest semantic ancestor and /P follows.
        A container with any other content is left alone; its Spans stay visible as the gate's roles count."""
        if isinstance(node, pikepdf.Array):
            out = []
            for child in node:
                lifted = lift(child, semantic, parent)
                out.extend(lifted if isinstance(lifted, list) else [lifted])
            return out
        if not isinstance(node, pikepdf.Dictionary):
            return node
        if str(node.get("/S", "")) in text_contract.TEXT_ROLES:
            semantic = node
        if str(node.get("/S", "")) == "/NonStruct" and "/K" in node:
            kids = lift(node["/K"], semantic, node)
            kids = kids if isinstance(kids, list) else [kids]
            if kids and semantic is not None and all(
                    isinstance(kid, pikepdf.Dictionary) and "/ActualText" in kid
                    and str(kid.get("/S", "")) == "/Span" for kid in kids):
                for kid in kids:
                    if parent is not None:
                        kid["/P"] = parent
                return kids
        if "/K" in node:
            node["/K"] = lift(node["/K"], semantic, node)
        return node

    st["/K"] = lift(st["/K"], None, st)

    # The ParentTree entry must name the MCID's DIRECT structure owner (§14.7.4.4). With the override on the
    # outer Span and a plain inner Span owning the MCR, that owner is the inner Span; the plain Span is also
    # the correct owner for any direct span that is already in the tree.
    def fix_parent_tree(node, page):
        if isinstance(node, pikepdf.Dictionary):
            if "/Pg" in node:
                try:
                    page = page_of.get(node["/Pg"].objgen, page)
                except Exception:
                    pass
            if str(node.get("/S", "")) == "/Span" and isinstance(node.get("/K"), pikepdf.Dictionary):
                mcr = node["/K"]
                if "/MCID" in mcr and page is not None:
                    arr = _parent_array(pdf, pdf.pages[page])
                    if arr is not None and int(mcr.MCID) < len(arr):
                        arr[int(mcr.MCID)] = node
            if "/K" in node:
                fix_parent_tree(node["/K"], page)
        elif isinstance(node, pikepdf.Array):
            for child in node:
                fix_parent_tree(child, page)

    fix_parent_tree(st["/K"], None)
    skipped = len(targets) - applied
    print(f"      actualtext: {applied} block(s) wrapped in /Span /ActualText"
          + (f" · {skipped} target(s) had another /K and were left alone" if skipped else ""))


def enclosing_list(node):
    """The nearest /L above a structure element, through wrappers (Chrome builds /L → /Div → /LI for a
    role="group" inside a role="list"); None when there is none."""
    for _depth in range(64):
        node = node.get("/P")
        if node is None:
            return None
        if str(node.get("/S", "")) == "/L":
            return node
    return None


def _structure_text(node, page, texts, index_of):
    """All text under a structure node in tree order (a /ActualText value replaces its subtree)."""
    out = []

    def collect(current, current_page):
        if isinstance(current, pikepdf.Array):
            for child in current:
                collect(child, current_page)
            return
        if isinstance(current, int):
            text = texts.get(current_page, {}).get(int(current), "")
            if text.strip():
                out.append(text)
            return
        if not isinstance(current, pikepdf.Dictionary):
            return
        if "/Pg" in current:
            try:
                current_page = index_of.get(current["/Pg"].objgen, current_page)
            except Exception:
                pass
        if "/ActualText" in current:
            out.append(str(current["/ActualText"]))
            return
        if "/MCID" in current:
            text = texts.get(current_page, {}).get(int(current["/MCID"]), "")
            if text.strip():
                out.append(text)
        if "/K" in current:
            collect(current["/K"], current_page)

    collect(node, page)
    return " ".join(" ".join(out).split())


def _char_signature(text, text_contract):
    """Order-free identity of a block: the multiset of its letters, digits and combining marks. Two blocks with
    the same characters read the same however the reader orders them."""
    return tuple(sorted(Counter(text_contract.characters(text)).items()))


def _declared_list_items(NS, text_contract, render_markup):
    """The source's list items in document order — [] when the document declares no label (`data-list-label`).

    Chrome has no mechanism to emit /Lbl or /LBody from ARIA list items (it marks only native list
    markers; Chromium issue 389991132), so the producer builds them in this stage. The n-th item of the
    source is the n-th /LI of the tree; its letters are checked as well (order-free: the reader's word order
    is what the gate compares separately), so two items with the same letters are still two.
    """
    source = os.path.join(PROJ, getattr(NS, "SOURCE_HTML", ""))
    if not getattr(NS, "SOURCE_HTML", "") or not os.path.exists(source):
        return []
    markup = render_markup.rendered_markup(NS, open(source, encoding="utf-8").read(), PROJ)
    problems = text_contract.label_declaration_problems(markup)
    if problems:
        raise SystemExit("postprocess: declared list label(s) not built:\n  " + "\n  ".join(problems[:8]))
    items = text_contract.list_item_blocks(markup)
    return items if any(item["has_label"] for item in items) else []


def _label_failures(declared, seen, built):
    """What keeps a declared label from being built — each named; empty when every one of them was."""
    if not declared:
        return []
    out = []
    if seen != len(declared):
        out.append("the tree has %d list item(s), the source %d: labels are matched by order" % (seen, len(declared)))
    out += ["list item %d, label «%s», «%s»: no /Lbl built" % (index + 1, " ".join(item["label"]),
                                                             " ".join(item["body"][:4]))
            for index, item in enumerate(declared) if item["has_label"] and index not in built]
    return out


def feature_structure_semantics(pdf, spec=None) -> None:
    """Fill the semantics Chrome's role mapping leaves implicit: /TH needs /Scope, /LI needs /LBody.

    Measured on the role=table/list build: 4/4 TH had no /Scope and 53/53 LI had no /LBody, and veraPDF
    UA-1 reported 7.2-20. The text and the drawing are untouched; only the structure tree changes.

    A list item whose source declares a label (`data-list-label`, read from the rendered markup) gets
    /Lbl for the label block and /LBody for the rest, and its /L carries ListNumbering /Decimal instead
    of the /Disc Chrome writes for every role=list. A declared label that cannot be built stops the build,
    by name: a list silently left without its number is the defect this stage exists to prevent.
    """
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/K" not in st:
        return
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    declared = _declared_list_items(NS, text_contract, render_markup)
    seen, built = 0, set()                  # /LI in tree order; the declared indexes that got their /Lbl
    texts = page_text.read_pages(pdf)[2]
    index_of = page_index(pdf)
    pages = list(pdf.pages)

    def page_for(node, current=None):
        if isinstance(node, pikepdf.Dictionary) and "/Pg" in node:
            try:
                return index_of.get(node["/Pg"].objgen, current)
            except Exception:
                return current
        return current

    def mark_decimal(parent):
        """The labelled list is numbered: set ListNumbering /Decimal on its /L (owner /List)."""
        attrs = parent.get("/A")
        entries = list(attrs) if isinstance(attrs, pikepdf.Array) else ([attrs] if attrs is not None else [])
        for entry in entries:
            if isinstance(entry, pikepdf.Dictionary) and str(entry.get("/O", "")) == "/List":
                entry["/ListNumbering"] = pikepdf.Name("/Decimal")
                parent["/A"] = pikepdf.Array(entries)
                return
        entries.append(pikepdf.Dictionary(O=pikepdf.Name("/List"), ListNumbering=pikepdf.Name("/Decimal")))
        parent["/A"] = pikepdf.Array(entries)

    def walk(node, page=None, parent=None):
        nonlocal seen
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, parent)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        page = page_for(node, page)
        role = str(node.get("/S")) if "/S" in node else None
        if role == "/TH" and "/Scope" not in node:
            node["/Scope"] = pikepdf.Name("/Column")
        if role == "/LI":
            index, seen = seen, seen + 1
            item = declared[index] if index < len(declared) and declared[index]["has_label"] else None
            if item is not None and (_char_signature(_structure_text(node, page, texts, index_of), text_contract)
                                     != _char_signature(" ".join(item["words"]), text_contract)):
                item = None                          # not the item the source has here: reported below
            kids = node.get("/K", [])
            kids = list(kids) if isinstance(kids, pikepdf.Array) else [kids]
            if item is not None and any(
                    isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) == "/Lbl"
                    and tuple(text_contract.words(_structure_text(kid, page, texts, index_of))) == item["label"]
                    for kid in kids):
                built.add(index)
            if not any(isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) == "/LBody" for kid in kids):
                label = next((kid for kid in kids
                              if isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) == "/Lbl"), None)
                label_source = None
                if label is None and item is not None and kids:
                    if tuple(text_contract.words(_structure_text(kids[0], page, texts, index_of))) == item["label"]:
                        built.add(index)
                        label = pdf.make_indirect(pikepdf.Dictionary(
                            Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Lbl"), P=node))
                        if page is not None and page < len(pages):
                            label["/Pg"] = pages[page].obj
                        label["/K"] = kids[0]
                        label_source = kids[0]
                        if isinstance(kids[0], pikepdf.Dictionary):
                            kids[0]["/P"] = label
                        listing = enclosing_list(node)
                        if listing is not None and text_contract.is_number_label(" ".join(item["label"])):
                            mark_decimal(listing)
                moved = [kid for kid in kids if kid is not label and kid is not label_source]
                body = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"),
                                                             S=pikepdf.Name("/LBody"), P=node))
                if page is not None and page < len(pages):
                    body["/Pg"] = pages[page].obj
                body["/K"] = moved[0] if len(moved) == 1 else pikepdf.Array(moved)
                for child in moved:
                    if (isinstance(child, pikepdf.Dictionary)
                            and (str(child.get("/Type", "")) == "/StructElem" or "/S" in child)):
                        child["/P"] = body
                node["/K"] = pikepdf.Array([label, body]) if label is not None else body
                mcids = []
                # Only the MCIDs whose DIRECT parent is the new LBody move with it. A nested struct element
                # (/NonStruct, /Figure) keeps its own children: recursing into it corrupted 182 entries.
                body_kids = body.get("/K", [])
                body_kids = list(body_kids) if isinstance(body_kids, pikepdf.Array) else [body_kids]
                for kid in body_kids:
                    if isinstance(kid, int):
                        mcids.append((page, int(kid)))
                    elif isinstance(kid, pikepdf.Dictionary) and "/MCID" in kid:
                        mcids.append((page_for(kid, page), int(kid.MCID)))
                for mcid_page, mcid in mcids:
                    if mcid_page is None or mcid_page >= len(pages):
                        continue
                    parent_array = _parent_array(pdf, pages[mcid_page])
                    if parent_array is not None and mcid < len(parent_array):
                        parent_array[mcid] = body
                # A bare MCID that became the /Lbl's direct child needs its ParentTree entry updated too.
                if label is not None:
                    label_kids = label.get("/K", [])
                    label_kids = list(label_kids) if isinstance(label_kids, pikepdf.Array) else [label_kids]
                    for kid in label_kids:
                        if isinstance(kid, int):
                            if page is not None and page < len(pages):
                                parent_array = _parent_array(pdf, pages[page])
                                if parent_array is not None and int(kid) < len(parent_array):
                                    parent_array[int(kid)] = label
                        elif isinstance(kid, pikepdf.Dictionary) and "/MCID" in kid:
                            mcid_page = page_for(kid, page)
                            if mcid_page is not None and mcid_page < len(pages):
                                parent_array = _parent_array(pdf, pages[mcid_page])
                                if parent_array is not None and int(kid.MCID) < len(parent_array):
                                    parent_array[int(kid.MCID)] = label
        if "/K" in node:
            walk(node["/K"], page, node)

    walk(st["/K"])
    failures = _label_failures(declared, seen, built)
    if failures:
        raise SystemExit("postprocess: declared list label(s) not built:\n  " + "\n  ".join(failures[:8]))
