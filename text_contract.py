"""The text contract shared by the producer and the screen-reader gate.

`words()` decides what a word is; `dom_text()` decides what the accessible DOM says. Both are used to
generate `/ActualText` (postprocess) and to judge it (screen_reader); two copies would drift, and the gate
would pass a document the producer had made to a different definition.
"""
import html
import re
import unicodedata
from collections import Counter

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
