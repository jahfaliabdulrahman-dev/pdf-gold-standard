"""The template's measured capacity. One number, one source, one place.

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

The earlier round of this branch carried 5, because that round split every bilingual value into two
visible lines and the owner rejected the shape. The restore puts the shape back, and the number with it.
"""
from __future__ import annotations

#: Nine one-line descriptions, measured — the same number `main` carried before this branch.
MAX_LINES = 9

#: Three-line descriptions reduce the page to five; named so a refusal can say which case it hit.
MAX_LINES_WRAPPED_DESCRIPTION = 5
