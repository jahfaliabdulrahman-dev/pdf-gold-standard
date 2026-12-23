"""PDFium's two line-layout guesses that our text layer has to fit (core/fpdftext/cpdf_textpage.cpp, chromium/8149).

Neither is a rule of ISO 32000-1. The standard wants the space characters in the file (14.8.2.5) and ours are
there; PDFium skips a text object of no width, so it never reads a blank glyph and guesses each space from the
gap around it. It also builds a line by measuring every text object against the rightmost one it holds. We fit
glyph advances to those two guesses; we are not correcting a violation.

`units` are glyph advances from /W (thousandths of an em); `size` is the font size in page units, so
`units * size / 1000` is an advance on the page.
"""

#: a glyph further than this from another (in font sizes) is on another line of the page, not beside it
LINE_BAND = 0.6
#: a fitted width keeps the threshold this far under the gap: hmtx is in whole font units and PDFium in floats
SPACE_MARGIN = 0.98
#: a gap this wide (in font sizes) between two glyphs is a word space; letters of one word touch (`close_gaps`)
WORD_GAP = 0.12


def normalize_threshold(width: float) -> float:
    """`NormalizeThreshold(width, 400, 700, 800)`: the divisor grows with the width, so this is not monotonic."""
    if width < 400:
        return width / 2
    if width < 700:
        return width / 4
    if width < 800:
        return width / 5
    return width / 6


def space_threshold(left_units: float, left_size: float, right_units: float, right_size: float) -> float:
    """The gap PDFium must exceed to generate a space between two neighbouring text objects (ProcessInsertObject):
    the wider glyph's advance, normalized, at that glyph's size."""
    if left_units >= right_units:
        value = normalize_threshold(left_units) * left_size / 1000
    else:
        value = normalize_threshold(right_units) * right_size / 1000
    if 1.4879 < value < 1.4881 or 1.38999 < value < 1.39001:      # PDFium's own two special cases
        value *= 1.5
    return value


def reads_a_space(gap: float, left_units: float, left_size: float, right_units: float, right_size: float) -> bool:
    """`GenerateSpace` for two objects left to right: `gap` = the right one's origin minus the left one's end."""
    return gap > space_threshold(left_units, left_size, right_units, right_size)


def cuts_line(dy: float, rightmost_units: float, rightmost_size: float, units: float, size: float) -> bool:
    """`ProcessTextObject`: a text object this far above or below the line's rightmost one starts a new group."""
    return dy > max(rightmost_units * rightmost_size, units * size) / 1000 / 2


def widest_that_reads(gap_of, threshold_of, current: int, floor: float) -> int | None:
    """The largest whole width in [floor, current) whose threshold stays under its gap, or None.

    `gap_of(units)` and `threshold_of(units)` are the two sides of the comparison at that width: narrowing the
    left neighbour also widens the gap, narrowing the right one only lowers the threshold.
    """
    for units in range(int(current) - 1, max(int(floor), 1) - 1, -1):
        if threshold_of(units) <= gap_of(units) * SPACE_MARGIN:
            return units
    return None
