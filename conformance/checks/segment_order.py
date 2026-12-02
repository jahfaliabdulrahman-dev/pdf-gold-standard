"""Segment order — judged by where the glyphs are on the page, never by how many readers agree.

WHY THE VOTE WAS REMOVED (measured 2026-11-29, owner's real invoice)
PDFium returns the correct word order of the owner's Qoyod invoice («فاتورة مبيعات»), and mupdf and pdf.js
return the order the file stores («مبيعات فاتورة»). A majority of readers therefore called the CORRECT
reader the outlier and accused it of five lines. That is the defect PR-6 removed from `visual-order`: a vote
on a property of the reader rewards whoever copies the producer's stored order, and the verdict moves when
only the jury changes. The judge that cannot be outvoted is the page itself: where each glyph sits.

THE RULE (declared before it was measured; not re-interpreted after the numbers)
  · ONE reference, from pdfminer.six character boxes (`LTChar`: x0, x1, y0, y1, size, upright). Its TEXT order
    is irrelevant — on Arabic it is letter-reversed — because only the POSITIONS are read here.
  · A LINE is a band of glyphs whose vertical spans overlap by at least `LINE_OVERLAP` of the shorter one.
    The band is built here, not taken from pdfminer's own box grouping: on wkhtmltopdf/Qt output pdfminer
    emits one box per WORD (measured: 84 boxes for 84 words on the owner's invoice), so its grouping cannot
    be the line unit.
  · A band is cut into SEGMENTS at a horizontal gap wider than `COLUMN_GAP` em (a gutter must not become one
    line: merging two columns would invent an order and accuse a correct reader), and a segment into WORDS
    at a gap wider than `WORD_GAP` em, or where a whitespace glyph is drawn. Rotated glyphs are excluded.
  · A GAP IS NOT ALWAYS A WORD BOUNDARY (PR-9). Two rules, declared before each was measured:
    (a) A FORMAT GLYPH IS TRANSPARENT. A glyph whose whole text is Unicode category `Cf` (U+200B — what our own
    text layer writes for every drawn mark — U+200C/D, U+200E/F, U+2060, U+061C) opens no group, closes none,
    and NEVER moves the anchor: the gap is measured from the right edge of the LAST LETTER (`_edge`), never from
    a zero-width box. Measured cause: in the report the boxes of «حروفًا» read ح(436.46) ر(432.95)
    و(427.95) U+200B(424.11, zero width) ف(422.99) ً(422.77) ا(420.03) — «و» and «ف» touch (427.95 vs 427.95,
    gap 0), but the gap was read from the zero-width box's x1: 3.84 pt, past `WORD_GAP`. The word reached the
    reference as «حرو» and two true pdf.js positions went silent. Measured after (a), on the report alone:
    segments 192 -> 195, words 1064 -> 1090, and the 26 words that changed are all fragments becoming whole
    («حرو→حروفا»، «تغي→تغير»، «موض→موضعا») — not one pair glued.
    (b) A TANWEEN TAIL is a fragment: a group with NO drawn space before it whose text, marks and tatweel
    removed, is EMPTY or exactly «ا» — the alef that carries the fatHatayn (ً) — and which carries a mark. It
    joins its RIGHT neighbour (in RTL a word's tail lies to its left), failing that its left one, and the join
    is kept only when the joined text tokenises to exactly ONE word. Kept on measurement, not on intent: (b)
    survives only while it turns at least one otherwise-unjudged line into a judged one with zero positions
    dropped (SPEC carries both runs); a rule that no longer earns its line is removed with its tests.
    A first version called ANY mark-bearing unreadable group a fragment and merged it. Measured, it DROPPED
    THREE TRUE POSITIONS (owner-25 and owner-26 for pdfium, calibration-51 for pdfkit) — that is why it was
    rejected. An earlier note here claimed it was rejected for falling coverage; that was a misreading of a
    baseline measured without pdf.js, corrected in the PR-9 artifact, and the drop is the reason that stands.
    A fragment without a mark, a short word («في», «من») or a vocalised letter is never joined: the tokenizer
    drops words under three letters on BOTH sides, so they never enter a comparison.
  · A word's text is its glyphs in DESCENDING x order (right to left), concatenated and normalised through
    `lexical.tokens` — the checker's one tokenisation. A glyph run that does not tokenise to exactly one
    Arabic run is not a reference word.
  · A SEGMENT is the longest run of >= 2 Arabic words that are consecutive right-to-left. A LATIN word ends
    the run (in an LTR paragraph two Arabic runs are laid out in logical order, so ordering them as one run
    would read them backwards); digits and punctuation are transparent, because UAX #9 keeps the Arabic
    words' order across them (W2/N1) — measured: making digits a boundary cost five real pdf.js positions on
    the report's own footer.
  · The REFERENCE ORDER of a segment is its words by DESCENDING x0. Why that is the logical order and not a
    convention: UAX #9 §3.4 rule L2 reverses every contiguous run at or above each level from the highest down
    to the lowest odd level, and a run of Arabic is ALWAYS resolved at an odd level ("Right-to-left text will
    always end up with an odd level"; an even level is reachable only under an explicit LRO override, X6), so
    the run is DISPLAYED as the exact reverse of the order it is stored in. Reading it right-to-left on the
    page therefore recovers the stored (logical) order.
  · A READER is judged per RUN, not per jury: its run and a reference segment of the SAME page are compared
    by multiset of normalised words (the existing rule, unchanged). Equal order => correct; exactly
    `reference[::-1]` => a `segment-order` position for that reader. Nothing else is a position. The reader's
    runs are cut by the SAME definition as the reference's (`runs()`): cutting only one side turned every
    bilingual line into "not judged", and the coverage loss was measured before it was fixed.
  · NO MAJORITY ANYWHERE. A reader's verdict depends only on its own text and the page; `voters` and `agree`
    are gone from the evidence, replaced by `reference: "geometry"`, the page and the line.
  · A LINE ACROSS A LATIN ISLAND (PR-11, declared before measurement). A piece of a band (the run between two
    `COLUMN_GAP` gutters) that carries at least one LATIN word gets a SECOND key: every Arabic word of the
    piece, in DESCENDING x order, with Latin, digits and punctuation skipped. It is built only when the piece
    reads as a right-to-left paragraph by a geometric test declared here: the rightmost STRONG word (the
    greatest x1 among the piece's Arabic and Latin word groups) is Arabic, and the piece has strictly more
    Arabic word groups than Latin ones. UAX #9 permits exactly this kind of higher-level choice: rule HL1 lets
    a protocol set the paragraph level and explicitly allows a heuristic ("it could base it on whether there
    are more RTL characters in the text than LTR"). The key is the order L2 leaves after reversing the LTR
    island and then the whole level-1 line: the Arabic words on both sides of the island keep their logical
    order across it, so reading them right-to-left on the page recovers that order.
    A reader LINE gets the twin key only when it carries at least one Latin token and NO run on that line was
    judged by the rule above (no `same`, no `reverse`, no `other`): a line already judged must not be judged
    twice. The two keys are compared by multiset on the SAME page; equal order is correct, exactly
    `words[::-1]` is a `segment-order` position with `scope: "line-across-ltr"`, and any other order is NOT a
    position — this key has no block alignment, no windows, and no accusation for a partial order.
    Two declared limits: (a) geometry cannot see the paragraph that a line continues, so a continuation line
    of an LTR paragraph that happens to read as `Arabic Latin Arabic` can satisfy the test; the two-word key
    is the shape most exposed to it, and every new position is looked at on the page before it ships;
    (b) an LTR isolate (`<bdi>`, `dir=ltr`, `unicode-bidi: isolate`) inside an RTL paragraph puts the Arabic
    words inside it at an even level, where descending x is not their logical order; no such line is in the
    measured populations, and the manual check is the guard.
  · NOT JUDGED, and declared: a run with no matching segment (an ambiguous multiset that disagrees counts as
    no match) is counted, never accused — and there is no fallback to the old vote. A file whose glyph
    positions cannot be read (the geometry pass failed, zero Arabic letters, a rotated page) leaves
    `segment-order` silent with the reason recorded in `not_judged`.
  · A reader whose words are LETTER-reversed stays outside this judgement (`visual-order` and `copy_order`
    are its finding); counting it here would report one defect twice.

DECLARED LIMITS (not papered over)
  · The reference assumes each segment is one right-to-left run. An Arabic run inside an explicit LRO override
    is drawn left-to-right and would be read backwards here; no such line is in the measured populations.
  · The reference is the PAGE. On a page whose own word order is broken (a producer that shaped each word but
    skipped line-level bidi) the reference equals the broken display, and a reader that recovers the language
    would be accused. That is why the manual page check is a condition of this change, not a formality.
  · A glyph the reader drops or renames (a PUA spacer inside a word, a ligature the reader splits) makes the
    word differ from the reference word: the run then has no match and is counted as not judged. That
    direction is deliberate — silence is a smaller failure than a false accusation.
  · An overlapping word (a negative gap, measured under 1% of word boundaries) cannot be separated from its
    neighbour; the merged run is tokenised as one word and the run loses its match.
  · Two Arabic cells closer than `COLUMN_GAP` merge into one segment: a row read right-to-left, which is a
    reading of that row — declared, and the manual check is what would catch a wrong one.
  · `segment_order_min` stays 2 and `segment-order` stays a READER signal: the file is allowed to store text
    in visual order, so only a reader that fails to reconstruct the order is a finding.
"""
from __future__ import annotations

import unicodedata

from conformance.checks import lexical, metrics

#: Vertical overlap (share of the shorter span) that keeps two glyphs on one line. pdfminer's own default
#: `line_overlap` is 0.5 and this is the same rule applied to boxes it failed to group.
LINE_OVERLAP = 0.5
#: Word boundary, in em (share of the taller glyph's size). FROZEN before the measurement, as the SPEC
#: requires. The sweep in `measurements/pr8/` shows the SDK positions are flat across 0.08–0.16 em and the
#: house set is NOT: pdf.js 23 → 32 and the other readers 0 → 5 between 0.08 and 0.12 (the artifact's
#: `sensitivity` block). So this is a coverage parameter for the SDK and a decision on the house set — the
#: value was declared first and is reported with the movement, not chosen by it. The agreement measured
#: against pdfminer's own splits (max 0.097 em inside a word, 1st percentile 0.157 em across one) is NOT
#: offered as proof: those splits are pdfminer's own 0.1 em rule and only fire left-to-right, so the
#: measurement is circular by construction and is recorded as such rather than as evidence.
WORD_GAP = 0.12
#: Segment boundary, in em. Split is the SAFE direction — a wrong split costs coverage (the run finds no
#: match), a wrong merge costs an accusation (two columns read as one line). Measured: 0.6 and 1.0 give
#: identical counts on every population, so 1.0 is chosen as the looser of two equal options; 2.0 and 3.0
#: visibly merge cells (the sensitivity table records the deltas).
COLUMN_GAP = 1.0

#: Arabic words a LINE-ACROSS-LTR key must carry. Two is the floor, declared with the assignment's condition
#: ب: نجد's line 15 carries exactly two after `lexical.tokens` drops «في» (two letters), and that line must be
#: judged for `doc:najd`/pdfjs to reach two positions. A two-word key has only two orders, so every wrong
#: order is its exact reverse — the declared limit, and reason every two-word key is looked at on the page.
ISLAND_MIN_WORDS = 2

#: The two SCOPES a `segment-order` position can carry — ONE definition of the wire value (PR-12). A consumer
#: imports these names. The JSON schema repeats them in `$defs.scope` because JSON cannot import Python, and a
#: test binds the two copies (`test_schema.py`). Before this the string was typed in 9 files and 23 places, so
#: an emitter and a consumer could disagree and nothing would notice.
SCOPE_RUN = "run"
SCOPE_ISLAND = "line-across-ltr"
SCOPES = (SCOPE_RUN, SCOPE_ISLAND)

#: Share of the shorter vertical span two boxes share — the one definition, used by the banding.
_OVERLAP_EPS = 1e-9


def _height(box: dict) -> float:
    return max(float(box["y1"]) - float(box["y0"]), _OVERLAP_EPS)


def _size(box: dict) -> float:
    size = float(box.get("size") or 0.0)
    return size if size > 0 else _height(box)


def _vertical_overlap(a: dict, b: dict) -> float:
    """Shared vertical span over the shorter box's height — 1.0 when one box sits inside the other."""
    lo = max(float(a["y0"]), float(b["y0"]))
    hi = min(float(a["y1"]), float(b["y1"]))
    return max(hi - lo, 0.0) / min(_height(a), _height(b))


def _is_arabic_glyph(text: str) -> bool:
    """A single glyph the tokenizer will read as Arabic: a base letter or an Arabic presentation form.

    Both definitions are IMPORTED, never re-typed: the base ranges are `lexical.ARABIC_RUN` — the tokenizer's
    own class, so this file cannot accept a character that the one pipeline then refuses — and the predicate
    for the forms is `metrics.is_presentation_form` (that module owns `PRESENTATION_FORM`; re-typing its four
    bounds here was a second source of truth).
    A glyph whose text is not exactly one character is refused, and that is a DECLARED cost: measured on the
    report, «حروفًا» reached the reference as «حرو» (the tail was split into a two-letter group the tokenizer
    drops), the line found no match, and a true pdf.js position was lost. Accepting multi-character glyphs was
    tried and measured worse overall (coverage 0.93 → 0.82), so the narrow class ships and the loss is named.
    """
    if not text or len(text) != 1:
        return False
    return bool(lexical.ARABIC_RUN.fullmatch(text)) or metrics.is_presentation_form(text)


def _bands(chars: list[dict]) -> list[list[dict]]:
    """Group glyphs by vertical overlap, top to bottom. Sorted by vertical centre, so a band stays contiguous."""
    ordered = sorted(chars, key=lambda b: (-(float(b["y0"]) + float(b["y1"])) / 2.0, float(b["x0"])))
    bands: list[list[dict]] = []
    span: dict | None = None
    for box in ordered:
        if span is not None and _vertical_overlap(box, span) >= LINE_OVERLAP:
            bands[-1].append(box)
            span = {"y0": min(float(span["y0"]), float(box["y0"])),
                    "y1": max(float(span["y1"]), float(box["y1"]))}
        else:
            bands.append([box])
            span = {"y0": box["y0"], "y1": box["y1"]}
    return bands


def _is_transparent(text: str) -> bool:
    """True when a glyph draws no letter: its whole text is Unicode general category `Cf` (format).

    U+200B (the zero width space our own text-layer rebuild writes for every drawn mark), U+200C, U+200D,
    U+200E, U+200F, U+2060, U+061C — all of them are `Cf`. A glyph that draws nothing must not be able to
    open a group, close one, or move the gap anchor; the category decides, not a hand-typed list.
    """
    return bool(text) and all(unicodedata.category(ch) == "Cf" for ch in text)


def _edge(group: list[dict]) -> float:
    """The right edge the next gap is measured from: the x1 of the LAST LETTER, with format glyphs skipped.

    Measured cause of the false boundary: the reference carried a zero-width U+200B in the middle of «حروفًا»;
    the gap was read from THAT box's x1 (424.11) to the next letter's x0 (427.95) — 3.84 pt, past WORD_GAP —
    while the real letters «و» and «ف» touch (427.95 vs 427.95, gap 0). A glyph that draws nothing can never
    be the edge of anything, so the edge is the last glyph that DID draw.

    Why the maximum of the group's x1 is NOT the anchor, measured and not argued: `owner-31` page 19 put the
    heading «لغت متوازي» in one row whose boxes OVERHANG (kerning and negative bearings), so max(x1) reached
    past the second word and glued «لغتمتوازي» into one word — the reader's two-word run then had no match and
    a true pdfium position was lost. The gap must be read from the letter that is actually adjacent to the
    incoming box, which in an x-sorted row is the last letter added. A `Cf` glyph may sit between them; it is
    skipped, not measured.
    """
    return float(_last_letter(group)["x1"])


def _last_letter(group: list[dict]) -> dict:
    """The last glyph of a group that actually drew something (used for the size of the gap's scale)."""
    for box in reversed(group):
        if not _is_transparent(str(box.get("text") or "")):
            return box
    return group[-1]


def _pieces(row: list[dict], gap_em: float) -> list[list[dict]]:
    """Split a row sorted by x into PIECES separated by a gap of at least `gap_em` of the taller neighbour.

    Used ONCE now, with `COLUMN_GAP`, to separate PIECES (a gutter is not a sentence); a piece yields a run and,
    when it carries a Latin word and passes the RTL test, an island key. Word boundaries are
    `_word_groups`, which splits the same way and then repairs the splits that fell inside a word. A new group
    also starts when the incoming glyph IS whitespace, or when the previous one was: a producer that draws a
    space glyph must not have two words glued into one run.

    A cheap trick, and the read is exact: a glyph whose text is all `Cf` (a format character — our own text
    layer writes U+200B for every drawn mark) opens nothing, closes nothing, and never moves the anchor; the
    gap is measured from the right edge of the group's LETTERS. See `_edge`.

    A DRAWN SPACE IS NOT A SEGMENT BOUNDARY: it separates WORDS (`_word_groups`), and a segment is judged only
    with >= 2 words, so cutting a segment at a space would turn a normal line into two one-word segments and
    deafen the check. Only the gutter (`COLUMN_GAP`) cuts here. A space glyph is skipped and never anchors.
    """
    groups: list[list[dict]] = []
    pending: list[dict] = []                    # format glyphs seen, waiting for the word they belong to
    for box in row:
        text = str(box.get("text") or "")
        if text.isspace():
            pending = []                        # skipped: a word boundary, not a segment boundary
            continue
        if _is_transparent(text):
            if groups:
                groups[-1].append(box)           # a format glyph rides with the letters before it
            else:
                pending.append(box)              # or waits for the first letters of the row
            continue
        if not groups:
            groups.append(pending + [box])
            pending = []
            continue
        prev = _last_letter(groups[-1])
        gap = float(box["x0"]) - _edge(groups[-1])
        if gap > gap_em * max(_size(box), _size(prev)):
            groups.append(pending + [box])
        else:
            groups[-1].extend(pending + [box])
        pending = []
    return groups


def _is_word_fragment(group: list[dict]) -> bool:
    """True when a glyph group is a TANWEEN TAIL, not a word: unreadable, marked, and nothing but marks + alef.

    Three conditions, all mechanical: the group's text tokenises to ZERO Arabic words; it carries a mark
    (`lexical.DIACRITICS`, the tokenizer's own class — imported, never re-typed); and with marks and tatweel
    removed what remains is EMPTY or exactly «ا» — the alef that carries a fatHatayn. That is the shape the
    measurement found at the two lost positions («حروفًا», where the tail «ً ا» sat past `WORD_GAP`).

    Wider definitions were measured and refused: "any mark-bearing unreadable group" also matches the vocalised
    LETTERS of the report and najd («رَّ», «نِ», «حْ»), and — measured on the full population — it DROPPED three
    true positions (owner-25 and owner-26 for pdfium, calibration-51 for pdfkit). That drop, not coverage, is
    why it was refused (SPEC §`segment-order` PR-9 carries both runs). A plain two-letter word («في»,
    «من») has no mark at all, so it is never a fragment here.
    """
    text = _glyph_text(group)
    if lexical.tokens(text):
        return False
    if not lexical.DIACRITICS.search(text):
        return False
    return lexical.DIACRITICS.sub("", text).strip("\u0640") in ("", "ا")


def _word_groups(row: list[dict]) -> list[list[dict]]:
    """Split one segment's row into words, then REPAIR the split where it cut inside a word (PR-9).

    Boundary rule, declared before it was measured: a drawn whitespace glyph is always a boundary; a gap wider
    than `WORD_GAP` em is a boundary UNLESS one side is a fragment (`_is_word_fragment`) that was not separated
    by a drawn space — then the fragment joins its RIGHT neighbour (the word it was cut from, since an RTL
    word's tail lies to its left; groups are sorted by x0, so the right neighbour is the next index) and the
    join is kept only if the joined text tokenises to exactly ONE word. The left neighbour is tried second, and
    a join that would produce two words is refused: the repair can only turn a fragment into the word it
    belongs to, never glue two words.

    Round 2, and the cause it removes: a glyph whose text is all `Cf` (a format character) opens nothing and
    never moves the anchor — the gap is measured from the right edge of the LAST LETTER (`_edge`). Our own text layer writes U+200B for every drawn mark, so a zero-width box sat inside
    «حروفًا» and its x1 was read as the word's edge: gap 3.84 pt instead of 0. The format glyph still rides in
    the group and is dropped when the group's text is read (`_glyph_text`).
    """
    groups: list[list[dict]] = []
    kinds: list[str] = []                       # kinds[i]: boundary between groups[i] and groups[i+1]
    prev: dict | None = None
    pending_space = False
    pending: list[dict] = []                    # format glyphs, waiting for the word they belong to
    for box in row:
        text = str(box.get("text") or "")
        if text.isspace():
            pending_space = bool(groups)        # a drawn space opens a boundary; it is never a glyph itself
            pending = []
            continue
        if _is_transparent(text):
            if groups and not pending_space:
                groups[-1].append(box)          # rides with the letters before it
            else:
                pending.append(box)             # waits for the letters that follow the boundary
            continue
        if not groups:
            groups.append(pending + [box])
            pending = []
            prev = box
            pending_space = False
            continue
        assert prev is not None
        gap = float(box["x0"]) - _edge(groups[-1])
        if pending_space or gap > WORD_GAP * max(_size(box), _size(prev)):
            groups.append(pending + [box])
            kinds.append("space" if pending_space else "gap")
        else:
            groups[-1].extend(pending + [box])
        pending = []
        prev = box
        pending_space = False

    i = 0
    while i < len(groups):
        if not _is_word_fragment(groups[i]):
            i += 1
            continue
        joined = False
        for j, boundary in ((i + 1, i), (i - 1, i - 1)):         # right neighbour first, then left
            if not 0 <= j < len(groups) or kinds[boundary] == "space":
                continue
            merged = (groups[i] + groups[j]) if j > i else (groups[j] + groups[i])
            if len(lexical.tokens(_glyph_text(merged))) != 1:
                continue                                          # the join would make two words: refused
            groups[min(i, j):max(i, j) + 1] = [merged]
            kinds.pop(boundary)
            i = min(i, j)
            joined = True
            break
        if not joined:
            i += 1
    return groups


def _glyph_text(group: list[dict]) -> str:
    """A group's glyph text in READING order: descending x, so the first letter of an RTL word comes first.

    One definition, used by both sides of the rule (`page_reference` classifies a glyph group with it; the
    reader side tokenises its own words). Two copies of this sort key was two definitions of "which letter is
    first" — the one thing this whole check exists to decide.

    A FORMAT GLYPH IS NOT A LETTER (PR-9 round 2): every `Cf` glyph is dropped here, before the text is handed
    to `lexical.tokens`. Measured: `lexical.tokens('العري\\u2060يض')` returns «العري» — the word joiner cuts the
    word inside the tokenizer too, on top of the geometry cut. Dropping the category, not a list of codepoints,
    makes «العريض» one word again on the reference side.
    """
    return "".join(str(box.get("text") or "") for box in sorted(group, key=lambda b: -float(b["x0"]))
                   if not _is_transparent(str(box.get("text") or "")))


def _kind(text: str) -> tuple[str, str]:
    """(class, text) for one word's text. class is `arabic`, `latin`, `digit` or `other`.

    ONE four-class definition for both sides of the rule: the reference calls it on a glyph group's text and
    the reader side calls it on one of its whitespace tokens, so the two cut runs identically by construction.

    Only a LATIN word ends an Arabic run. A numeric run does not: UAX #9 keeps the Arabic words' relative
    order across digits (W2 turns the number into AN after an AL, N1 resolves the neutrals around it), so
    digits are transparent — measured on the report's own footer, where making them a boundary cost five
    pdf.js positions that the Firefox gate proves are real. Punctuation is transparent for the same reason.
    """
    arabic = any(_is_arabic_glyph(ch) for ch in text)
    latin = any(ch.isalpha() and not _is_arabic_glyph(ch) for ch in text)
    if arabic and not latin:
        return "arabic", text
    if latin:
        return "latin", text
    if any(ch.isdigit() for ch in text):
        return "digit", text
    return "other", text


def _word(group: list[dict]) -> tuple[list[tuple[str, str]], str, float, float]:
    """(tokens, display, x0, x1) for one glyph group.

    The glyphs are concatenated RIGHT TO LEFT (`_glyph_text`): the first logical letter of an RTL word is its
    rightmost glyph, so descending x is the reading order — the same fact UAX #9 L2 states for the display of
    an odd level run, read backwards. The caller decides what a group with ZERO tokens means (a two-letter
    word the tokenizer drops: transparent, exactly as the reader side treats it) and what more than one means
    (a run we cannot name: it ends the segment).
    """
    text = _glyph_text(group)
    return (lexical.tokens(text), text,
            min(float(b["x0"]) for b in group), max(float(b["x1"]) for b in group))


def _piece_meta(groups: list[list[dict]]) -> list[dict]:
    """One classification and one tokenisation per strong glyph group — the piece's words, in x order.

    `_kind` and `_word` are derived ONCE here and consumed by BOTH the island key and the run loop: the PR
    classified every group twice (once for the key, once for the run), and the two derivations were equal
    only because both happened to call the same helpers.
    """
    meta = []
    for group in groups:
        kind = _kind(_glyph_text(group))[0]
        if kind not in ("arabic", "latin"):
            continue
        tokens, display, gx0, gx1 = _word(group)
        meta.append({"kind": kind, "tokens": tokens, "display": display, "x0": gx0, "x1": gx1})
    return meta


def _island_key(meta: list[dict]) -> tuple[dict | None, str | None]:
    """(key or None, reason) for one piece of a band — the line across a Latin island (PR-11).

    The key is the piece's Arabic words in DESCENDING x order (the reading order UAX #9 L2 leaves after
    reversing the level-2 Latin island and then the whole level-1 line), with Latin, digits and punctuation
    skipped. It is built only when the piece carries at least one LATIN word AND reads as RTL by the declared
    geometric test: the rightmost STRONG word (greatest x1 among Arabic and Latin groups) is Arabic, and the
    Arabic group count is strictly greater than the Latin count.

    `reason` is `None` for a key or for a piece with no Latin word, `"rtl-failed"` for a Latin-bearing piece
    that fails the declared test, and `"too-few-words"` for a piece that passes the test but cannot yield two
    tokenisable Arabic words. The caller counts each state separately: a piece that disappears from every
    counter is a number that promises an accounting it does not make.

    SYMMETRY: a group that does not tokenise to exactly one Arabic word is skipped, and the reader side skips
    a whitespace token that does not tokenise to exactly one word. The run rule appends every pair; this key
    does not, because a key that includes a glued fragment can never match its twin and would only inflate
    `unmatched`.
    """
    latin = [m for m in meta if m["kind"] == "latin"]
    if not latin:
        return None, None
    arabic = [m for m in meta if m["kind"] == "arabic"]
    rightmost = max(meta, key=lambda m: m["x1"])
    if rightmost["kind"] != "arabic" or len(arabic) <= len(latin):
        return None, "rtl-failed"
    words = [(m["display"], m["tokens"][0][1], m["x0"]) for m in arabic if len(m["tokens"]) == 1]
    if len(words) < ISLAND_MIN_WORDS:
        return None, "too-few-words"
    words.sort(key=lambda w: -w[2])                     # descending x0: the reading order of the line
    return ({"words": tuple(w[1] for w in words), "display": tuple(w[0] for w in words),
             "x0": words[0][2]}, None)


def page_reference(boxes: list[dict]) -> dict:
    """{segments, islands, ltr_pieces} for one page's glyph boxes — the geometric reference.

    A SEGMENT is the longest run of >= 2 Arabic words that are consecutive right-to-left with no LATIN word
    between them; digits and punctuation are transparent, because UAX #9 keeps the Arabic words' order across
    a number (W2/N1). Its order is descending x, i.e. the order a reader of that run follows.

    An ISLAND KEY (PR-11) is the piece's Arabic words in descending x, built only when the piece carries a
    Latin word and passes the declared RTL test (`_island_key`). A Latin-bearing piece that fails the test
    increments `ltr_pieces`; one that passes but cannot yield two tokenisable Arabic words increments
    `short_pieces` — both are the «no key» states the conditions report, never a segment.

    `band` and `run` name the place: the band is the visual line (1-based, top of the page first) and `run` is
    the key's index inside it (runs first, island keys after them, so a run keeps the number it had before
    PR-11). `line` is their ENCODING, `band * 1000 + run`, kept as one sortable integer for the artifact; a
    band carries at most 999 keys, and the bound is asserted before it is encoded. A consumer that wants to
    look at the page must use `band`, not `line` — the manual check did not, and read a reference number as a
    text line.
    """
    # Rotated glyphs live in their own frame: their x means nothing on this page, so they are excluded. A
    # vertically-set line is not what this signal is about, and mixing it in would invent an order.
    chars = [box for box in (boxes or []) if box.get("upright", True)]
    segments: list[dict] = []
    islands: list[dict] = []
    ltr_pieces = 0
    short_pieces = 0
    page_ar = 0
    page_la = 0
    for band_no, band in enumerate(_bands(chars), 1):
        row = sorted(band, key=lambda b: float(b["x0"]))
        band_y0 = round(min(float(b["y0"]) for b in band), 2)
        band_y1 = round(max(float(b["y1"]) for b in band), 2)
        run: list[tuple[str, str, float, float]] = []
        pending_islands: list[dict] = []
        run_no = 0

        def encode(band: int, run: int) -> int:
            if not 1 <= run < 1000:
                raise ValueError(f"band {band}: {run} keys exceed the 999-key encoding")
            return band * 1000 + run

        def close() -> None:
            """Emit the run that just ended — ONE segment per maximal run, never its prefixes.

            A run of three words is one segment of three; emitting its two-word prefix as well would let a
            reader that split the line match a fragment we invented, and two segments would then describe
            the same place.
            """
            nonlocal run, run_no
            if len(run) >= 2:
                run_no += 1
                ordered = list(reversed(run))      # `run` is in ascending x (display); logical is descending
                segments.append({"words": tuple(w[1] for w in ordered),
                                 "display": tuple(w[0] for w in ordered),
                                 "x0": ordered[0][2], "band": band_no, "run": run_no,
                                 "line": encode(band_no, run_no),
                                 # The band's vertical extent (pt, y up): a number the manual page check crops
                                 # with, and the only geometry that is not already implied by the page/line.
                                 "y0": band_y0, "y1": band_y1, "scope": SCOPE_RUN})
            run = []

        for piece in _pieces(row, COLUMN_GAP):
            close()                                # a gutter ends the run: two columns are not one sentence
            groups = _word_groups(piece)
            meta = _piece_meta(groups)
            page_ar += sum(1 for m in meta if m["kind"] == "arabic")
            page_la += sum(1 for m in meta if m["kind"] == "latin")
            island, reason = _island_key(meta)
            if reason == "rtl-failed":
                ltr_pieces += 1
            elif reason == "too-few-words":
                short_pieces += 1
            if island is not None:
                pending_islands.append(island)
            for m in meta:
                if m["kind"] == "latin":
                    close()                        # a Latin word ends the Arabic run
                    continue
                tokens = m["tokens"]
                if not tokens:
                    continue                       # a two-letter word: transparent, exactly as on the reader side
                if len(tokens) > 1:
                    close()                        # a glyph run we cannot name as one word ends the segment
                    continue
                run.append((tokens[0][0], tokens[0][1], m["x0"], m["x1"]))
        close()
        # Island keys get their numbers AFTER the band's runs, so every run keeps the line it was given
        # before PR-11 and a committed artifact stays comparable. `run` is unique inside the band.
        for island in pending_islands:
            run_no += 1
            islands.append({**island, "band": band_no, "run": run_no,
                            "line": encode(band_no, run_no), "y0": band_y0, "y1": band_y1,
                            "scope": SCOPE_ISLAND})
    return {"segments": segments, "islands": islands, "ltr_pieces": ltr_pieces,
            "short_pieces": short_pieces, "page_ar": page_ar, "page_la": page_la}


def reference_pages(pages_boxes: list[dict] | None) -> list[dict]:
    """[{rotate, segments, islands, ltr_pieces}] per page — the only input of the judgement besides readers.

    ONE shape: each page is `{"rotate": int, "boxes": [...]}` (what `pdfminer.boxes_many` returns). The old
    second branch accepted a bare list of boxes and treated it as a page with no rotation — a shape no caller
    in the tree produces, and a dict missing `boxes` fell into it and was iterated as if it were boxes.
    A page with `rotate != 0` carries NO segments and NO island keys: its boxes are in the page's own frame,
    and comparing them with a reader's text would compare two coordinate systems. The rotation is reported,
    never ignored.
    """
    pages = []
    for index, entry in enumerate(pages_boxes or [], 1):
        if not isinstance(entry, dict) or "boxes" not in entry:
            raise ValueError(f"page {index}: expected {{'rotate', 'boxes'}}, got {type(entry).__name__}")
        rotate, boxes = int(entry.get("rotate") or 0), entry.get("boxes") or []
        reference = ({"segments": [], "islands": [], "ltr_pieces": 0, "short_pieces": 0,
                      "page_ar": 0, "page_la": 0} if rotate else page_reference(boxes))
        pages.append({"rotate": rotate, **reference})
    return pages


def _token_class(token: str) -> str:
    """`arabic` | `latin` | `digit` | `other` for one of a reader's whitespace tokens — `_kind`, without the text.

    Kept as a one-line adapter so the reader side and the reference call THE SAME four-class definition; the
    docstring of `_kind` is the rule, and this function has no second copy of it.
    """
    return _kind(token)[0]


def runs(text: str, vocab: frozenset[str], repair: bool = True) -> list[dict]:
    """One row per maximal Arabic run of >= 2 words — the reader-side twin of a reference segment.

    A run is cut where the reader's own line carries a Latin or a numeric word, exactly as the reference cuts
    a page's run, so the two sides compare the same object. Cutting only one side is what made a bilingual
    line "not judged" (measured: the pdf.js positions on the house documents fell 16 -> 2 before this).

    `repair` is the LEXICON correction, and it is on by default because it is what this rule has always done:
    a word whose reverse is in the lexicon is stored under its reversed key, so a letter-reversed line can
    still be counted and then EXCLUDED as a whole (`letter_reversed`). It is a repair, not a reading — the
    word the reader actually returned is the raw key — so a caller that must see the letters the reader
    produced (the partial-reversal classifier) passes `repair=False`. Measured on the synthetic cases in
    `test_partial_reversal.py`: with the repair on, every letter-reversed word arrives here already fixed and
    no comparison against the page can tell it from a correct one.
    """
    out = []
    for line_no, line in enumerate((text or "").splitlines(), 1):
        run: list[tuple[str, str]] = []
        reversed_count = 0

        def close() -> None:
            nonlocal run, reversed_count
            if len(run) >= 2:
                out.append({"words": tuple(n for _w, n in run), "display": tuple(w for w, _n in run),
                            "letter_reversed": reversed_count, "line": line_no})
            run, reversed_count = [], 0

        for token in line.split():
            kind = _token_class(token)
            if kind in ("other", "digit"):
                continue                              # punctuation and digits: transparent on both sides
            if kind == "latin":
                close()                               # a Latin word ends the run
                continue
            pairs = lexical.tokens(token)
            if not pairs:
                continue                              # a 2-letter word: keeps the run open, adds no key
            for word, n in pairs:
                if n in vocab:
                    run.append((word, n))
                elif n[::-1] in vocab:
                    run.append((word, n[::-1] if repair else n))
                    reversed_count += 1
                else:
                    run.append((word, n))
        close()
    return out


def line_keys(text: str, vocab: frozenset[str]) -> list[dict]:
    """One row per reader LINE that carries a Latin token and >= `ISLAND_MIN_WORDS` Arabic words.

    The twin of a reference island key: Arabic words in the reader's own order, with Latin, digits and
    punctuation skipped. A line without a Latin token is not this key's business (the run rule owns it), and a
    line with fewer than two Arabic words has no order to judge. A line whose key is a palindrome is skipped
    here for the same reason the run side counts one and never accuses it: its reverse is itself.

    SYMMETRY with `_island_key`: a whitespace token that does not tokenise to exactly one Arabic word is
    skipped on both sides, so a glued fragment cannot make a key that never matches. `vocab` is USED: a word
    whose letters are reversed (`n[::-1] in vocab`) marks the line `letter_reversed`, and the caller guards it
    out — a letter-reversed line is `visual-order`'s finding, not this key's. Without that check a mixed line
    with no >= 2-word run would be judged from raw reversed tokens.
    """
    out = []
    for line_no, line in enumerate((text or "").splitlines(), 1):
        tokens = line.split()
        if not any(_token_class(t) == "latin" for t in tokens):
            continue
        words: list[str] = []
        display: list[str] = []
        letter_reversed = False
        for token in tokens:
            if _token_class(token) != "arabic":
                continue
            pairs = lexical.tokens(token)
            if len(pairs) != 1:
                continue
            word, n = pairs[0]
            if n in vocab:
                words.append(n)
            elif n[::-1] in vocab:
                words.append(n[::-1])
                letter_reversed = True
            else:
                words.append(n)
            display.append(word)
        if len(words) < ISLAND_MIN_WORDS:
            continue
        key = tuple(words)
        if key == key[::-1]:
            continue
        out.append({"words": key, "display": tuple(display), "line": line_no,
                    "letter_reversed": letter_reversed})
    return out


def _same_multiset(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    return len(a) == len(b) and sorted(a) == sorted(b)


def _candidates(keys_by_page: list[list[dict]], page_no: int | None) -> list[tuple[int, int, dict]]:
    """The page's keys when the reader has a page view, else every page's keys (with the page number)."""
    if page_no is not None:
        return [(page_no, i, key) for i, key in enumerate(keys_by_page[page_no - 1])]
    return [(no, i, key) for no, page in enumerate(keys_by_page, 1) for i, key in enumerate(page)]


def _resolve(candidates: list[tuple[int, int, dict]], words: tuple[str, ...],
             allow_block: bool) -> tuple[str, list[tuple[int, int, dict]]] | None:
    """One answer for one reader key, or None when no candidate/disagreement — never a guess.

    Exact-multiset matches win; with `allow_block` (the run pass only) a shorter/longer sequence may align as
    a contiguous block. The island key passes `allow_block=False`: exact multiset, then exact reverse, and a
    partial order is `other`. Candidates whose answers disagree are not evidence.
    """
    exact = [(no, i, key) for no, i, key in candidates if _same_multiset(key["words"], words)]
    pool = exact or ([(no, i, key) for no, i, key in candidates
                      if verdict(words, key["words"]) is not None] if allow_block else [])
    if not pool:
        return None
    verdicts = {}
    for no, i, key in pool:
        verdicts.setdefault(verdict(words, key["words"]), []).append((no, i, key))
    if len(verdicts) != 1:
        return None
    return next(iter(verdicts.items()))


def verdict(run: tuple[str, ...], seg: tuple[str, ...]) -> str | None:
    """`same` | `reverse` | `other` | None — how a reader's run sits against one reference segment.

    Equal lengths: multiset equality, then the order. Different lengths: a reader that reflows lines (merges
    two page lines, or splits one) is aligned by the SHORTER sequence appearing as a contiguous BLOCK in the
    longer — the order of those words is then read from the reader and compared with the page's order for the
    same block. Every alignment window must give the same verdict, or the pair abstains: an ambiguous
    alignment is not evidence. This is the only alignment the rule allows; it never invents an order.
    """
    if len(run) == len(seg):
        if not _same_multiset(run, seg):
            return None
        return "same" if run == seg else ("reverse" if run == seg[::-1] else "other")
    short, long_ = (run, seg) if len(run) < len(seg) else (seg, run)
    verdicts = set()
    for i in range(len(long_) - len(short) + 1):
        window = long_[i:i + len(short)]
        if sorted(window) != sorted(short):
            continue
        if len(run) < len(seg):                      # the run is inside a segment: compare it with the window
            verdicts.add("same" if run == window else ("reverse" if run == window[::-1] else "other"))
        else:                                        # the segment is inside the run: compare the window with it
            verdicts.add("same" if window == seg else ("reverse" if window == seg[::-1] else "other"))
    return verdicts.pop() if len(verdicts) == 1 else None


def evaluate(texts: dict[str, str], vocab: frozenset[str], reference: list[dict] | None = None,
             pages: dict[str, list[str]] | None = None) -> tuple[dict, dict]:
    """({reader: [positions]}, stats) — one pass per key, one rule.

    `reference` is `reference_pages(...)`: per page, that page's runs and island keys. A reader line is
    compared with the keys of the page it was read from (the reader's own page view when it has one); without
    a page view the whole document is searched and an ambiguous multiset is not judged. Every reader is judged
    on its own text and the page alone — the set of readers that happened to run cannot change anybody's
    verdict, which is the property condition هـ asks for and the reason no vote survives anywhere in this
    module.

    TWO KEYS, NEVER THE SAME LINE. The run pass runs first and records every reader line it judged (`same`,
    `reverse` or `other`) and every line whose run was letter-reversed. The island pass then visits only the
    lines that carry a Latin token, have no judged run, and are not letter-reversed: a line already judged is
    counted in `island_lines_guarded` and never judged twice. The island key has no block alignment — exact
    multiset, then exactly `words[::-1]`; a partial order is `island_lines_other` (not judged), and a line with
    no multiset match is `island_lines_unmatched` (not judged). Neither is an accusation.

    The argument order is `(texts, vocab, reference, pages)` — the SAME in `findings()`. They used to differ,
    so a positional call bound a page list to `reference` and returned silence with no error.
    """
    stats = {"reference": "absent", "judged": 0, "unmatched": 0, "correct": 0, "letter_reversed": 0,
             "rotated_pages": 0, "palindrome": 0,
             "island_keys": 0, "island_ltr": 0, "island_short": 0, "island_letter": 0,
             "island_lines_guarded": 0, "island_lines_judged": 0, "island_lines_correct": 0,
             "island_lines_unmatched": 0, "island_lines_other": 0}
    if reference is None:
        return {}, stats
    pages_ref = [page.get("segments") or [] for page in reference]
    islands_ref = [page.get("islands") or [] for page in reference]
    stats["rotated_pages"] = sum(1 for page in reference if page.get("rotate"))
    stats["island_keys"] = sum(len(page) for page in islands_ref)
    stats["island_ltr"] = sum(int(page.get("ltr_pieces") or 0) for page in reference)
    stats["island_short"] = sum(int(page.get("short_pieces") or 0) for page in reference)
    known = [seg for page in pages_ref for seg in page]
    keys_known = [key for page in islands_ref for key in page]
    stats["reference"] = "geometry" if (known or keys_known) else "empty"
    if not known and not keys_known:
        return {}, stats

    out: dict[str, list[dict]] = {}
    for name, text in (texts or {}).items():
        reader_pages = (pages or {}).get(name) or []
        # (edges, page number or None) — the reader's own page view when its page count matches the
        # reference's; otherwise the whole document, with an ambiguity rule that refuses to guess.
        if reader_pages and len(reader_pages) == len(pages_ref):
            per_run = [(row, no) for no, page in enumerate(reader_pages, 1)
                       for row in runs(page, vocab)]
            per_island = [(row, no) for no, page in enumerate(reader_pages, 1)
                          for row in line_keys(page, vocab)]
        else:
            per_run = [(row, None) for row in runs(text, vocab)]
            per_island = [(row, None) for row in line_keys(text, vocab)]
        if not per_run and not per_island:
            continue
        used: set[tuple[int, int]] = set()
        used_islands: set[tuple[int, int]] = set()
        judged_lines: set[tuple[int | None, int]] = set()
        letter_lines: set[tuple[int | None, int]] = set()
        for row, page_no in per_run:
            if row["letter_reversed"]:
                stats["letter_reversed"] += 1
                letter_lines.add((page_no, row["line"]))
                continue
            if row["words"] == row["words"][::-1]:
                stats["palindrome"] += 1                  # counted, never accused: its reverse IS itself
                continue
            resolved = _resolve(_candidates(pages_ref, page_no), row["words"], True)
            if resolved is None:
                stats["unmatched"] += 1                   # no match, or candidates that disagree
                continue
            answer, hits = resolved
            stats["judged"] += 1
            judged_lines.add((page_no, row["line"]))      # this line has been judged; the island pass abstains
            if answer == "other":
                continue                                  # a permutation that is not a reversal is not this signal
            # Pair each reader run with a DISTINCT reference segment when several agree, so two runs that
            # repeat the same words do not both cite the first place on the page.
            ref_page, ref_idx, seg = next(((no, i, s) for no, i, s in hits if (no, i) not in used),
                                          hits[0])
            used.add((ref_page, ref_idx))
            if answer == "same":
                stats["correct"] += 1
                continue
            out.setdefault(name, []).append({
                "words": list(row["words"]), "display": list(row["display"]),
                "reversed_of": list(seg["words"]), "reference": "geometry",
                "line": seg["line"], "page": ref_page,
                # Where to LOOK: the visual band and the run inside it, and the reader's own line number —
                # `line` is the encoded band*1000+run and is not a text line (a probe indexed text with it and
                # answered "no" by construction).
                "band": seg.get("band"), "run": seg.get("run"), "reader_line": row["line"],
                "scope": SCOPE_RUN})

        # ---- the line across a Latin island (PR-11) ------------------------------------------------
        for row, page_no in per_island:
            if row.get("letter_reversed"):
                stats["island_letter"] += 1             # visual-order owns it; this pass abstains
                letter_lines.add((page_no, row["line"]))
                continue
            if (page_no, row["line"]) in judged_lines or (page_no, row["line"]) in letter_lines:
                stats["island_lines_guarded"] += 1      # a reader line the run rule already owns
                continue
            resolved = _resolve(_candidates(islands_ref, page_no), row["words"], False)
            if resolved is None:
                stats["island_lines_unmatched"] += 1    # no multiset match, or candidates that disagree
                continue
            answer, hits = resolved
            if answer == "other":
                stats["island_lines_other"] += 1        # a partial/permuted order is NOT judged
                continue
            stats["island_lines_judged"] += 1
            ref_page, ref_idx, key = next(((no, i, k) for no, i, k in hits
                                           if (no, i) not in used_islands), hits[0])
            used_islands.add((ref_page, ref_idx))
            if answer == "same":
                stats["island_lines_correct"] += 1
                continue
            out.setdefault(name, []).append({
                "words": list(row["words"]), "display": list(row["display"]),
                "reversed_of": list(key["words"]), "reference": "geometry",
                "line": key["line"], "page": ref_page,
                "band": key.get("band"), "run": key.get("run"), "reader_line": row["line"],
                "scope": SCOPE_ISLAND})
    return out, stats


def findings(texts: dict[str, str], vocab: frozenset[str], reference: list[dict],
             pages: dict[str, list[str]] | None = None) -> dict[str, list[dict]]:
    """The positions only — `evaluate(...)[0]`, with the reference REQUIRED and in the same position.

    A default of `None` here made "no geometry" indistinguishable from "clean": the PR-7 measurement called
    this with no reference and wrote zeros for every reader, with no error and no `not_judged` reason. The
    reference is now mandatory, so a caller that cannot supply one fails loudly instead of publishing silence.
    """
    return evaluate(texts, vocab, reference=reference, pages=pages)[0]
