"""The template's measured capacity. One number per shape, one source, one place.

`MAX_LINES` is the largest number of lines the A4 page holds WITHOUT shrinking the type or squeezing the
leading — the assignment's rule: «لا تقليص للخط ولا ضغط للمسافات لإدخالها». A longer invoice is refused
with `TOO_LONG_V1`, and a document that still overflows is refused by the page gate in `render.build`,
never silently split across pages (multi-page is F2's work, named).

How it was measured (2026-12-04, Chrome for Testing 157.0.8103.78, the shipped template):

    python3 scripts/invoice_n_measure.py

which renders the corpus format with 1, 2, … 14 lines, each in two shapes, and counts the pages of the
raw Chrome output. Measured on the RESTORED one-line template:

  · one-line descriptions: 9 lines fit one page; 10 do not.
  · three-line descriptions: 5 fit; 6 do not.

`MAX_LINES = 9` is therefore the nominal limit, and the second number is a REAL limit, not a footnote: a
document of nine lines whose description wraps to three lines would print a second page while the
arithmetic said it fits. `render.build` counts the pages of the document it just produced and refuses
`TOO_LONG_V1` — the count on the paper outranks the count in the model.

THE NOTE TEMPLATE IS A DIFFERENT PAPER. A credit or debit note prints two more key/value rows (the
billing reference and the reason, `BT-25` and `KSA-10`), so its capacity is measured separately:

    python3 scripts/invoice_n_measure.py --note standard-credit-note

and recorded as `MAX_LINES_NOTE` with the command that produced it. One number for both shapes would be
a claim about the paper that the paper does not make.
"""
from __future__ import annotations

#: Nine one-line descriptions, measured — the same number `main` carried before this branch.
MAX_LINES: int = 9

#: Three-line descriptions reduce the page to five; named so a refusal can say which case it hit.
MAX_LINES_WRAPPED_DESCRIPTION: int = 5

#: The note template's nominal capacity, measured by `scripts/invoice_n_measure.py --note …`
#: (measured 2026-12-06 on the note template: 7 one-line descriptions fit, 8 do not).
MAX_LINES_NOTE: int = 7

#: Three-line descriptions on the note template.
MAX_LINES_NOTE_WRAPPED_DESCRIPTION: int = 4  # three-line descriptions: 4 fit, 5 do not


#: The two numbers the page gate needs, keyed by document kind and stored TOGETHER: a new kind is a new
#: row here, not a third `if kind == …` in the caller, and a kind with no row is an import-time KeyError
#: rather than a silent 9 on a page that holds 7.
CAPACITY: dict[str, tuple[int, int]] = {
    "invoice": (MAX_LINES, MAX_LINES_WRAPPED_DESCRIPTION),
    "credit": (MAX_LINES_NOTE, MAX_LINES_NOTE_WRAPPED_DESCRIPTION),
    "debit": (MAX_LINES_NOTE, MAX_LINES_NOTE_WRAPPED_DESCRIPTION),
}


def page_capacity(kind: str) -> int:
    """How many one-line rows the page holds for this document kind — the number the refusal quotes."""
    return CAPACITY[kind][0]


def wrapped_capacity(kind: str) -> int:
    """The same page holding three-line descriptions."""
    return CAPACITY[kind][1]
