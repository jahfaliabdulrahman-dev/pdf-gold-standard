"""Partial letter reversal — a reader that turns SOME words backwards while the others read correctly.

WHY THIS MODULE EXISTS (measured 2026-12-01, the owner's Qoyod invoice `tmp-09`)
`visual-order` (arafix) scores a whole text with ONE number in [-1, 1] and fires at 0.30. A document in which
three of four hundred words come back letter-reversed is still, by that score, a logical document — the
signal cannot see it. `segment-order` sees the line and, by its own declared rule, **refuses** to judge a run
whose words are letter-reversed («visual-order and copy_order are its finding; counting it here would report
one defect twice»). So the defect falls between the two signals: too small for one, deliberately excluded
from the other, and the report tells the customer nothing.

THE RULE, declared before the population was measured (2026-12-01)

  · ONE PAIRING, NOT A BAG. A reader's run is paired with a reference SEGMENT **of the same page** and only a
    paired line is classified. The scope is the PAGE, not the line, and that is a declared limit rather than a
    hidden one: `runs()` carries no vertical position, so a reader line can pair with a DIFFERENT reference
    line that happens to have the same word count and the best score. Two guards narrow it — the score must be
    ≥ `MATCH_MIN` and the best score must be unique — and the residual risk is a short line whose words are a
    permutation of another short line's on the same page. A spatial alignment needs a y for the reader's
    line, which no reader in the matrix returns; the manual page check is the guard until one does.
    **The pairing is POSITIONAL AND SCORED, and it is not `segment_order`'s multiset rule.** That rule matches
    runs by the multiset of their WORDS, and a letter-reversed word IS a different word: an exact-match
    resolution can therefore never pair the line that carries the defect it is asked to measure. Measured on
    the synthetic cases in `test_partial_reversal.py` — the first version of this module passed them all as
    `same`, because every reversed word had already been paired away.
    So: every segment of the reader's page with the same WORD COUNT is scored, forward and backward, counting
    a hit at each position where the reader's word is the segment's word or its reverse. The best-scoring
    segment is the pair. Two conditions are DECLARED before the population was measured and are the only
    coverage parameters here (`MATCH_MIN`, and the uniqueness rule):
      (a) the best score must be at least `MATCH_MIN` (= 1: one word of the line must correspond at all);
      (b) the best score must be UNIQUE — a tie between two segments means the pairing is not evidence, and
          the pair abstains, exactly as `segment_order` abstains on an ambiguous multiset.
    Length mismatch is a declared coverage loss: a reader that merges or splits lines pairs with nothing and
    the run is counted `unmatched_pairs`, never accused.
  · THEN POSITIONALLY, in whichever direction won. If the backward score won, the run read the segment
    backwards: the WORD-order defect belongs to `segment-order`, and the LETTERS are still judged here.
  · FOUR CLASSES, positional:
      `same`            — the reader's key equals the reference key;
      `letter-reversed`  — it equals the REVERSE of the reference key;
      `other`            — paired, and neither of the two;
      `unmatched`        — no partner at that position (a block alignment left it outside the window).
  · THREE EXCLUSIONS, each COUNTED and never silently dropped:
      `palindrome` — the reference key is its own reverse, so no reader can be said to have reversed it;
      `ambiguous`  — the reverse of the reference key is ALSO a key of the same segment, so a
                     `letter-reversed` verdict could be a `same` that moved; the word is refused, not judged;
      `vacuity`    — `words_judged == 0` ⇒ the ratio is `null`, never `0.0`. A reader that read nothing is
                     not a clean reader, and a zero it did not earn is the one number this repository keeps
                     paying for.
  · ONE SUB-BUCKET, REPORTED AND NOT ACCUSED: `anagram` — a paired word whose letter MULTISET equals the
    reference word's but whose sequence does not. That is what a multi-character glyph (a lam-alef ligature
    mapped to two code points, a ToUnicode entry for a combined mark) produces when it is reversed, and it
    is not the same finding as a reversed word.

THE ATTRIBUTES recorded for every `letter-reversed` word — attributes only, never the word's text:
  `font`            the pdfminer `LTChar.fontname` of the word's glyphs;
  `forms`           presentation forms (U+FB50–FDFF, U+FE70–FEFF) vs base letters — the file's own choice;
  `length`          letters in the reference word;
  `place`           `first` / `middle` / `last` inside the segment;
  (`in_cell` was declared and never implemented — removed from this list rather than advertised; see the
  README's «ما لم يُثبت».)
  `neighbours`      the bidi CLASS of the characters on each side (`digit` · `latin` · `pua` · `punct` ·
                    `arabic` · `none`) — the class, not the character;
  `stream`          the reference glyphs' x in CONTENT order: `ascending` = drawn left to right = VISUAL
                    order · `descending` = drawn right to left = LOGICAL order · `mixed` = per-glyph
                    positioning. Measured on `tmp-09`: every word is `ascending`, and pdfium reads them all
                    correctly, which is the calibration for this label.

WHY THE STREAM ORDER IS THE FIRST ATTRIBUTE, from pdfium's own source
  `ProcessTextObjectItems` appends a text object's characters to `temp_text_buf_` in CONTENT-STREAM order and
  asks the caller to reverse that span when `IsRightToLeft(object) && det(matrix) < 0`; `CloseTempLine` then
  runs one bidi pass over the joined line and emits every RTL SEGMENT reversed. `CFX_BidiChar::AppendChar`
  starts a new segment on every change of bidi class, and a space is class WS — so an RTL segment is, in
  practice, ONE WORD. Let `p` be the per-object pre-reverse flag and `L` "the word was drawn in logical
  order"; then pdfium's text is letter-reversed **iff `p != L`**:

      drawn     det    p      buffer    bidi      output
      visual    >0     false  visual    once      logical    ✓
      visual    <0     true   logical   once      reversed   ✗
      logical   >0     false  logical   once      reversed   ✗
      logical   <0     true   visual    once      logical    ✓

  So «a few words only» needs one line whose text objects disagree about `p` or about the drawn order —
  `IsRightToLeft` is a segment-count majority over the object's own Unicode (`CFX_BidiString`,
  `auto_order`), so an object that also carries a Latin word or the PUA riyal glyph can be judged LTR while
  its Arabic neighbours are judged RTL. That is the mechanism this module's attributes are built to confirm
  or refute; the rule above does not depend on it.

DECLARED LIMITS (not papered over)
  · Only segment-matched pairs are judged. A reader that reflows lines (merges two bands, splits one) loses
    coverage and the loss is counted as `unmatched_pairs`, never as a defect.
  · The reference is the PAGE. A page whose own word order is broken makes the reference equal to the broken
    display — the same limit `segment-order` declares, and the same reason the manual page check exists.
  · `ambiguous` refuses a word rather than guessing, so a file that repeats `w` and `rev(w)` in one segment
    loses those words from the verdict. The count is printed.
  · A word the reader SPLITS into two tokens pairs with nothing and becomes `other`; the split is not this
    signal's business (it is `lexical-validity`'s and the copy's), and merging fragments here would invent a
    word the reader never returned.
"""
from __future__ import annotations

from conformance.checks import segment_order

#: The four classes, in one place: the emitter, the schema and the tests read this tuple.
CLASSES = ("same", "letter-reversed", "other", "unmatched")
#: The two refusals — a word that CANNOT be judged, kept apart from the four classes above.
EXCLUSIONS = ("palindrome", "ambiguous")
#: The sub-bucket that is reported and never accused.
ANAGRAM = "anagram"
#: How a run was aligned to a segment. `none` is reachable only through `align()` called directly: on the
#: `evaluate()` path `_resolve_segment` admits only equal-length segments at or above `MATCH_MIN`, so a pair
#: that reaches `classify_pair` always aligns. `block` and `permuted` were declared and never implemented —
#: removed rather than advertised, because a wire vocabulary nothing can emit is a claim that cannot fail.
ALIGNMENTS = ("same", "reverse", "none")


def reverse(key: str) -> str:
    """The reverse of a normalised word key — the string a letter-reversed reading would carry."""
    return key[::-1]


def undecidable(ref_key: str, segment_keys: tuple[str, ...]) -> str | None:
    """`palindrome` / `ambiguous` / None — why a reference word cannot carry a letter-reversal verdict.

    A palindrome's reverse IS itself, so no reader can be said to have reversed it. A word whose reverse is
    ALSO a word of the same segment is ambiguous: after the `same` words are consumed, a leftover equal to
    `reverse(ref)` may be a `same` word that moved, and this module refuses to guess.
    """
    if ref_key == reverse(ref_key):
        return "palindrome"
    if reverse(ref_key) in segment_keys and reverse(ref_key) != ref_key:
        return "ambiguous"
    return None


#: The only coverage parameters of the pairing, declared before the population was measured.
#: `MATCH_MIN` = one word of the line must correspond (equal or reversed) for the line to be a pair at all.
MATCH_MIN = 1


def _score(run: tuple[str, ...], segment: tuple[str, ...]) -> int:
    """Positions where the reader's word is the segment's word or its reverse — the pairing's evidence."""
    return sum(1 for got, want in zip(run, segment) if got == want or got == want[::-1])


def align(run: tuple[str, ...], segment: tuple[str, ...]) -> tuple[tuple[str, ...], str, int]:
    """(the run in the segment's reading order, alignment kind, offset) — one relation, one direction rule.

    `same` when the forward reading scored at least as well as the backward one, `reverse` when the backward
    reading won (the reader returned the words in the opposite order — `segment-order`'s position, and the
    letters are still judged here), `none` when nothing corresponds at all. `offset` is always 0: this pairing
    is positional over two lines of equal length, and a length mismatch never reaches it.
    """
    if len(run) != len(segment):
        # `zip` truncates, so a one-word run against a three-word segment scored 1 and was declared `same`.
        # A positional pairing needs the same number of positions; anything else is not a pair.
        return (), "none", 0
    forward, backward = _score(run, segment), _score(tuple(reversed(run)), segment)
    if forward == 0 and backward == 0:
        return (), "none", 0
    if backward > forward:
        return tuple(reversed(run)), "reverse", 0
    return run, "same", 0


def _resolve_segment(candidates: list[tuple[int, int, dict]], run: tuple[str, ...]
                     ) -> tuple[int, int, dict] | None:
    """The ONE best-scoring segment of the page, or None when the pairing is not evidence.

    Two declared refusals: a best score below `MATCH_MIN`, and a TIE between two segments (an ambiguous
    pairing is not evidence — the same rule `segment_order._resolve` applies to an ambiguous multiset). A
    segment whose word count differs is not a candidate at all; that loss is counted by the caller.
    """
    best: list[tuple[int, int, int, dict, str]] = []
    for page_no, index, seg in candidates:
        segment = tuple(seg["words"])
        if len(segment) != len(run):
            continue
        forward, backward = _score(run, segment), _score(tuple(reversed(run)), segment)
        score, kind = (backward, "reverse") if backward > forward else (forward, "same")
        best.append((score, page_no, index, seg, kind))
    if not best:
        return None
    top = max(score for score, *_ in best)
    winners = [row for row in best if row[0] == top]
    if top < MATCH_MIN or len(winners) != 1:
        return None
    return winners[0][1], winners[0][2], winners[0][3]


def classify_pair(segment: tuple[str, ...], run: tuple[str, ...]) -> dict:
    """{pairs, alignment} for ONE resolved pair — the four classes, positionally, with the two refusals.

    `pairs` is a list of `{ref, reader, class, offset}` in segment order; `refusal` is `palindrome` or
    `ambiguous` for a word that cannot be judged and `class` is then `None`. The counts are derived by
    `tally`, so a new class cannot be added without the tally growing a key.
    """
    aligned, kind, offset = align(run, segment)
    pairs = []
    segment_keys = tuple(segment)
    for i, ref in enumerate(segment):
        refusal = undecidable(ref, segment_keys)
        if refusal:
            pairs.append({"ref": ref, "reader": None, "class": None, "refusal": refusal, "offset": i})
            continue
        j = i - offset
        if kind == "none" or not 0 <= j < len(aligned):
            pairs.append({"ref": ref, "reader": None, "class": "unmatched",
                          "refusal": None, "offset": i})
            continue
        reader = aligned[j]
        if reader == ref:
            verdict = "same"
        elif reader == reverse(ref):
            verdict = "letter-reversed"
        else:
            verdict = "other"
        pairs.append({"ref": ref, "reader": reader, "class": verdict, "refusal": None, "offset": i,
                      "anagram": verdict == "other" and sorted(reader) == sorted(ref)})
    return {"pairs": pairs, "alignment": kind}


def tally(pairs: list[dict]) -> dict:
    """{class or exclusion: count} over a list of classified words — one counter, derived, never typed twice."""
    out = {name: 0 for name in CLASSES}
    out.update({name: 0 for name in EXCLUSIONS})
    out[ANAGRAM] = 0
    for pair in pairs:
        if pair.get("refusal"):
            out[pair["refusal"]] += 1
            continue
        out[pair["class"]] += 1
        if pair.get("anagram"):
            out[ANAGRAM] += 1
    return out


def ratio(letter_reversed: int, words_judged: int) -> float | None:
    """`letter_reversed / words_judged`, or None when nothing was judged — vacuity is not a zero.

    A reader that read no word, or a file whose segments all failed to pair, must not enter a population
    maximum as 0.0: a zero it did not earn would lower every derived threshold and hide the next regression.
    """
    return round(letter_reversed / words_judged, 6) if words_judged else None


def evaluate(texts: dict[str, str], vocab: frozenset[str], reference: list[dict] | None,
             pages: dict[str, list[str]] | None = None) -> tuple[dict, dict]:
    """({reader: {counts, reversed_words}}, stats) — one pass, one pairing rule.

    The reference is REQUIRED and in the same position as `segment_order.evaluate`: a default of None made
    «no geometry» indistinguishable from «clean» in PR-7, and this module must not repeat it. A reader line is
    compared with the segments of the page it was read from (the reader's own page view when it has one);
    without a page view the whole document is searched and an ambiguous pair is not judged.

    Only `letter-reversed` words are returned per reader, and each carries its SEGMENT (page, band, run, line)
    so a consumer can point at the page — never a word position the artifact would have to store.
    """
    stats = {"reference": "absent", "pairs_judged": 0, "pairs_unmatched": 0, "words_judged": 0,
             # A run that reads the same backwards is refused BEFORE pairing, so it has no word rows to
             # carry the count. Without this key the line vanished from every number — the docstring promised
             # «each counted, never silently dropped» and no field said how many were.
             "mirror_runs": 0, "readers_without_runs": 0}
    stats.update({name: 0 for name in CLASSES})
    stats.update({name: 0 for name in EXCLUSIONS})
    stats[ANAGRAM] = 0
    out: dict[str, dict] = {}
    if reference is None:
        return out, stats
    pages_ref = [page.get("segments") or [] for page in reference]
    stats["reference"] = "geometry" if any(pages_ref) else "empty"
    if not any(pages_ref):
        return out, stats

    for name, text in (texts or {}).items():
        reader_pages = (pages or {}).get(name) or []
        if reader_pages and len(reader_pages) == len(pages_ref):
            per_run = [(row, no) for no, page in enumerate(reader_pages, 1)
                       for row in segment_order.runs(page, vocab, repair=False)]
        else:
            per_run = [(row, None) for row in segment_order.runs(text, vocab, repair=False)]
        if not per_run:
            # A reader that produced no run is NOT a clean reader: it must still have a row, or its absence
            # reads as a zero it never earned. `words_judged: 0` with `ratio: null` is the honest shape.
            stats["readers_without_runs"] += 1
            out[name] = {"alignment": "geometry", "pairs": 0, "words_judged": 0, "letter_reversed": 0,
                         "ratio": None, "counts": tally([]), "reversed_words": []}
            continue
        used: set[tuple[int, int]] = set()
        pairs: list[dict] = []                  # THIS reader's words, nobody else's
        found: list[dict] = []
        reader_pairs = 0
        for row, page_no in per_run:
            if row["words"] == row["words"][::-1]:
                stats["mirror_runs"] += 1                 # a mirror run: refused before pairing, and counted
                continue
            hit = _resolve_segment(segment_order._candidates(pages_ref, page_no), row["words"])
            if hit is None:
                stats["pairs_unmatched"] += 1
                continue
            ref_page, ref_idx, seg = hit
            if (ref_page, ref_idx) in used:                # two runs must not cite one place
                stats["pairs_unmatched"] += 1
                continue
            used.add((ref_page, ref_idx))
            got = classify_pair(tuple(seg["words"]), row["words"])
            stats["pairs_judged"] += 1
            reader_pairs += 1
            pairs.extend(got["pairs"])
            for pair in got["pairs"]:
                if pair["class"] == "letter-reversed":
                    # No word text at the API, not merely at the artifact: a `reversed_key` here is the
                    # reader's word, and a consumer that serialises this row would publish owner content.
                    found.append({"page": ref_page, "band": seg.get("band"), "run": seg.get("run"),
                                  "line": seg.get("line"), "place": pair["offset"],
                                  "length": len(pair["ref"])})
        local = tally(pairs)
        for key, value in local.items():
            stats[key] += value
        judged = local["same"] + local["letter-reversed"] + local["other"] + local["unmatched"]
        out[name] = {"alignment": "geometry", "pairs": reader_pairs,
                     "words_judged": judged,
                     "letter_reversed": local["letter-reversed"],
                     "ratio": ratio(local["letter-reversed"], judged),
                     "counts": local, "reversed_words": found}
    stats["words_judged"] = sum(row["words_judged"] for row in out.values())
    return out, stats
