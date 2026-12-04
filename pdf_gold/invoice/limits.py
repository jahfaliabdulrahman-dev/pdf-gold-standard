"""The template's measured capacity. One number, one source, one place.

`MAX_LINES` is the largest number of lines the A4 page holds WITHOUT shrinking the type or squeezing the
leading — the assignment's rule: «لا تقليص للخط ولا ضغط للمسافات لإدخالها». A longer invoice is refused
with `TOO_LONG_V1`, never silently split across pages (multi-page is F2's work, named).

How it was measured (2026-12-04, Chrome for Testing 157.0.8103.78, the shipped template):

    python3 scripts/invoice_n_measure.py --samples <sdk>/Data/Samples

which renders the corpus format with 6, 7, 8, 9 and 10 lines, each in two shapes (a one-line description
and a three-line one) and counts the pages of the raw Chrome output. Measured: 9 lines → 1 page in both
shapes; 10 → 2 pages in both. N is the SMALLER of the two maxima, which here is the same number.
"""

#: 9 — measured, not chosen. See the command above.
MAX_LINES = 9
