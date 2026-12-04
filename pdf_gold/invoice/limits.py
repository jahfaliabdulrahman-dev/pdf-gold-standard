"""The template's measured capacity. One number, one source, one place.

`MAX_LINES` is the largest number of lines the A4 page holds WITHOUT shrinking the type or squeezing the
leading — the assignment's rule: «لا تقليص للخط ولا ضغط للمسافات لإدخالها». A longer invoice is refused
with `TOO_LONG_V1`, never silently split across pages (multi-page is F2's work, named).

How it was measured (2026-12-04, Chrome for Testing 157.0.8103.78, the shipped template):

    python3 scripts/invoice_n_measure.py

which renders the corpus format with 1, 2, … lines, each in two shapes (a one-line description and a
three-line one), and counts the pages of the raw Chrome output. Measured: 5 lines → 1 page in both
shapes; 6 → 2 pages in both. N is the SMALLER of the two maxima, which here is the same number.

WHY 9 BECAME 5 (owner decision, 4 December): the page now prints ONE DIRECTION PER VISIBLE LINE, so a
bilingual item description is two visual lines (`خدمة استشارية |` then `Consulting service`) instead of
one mixed line. A bilingual row therefore takes twice the height, and the page holds five of them. The
owner chose fidelity over capacity: the copy comes out right, and an invoice longer than five bilingual
lines is refused by name rather than printed for a reader to scramble. A monolingual description still
fits more, but the limit is one number and it is the measured worst case.
"""

#: 5 — measured, not chosen. See the command above and the owner decision of 2026-12-04.
MAX_LINES = 5
