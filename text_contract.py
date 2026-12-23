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

