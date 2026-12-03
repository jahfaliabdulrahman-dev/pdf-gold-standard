"""The one place a table cell is written — shared by the conformance adapter and the invoice template.

`<td></td>` is not a cell: Chrome drops an empty cell from the structure tree (measured: a table's rows
became 3,2,2 and veraPDF UA-1 failed 7.2-43 "rows span different number of columns"). U+00A0 is whitespace
to `metrics.N`, so it adds no word while the grader still sees three cells.

This lived in `html.py`. The invoice template needs the same rule, and a second copy would drift: one of them
would eventually keep a cell the other drops. It lives INSIDE the shipped `conformance` package — a copy at
the repository root would import in a checkout and fail with ModuleNotFoundError in an installed wheel
(measured: `checker-bare` red on the first push of this branch).
"""

import html as htmllib
import re
import unicodedata

_AMOUNT = r"[0-9\u0660-\u0669\u06f0-\u06f9][0-9\u0660-\u0669\u06f0-\u06f9,./%\u066b\u066c]*"
_SIGNED = re.compile(r"(?<![^\s(])([-\u2212]\s?" + _AMOUNT + r")")
# Only a NEGATIVE amount is isolated: a positive number already reads left-to-right (UAX#9 gives digits
# EN direction), so isolating it changes a case that was never broken — measured on `dig-phone`, whose `+966`
# lost word_f1 1.0 -> 0.875 the moment it was wrapped.
CELL_AMOUNT = re.compile(r"^\s*[-\u2212]\s?" + _AMOUNT + r"\s*$|^\s*" + _AMOUNT + r"\s*$")


def esc(text: str) -> str:
    return htmllib.escape(text, quote=False)


def ltr(inner: str) -> str:
    """One isolated LTR run (`bdi` + `unicode-bidi:isolate`)."""
    return f'<bdi dir="ltr" style="unicode-bidi:isolate">{inner}</bdi>'


def no_substance(text: str) -> bool:
    """True when every character is whitespace, a format control, or a control char (nothing a reader shows)."""
    return all(unicodedata.category(ch) in ("Zs", "Zl", "Zp", "Cf", "Cc") for ch in text)


def inline(text: str) -> str:
    """Escape a paragraph's text, isolating any signed amount inside it."""
    out, last = [], 0
    for match in _SIGNED.finditer(text):
        out.append(esc(text[last:match.start()]))
        out.append(ltr(esc(match.group(1))))
        last = match.end()
    out.append(esc(text[last:]))
    return "".join(out)


def cell(text: str) -> str:
    """A table cell: an empty one keeps its cell with ONE non-breaking space."""
    if no_substance(text):
        return "&#160;"
    if CELL_AMOUNT.match(text) and re.match(r"^\s*[-\u2212]", text):
        return ltr(esc(text.strip()))
    return inline(text)
