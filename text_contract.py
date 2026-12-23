"""The text contract shared by the producer and the screen-reader gate.

`words()` decides what a word is; `dom_text()` decides what the accessible DOM says. Both are used to
generate `/ActualText` (postprocess) and to judge it (screen_reader); two copies would drift, and the gate
would pass a document the producer had made to a different definition.
"""
import html
import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser

FURNITURE_CLASSES = ("running-cat", "foot")
# Roles that give a text run a substantive meaning (WTPDF 1.0 §8.5.2: an element carrying /ActualText must be,
# or be enclosed within, a semantically appropriate element). NonStruct/Div/Document alone are not enough.
TEXT_ROLES = {"/P", "/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/TD", "/TH", "/LI", "/LBody", "/Caption"}
ARABIC_MARKS = "\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed"
WORD_RUN = re.compile(r"[^\W_](?:[^\W_]|[%s])*" % ARABIC_MARKS, re.UNICODE)


def punctuation(ch: str) -> bool:
    """A character a reader pauses on and a replacement text must preserve: Unicode category P*.
    U+2014/U+2013 (Pd) and U+2026 (Po) are already in it."""
    return unicodedata.category(ch).startswith("P")


def punctuation_counts(text: str) -> "Counter":
    return Counter(ch for ch in unicodedata.normalize("NFC", text) if punctuation(ch))


def words(text: str) -> list[str]:
    """Word runs after NFC: letters, digits and their Arabic combining marks. A mark is part of the word;
    punctuation and controls are not words and do not enter the sequence (a formatting character inside a
    word is caught separately by `ctrl_chars.violations` on the raw text)."""
    return WORD_RUN.findall(unicodedata.normalize("NFC", text))


def characters(text: str) -> list[str]:
    """Every letter, digit and combining mark of `text`, after NFD — no word boundaries, so no order either.

    The structure tree holds a block's text in DRAWING order, where a mark can stand before its own letter.
    `words()` cannot start a word with a mark, so it dropped that mark and a sound item («مرّ», «كتابٌ») lost one
    character against its source: `no /Lbl built`, and the build stopped.
    """
    return [ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch)[0] in "LNM"]


def _strip_blocks(markup: str, classes) -> str:
    for name in classes:
        markup = re.sub(r'<div[^>]*class="[^"]*\b%s\b[^"]*"[^>]*>.*?</div>' % re.escape(name),
                        " ", markup, flags=re.S | re.I)
    return markup


def dom_text(markup: str, keep_furniture: bool = False) -> str:
    """The accessible text of the rendered markup, tags removed. No marks or controls are removed.
    `alt`/`aria-label` are inserted at their element's position because that is what a reader speaks for a
    figure; the structure tree's Figure /Alt is compared against the same words."""
    markup = re.sub(r"<!--.*?-->", " ", markup, flags=re.S)
    if not keep_furniture:
        markup = _strip_blocks(markup, FURNITURE_CLASSES)
    markup = re.sub(r"<(style|script|svg)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    markup = re.sub(r"<[^>]+>",
                    lambda tag: " " + " ".join(re.findall(r'\b(?:alt|aria-label)="([^"]*)"', tag.group(0))) + " ",
                    markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def is_number_label(text: str) -> bool:
    """«١», «2.» and «(٣)» number an item; a bullet or a letter does not.  Shared by the producer (which
    sets ListNumbering /Decimal) and the gate (which requires it)."""
    return "".join(words(text)).isdigit()


#: white space HTML collapses; U+00A0 is not one of them, which is why `&nbsp;` survives beside a drawing
_COLLAPSIBLE = " \t\r\n\f"
_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())


class _Node:
    def __init__(self, tag, attrs, parent, page):
        self.tag, self.attrs, self.parent, self.page, self.children = tag, attrs, parent, page, []

    def text(self):
        if self.tag in ("svg", "style", "script", "template"):
            return ""
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = self.here = _Node("#root", {}, None, 0)
        self.pages = 0
        self.drawings = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        page = self.here.page
        if tag == "div" and "page" in (attrs.get("class") or "").split():
            self.pages += 1
            page = self.pages
        node = _Node(tag, attrs, self.here, page)
        self.here.children.append(node)
        if tag == "svg":
            self.drawings.append(node)
        if tag not in _VOID:
            self.here = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.here = self.here.parent

    def handle_endtag(self, tag):
        node = self.here
        while node.parent is not None and node.tag != tag:
            node = node.parent
        if node.parent is not None:
            self.here = node.parent

    def handle_data(self, data):
        self.here.children.append(data)


def _is_blank(item) -> bool:
    """A collapsible space and nothing else: a text node, or an element that holds only that."""
    text = item if isinstance(item, str) else ("" if item.tag == "svg" else item.text())
    return bool(text) and not text.strip(_COLLAPSIBLE)


def _says_something(item) -> bool:
    return bool((item if isinstance(item, str) else item.text()).strip())


#: elements that sit inside a sentence: a drawing wrapped in them belongs to the block around them
_PHRASING = frozenset("a abbr b bdi bdo cite code em font i label mark q s small span strong sub sup time u".split())
#: blocks whose content is a sentence even when every word of it sits in an element
_TEXT_BLOCKS = frozenset("p li td th h1 h2 h3 h4 h5 h6 caption figcaption dd dt blockquote".split())


def _around(drawing) -> tuple[str, str, bool, bool]:
    """(text before, text after, the block has words of its own, is it a sentence) around the drawing, in
    document order."""
    node = drawing
    while node.parent.parent is not None and node.parent.tag in _PHRASING:
        node = node.parent
    block, parts, seen = node.parent, ([], []), [False]

    def walk(element):
        for child in element.children:
            if child is drawing:
                seen[0] = True
            elif isinstance(child, str):
                parts[seen[0]].append(child)
            elif child.tag not in ("svg", "style", "script", "template"):
                walk(child)

    walk(block)
    # its own words: written straight into the block, not held in an element (a `&nbsp;` counts)
    own = any(isinstance(c, str) and c.strip(_COLLAPSIBLE) for c in block.children)
    return "".join(parts[0]), "".join(parts[1]), own, own or block.tag in _TEXT_BLOCKS


def svg_spacing_problems(markup: str) -> list[str]:
    """Two ways a drawing inside a sentence breaks what a reader copies, each named with its page and words.

      a space alone beside `<svg>`  Chrome does not tag it, so it is not part of the text (ISO 32000-1 §14.8.2.5
                                    wants it there). Write `&nbsp;`. A `margin` would remove the space itself.
      `<svg role="img">` mid-sentence  Preview reorders the sentence around it and pastes U+FFFC. A drawing that
                                    repeats what the sentence says is decorative: `aria-hidden="true"`.

    "Inside a sentence" is judged from the block around the drawing (past <span>, <b> and the like). A lone space
    must sit between words of that block — written into it, not only held in elements: the box of a chip, or a list
    item laid out as one, paints none. `role="img"` takes a text block or a box with words of its own. White space
    at the start or end of an element is not painted; a space Chrome does paint outside every tag is refused after
    printing (`postprocess.refuse_untagged_spaces`), so this check refuses only what it can tell from the source.
    """
    tree = _Tree()
    tree.feed(markup)
    tree.close()
    out = []
    for drawing in tree.drawings:
        parent = drawing.parent
        siblings = parent.children
        at = next(i for i, child in enumerate(siblings) if child is drawing)
        before, after, own, sentence = _around(drawing)
        said = " ".join(parent.text().split())[:60]
        where = "الصفحة %d" % drawing.page if drawing.page else "خارج الصفحات"
        for step in (-1, 1):
            i = at + step
            if not (0 <= i < len(siblings)) or not _is_blank(siblings[i]):
                continue
            beyond = siblings[i + step] if 0 <= i + step < len(siblings) else None
            if own and beyond is not None:
                out.append("%s: مسافة منفردة بجانب <svg>، اكتب &nbsp; — «%s»" % (where, said))
                break
        hidden = drawing.attrs.get("aria-hidden") == "true"
        if drawing.attrs.get("role") == "img" and not hidden and sentence and before.strip() and after.strip():
            out.append("%s: <svg role=\"img\"> وسط جملة يقلبها في Preview، اكتب aria-hidden=\"true\" — «%s»"
                       % (where, said))
    return list(dict.fromkeys(out))


def list_item_blocks(markup: str) -> list[dict]:
    """Word runs of every list item in the source, in DOCUMENT order (the order the items open): its full
    run and — when the item declares its label with `data-list-label` — the label run and the remaining
    body run. A label belongs to the nearest item around it, so a nested item's number is part of the outer
    item's BODY, as it is in the tree.

    One definition for the producer (postprocess builds /Lbl and /LBody from it) and the gate
    (screen_reader compares the tree's list blocks against it). A list item is `<li>` or any element
    with role="listitem"; the label is the element carrying `data-list-label` inside it.
    """
    return _parse_list_items(markup)[0]


def label_declaration_problems(markup: str) -> list[str]:
    """Every `data-list-label` that can never become an /Lbl, named: on the item itself, outside any item,
    on an element with no words, or a second one in the same item."""
    return _parse_list_items(markup)[1]


def _parse_list_items(markup: str):
    class _ItemParser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack = []
            self.items = []
            self.opened = 0
            self.skip = 0
            self.problems = []

        def _declare(self, tag):
            owner = next((frame for frame in reversed(self.stack) if frame["item"]), None)
            if owner is None:
                self.problems.append("data-list-label on <%s> outside any list item" % tag)
            else:
                owner["declared"] += 1

        def _space(self):
            for frame in self.stack:
                if frame["item"]:
                    frame["text"].append(" ")
                    frame["body"].append(" ")

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            role = (attrs.get("role") or "").strip().lower()
            if tag == "li":                     # HTML: a new <li> closes the open one of the same list
                for frame in reversed(self.stack):
                    if frame["tag"] in ("ul", "ol", "menu", "template"):
                        break
                    if frame["tag"] == "li":
                        self.handle_endtag("li")
                        break
            if tag in ("style", "script", "svg"):
                self.skip += 1
            self._space()
            self.opened += 1
            item = tag == "li" or role == "listitem"
            label = "data-list-label" in attrs
            if label and item:
                self.problems.append("data-list-label on the list item <%s> itself, not on its number" % tag)
            elif label:
                self._declare(tag)
            self.stack.append({"tag": tag, "item": item, "label": label and not item, "text": [], "body": [],
                               "label_text": [], "order": self.opened, "declared": 0})

        def handle_startendtag(self, tag, attrs):
            if "data-list-label" in dict(attrs):
                self.problems.append("data-list-label on an empty <%s/>" % tag)
            self._space()

        def handle_endtag(self, tag):
            if tag in ("style", "script", "svg"):
                self.skip = max(0, self.skip - 1)
            self._space()
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index]["tag"] == tag:
                    closed = self.stack[index:]
                    del self.stack[index:]
                    for frame in reversed(closed):      # what was left open closes with it, innermost first
                        self.record(frame)
                    break

        def record(self, frame):
            if not frame["item"]:
                return
            label = tuple(words(" ".join(frame["label_text"])))
            if frame["declared"] and (frame["declared"] > 1 or not label):
                self.problems.append("list item «%s»: %d data-list-label element(s) giving %d label word(s)"
                                     % (" ".join(words(" ".join(frame["body"]))[:4]), frame["declared"], len(label)))
            self.items.append({"order": frame["order"], "words": tuple(words(" ".join(frame["text"]))),
                               "label": label, "body": tuple(words(" ".join(frame["body"]))),
                               "has_label": bool(label)})

        def handle_data(self, data):
            if self.skip:
                return
            for index, frame in enumerate(self.stack):
                if not frame["item"]:
                    continue
                frame["text"].append(data)
                inside_label = False
                for open_frame in self.stack[index + 1:]:
                    if open_frame["item"]:
                        break                       # a nested item's label is that item's, not this one's
                    if open_frame["label"]:
                        inside_label = True
                        break
                if inside_label:
                    frame["label_text"].append(data)
                else:
                    frame["body"].append(data)

    parser = _ItemParser()
    parser.feed(markup)
    parser.close()
    for frame in reversed(parser.stack):                 # an item the document never closed is still an item
        parser.record(frame)
    return sorted(parser.items, key=lambda item: item["order"]), parser.problems

