#!/usr/bin/env python3
"""The partial-letter-reversal rule, proved on synthetic boxes BEFORE any population is measured.

Condition أ of the assignment: the four classes, the two refusals and the sub-bucket are declared and tested
synthetically before a single number exists. Every case here is built from boxes at known coordinates, so the
rule is exercised without a corpus and without a reader:

  · a correct reading ⇒ every word `same`, zero `letter-reversed`;
  · one word reversed ⇒ exactly that word `letter-reversed`, the others `same`;
  · a palindrome ⇒ refused (`palindrome`), never counted as reversed, never counted as judged;
  · a word whose reverse is also a word of the segment ⇒ refused (`ambiguous`);
  · the same letters in a different order ⇒ `other`, and the `anagram` sub-bucket counts it;
  · a run that is the segment reversed ⇒ the word-order defect stays `segment-order`'s, and the letters are
    still judged (`alignment: reverse`);
  · a segment with no reader twin ⇒ `unmatched_pairs`, and nobody is accused;
  · a reader that read nothing ⇒ `words_judged == 0` and a `null` ratio, never 0.0.

The wire vocabulary is asserted against the declared tuples, so a class added in one place and not the other
fails here rather than in a report.
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, REPO)

from conformance.checks import lexical, partial_reversal, segment_order            # noqa: E402

A, B, C = "كتاب", "مدرسة", "قلم"
NA, NB, NC = (lexical.normalize(w) for w in (A, B, C))
#: A three-letter palindrome (خ و خ): its reverse is itself, so it can never be judged reversed.
PAL = "خوخ"
VOCAB = frozenset({NA, NB, NC, lexical.normalize(PAL)})

passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if not condition:
        print(f"FAIL {name} — {detail}")
        raise SystemExit(1)
    passed += 1
    print(f"PASS {name}")


def glyph(text: str, x0: float, y0: float = 100.0, size: float = 10.0, width: float = 6.0) -> dict:
    return {"x0": x0, "x1": x0 + width, "y0": y0, "y1": y0 + size, "size": size, "text": text,
            "upright": True}


def word(text: str, right: float, y0: float = 100.0, size: float = 10.0, step: float = 6.0) -> list[dict]:
    """Glyphs of one word laid out RIGHT TO LEFT: the first logical letter has the largest x0."""
    return [glyph(ch, right - (i + 1) * step, y0=y0, size=size, width=step * 0.9)
            for i, ch in enumerate(text)]


def line(*words: str, right: float = 300.0, gap: float = 6.0, y0: float = 100.0, size: float = 10.0) -> list[dict]:
    """Words laid out right to left with `gap` points between them (0.6 em: one word space)."""
    boxes, x = [], right
    for w in words:
        boxes += word(w, x, y0=y0, size=size)
        x -= len(w) * 6.0 + gap
    return boxes


def reference(boxes: list[dict]) -> list[dict]:
    return segment_order.reference_pages([{"rotate": 0, "boxes": boxes}])


EMPTY = {"words_judged": 0, "letter_reversed": 0, "ratio": None,
         "counts": partial_reversal.tally([]), "reversed_words": []}


def run_on(text: str, *ref_words: str) -> tuple[dict, dict]:
    """(this reader's row, stats) for ONE reader text against ONE reference built from `ref_words`."""
    out, stats = partial_reversal.evaluate({"r": text}, VOCAB, reference(line(*ref_words)))
    return out.get("r") or dict(EMPTY), stats


def run(text: str) -> tuple[dict, dict]:
    """The same call with the reference of the common three-word line."""
    return run_on(text, A, B, C)


# ---- the declared vocabulary ----------------------------------------------------------------------
check("four classes", partial_reversal.CLASSES == ("same", "letter-reversed", "other", "unmatched"),
      str(partial_reversal.CLASSES))
check("two refusals", partial_reversal.EXCLUSIONS == ("palindrome", "ambiguous"),
      str(partial_reversal.EXCLUSIONS))
check("five alignments",
      partial_reversal.ALIGNMENTS == ("same", "reverse", "block", "none"),
      str(partial_reversal.ALIGNMENTS))

# ---- 1. a correct reading ------------------------------------------------------------------------
got, stats = run(f"{A} {B} {C}")
check("correct: judged 3", got["words_judged"] == 3, str(got))
check("correct: all same", got["counts"]["same"] == 3, str(got["counts"]))
check("correct: nothing reversed", got["letter_reversed"] == 0 and got["ratio"] == 0.0, str(got))
check("correct: alignment same", partial_reversal.align((NA, NB, NC), (NA, NB, NC))[1] == "same")

# ---- 2. one word reversed ------------------------------------------------------------------------
reversed_b = NB[::-1]
got, stats = run(f"{A} {reversed_b} {C}")
check("reversed: one class", got["counts"]["letter-reversed"] == 1, str(got["counts"]))
check("reversed: two same", got["counts"]["same"] == 2, str(got["counts"]))
check("reversed: ratio is 1/3", got["ratio"] == round(1 / 3, 6), str(got["ratio"]))
check("reversed: place is the middle word",
      [w["place"] for w in got["reversed_words"]] == [1], str(got["reversed_words"]))
check("reversed: the segment is named, the word is not",
      set(got["reversed_words"][0]) == {"page", "band", "run", "line", "place", "length", "reversed_key"},
      str(sorted(got["reversed_words"][0])))

# ---- 3. a palindrome is refused, not judged -------------------------------------------------------
got, stats = run_on(f"{PAL} {A}", PAL, A)
check("palindrome: refused", got["counts"]["palindrome"] == 1, str(got["counts"]))
check("palindrome: not judged", got["words_judged"] == 1, str(got["words_judged"]))
check("palindrome: never reversed", got["counts"]["letter-reversed"] == 0, str(got["counts"]))
check("palindrome: undecidable by name", partial_reversal.undecidable(lexical.normalize(PAL),
                                                                     (lexical.normalize(PAL),)) == "palindrome")

# ---- 4. ambiguous: the reverse is also a word of the segment --------------------------------------
pairs = partial_reversal.classify_pair((NA, NA[::-1]), (NA, NA[::-1]))["pairs"]
check("ambiguous: both refused", [p["refusal"] for p in pairs] == ["ambiguous", "ambiguous"], str(pairs))
check("ambiguous: counted, not judged",
      partial_reversal.tally(pairs)["ambiguous"] == 2
      and partial_reversal.tally(pairs)["letter-reversed"] == 0, str(partial_reversal.tally(pairs)))

# ---- 5. an anagram is `other`, and the sub-bucket counts it ---------------------------------------
AAAA, BB = "كتبا", "مرسة"
pairs = partial_reversal.classify_pair((lexical.normalize("كتاب"),), (lexical.normalize("مرسة"),))["pairs"]
check("unrelated word: unmatched, not accused", pairs[0]["class"] == "unmatched", str(pairs))
# One word of a two-word line permuted: the line still pairs on its other word, and the permuted word is
# `other` + the `anagram` sub-bucket (the letter multiset matches, the sequence does not).
got = partial_reversal.classify_pair((lexical.normalize("كتاب"), lexical.normalize("مدرسة")),
                                     (lexical.normalize("بتاك"), lexical.normalize("مدرسة")))
pairs = got["pairs"]
check("anagram: class is other", pairs[0]["class"] == "other", str(pairs))
check("anagram: flagged when the multiset matches", pairs[0]["anagram"] is True, str(pairs))
check("anagram: counted once", partial_reversal.tally(pairs)["anagram"] == 1,
      str(partial_reversal.tally(pairs)))

# ---- 6. the run is the segment reversed: the letters are still judged -----------------------------
# The reader returns the words in the opposite order with the LETTERS intact: the word-order position is
# `segment-order`'s, and this rule must report zero reversed letters — not three.
got, stats = run(f"{C} {B} {A}")
check("reverse order: letters are clean", got["counts"]["letter-reversed"] == 0, str(got["counts"]))
check("reverse order: all three same", got["counts"]["same"] == 3, str(got["counts"]))
check("reverse order: nothing left unjudged", got["words_judged"] == 3, str(got["words_judged"]))
check("reverse order: alignment is reverse",
      partial_reversal.align((NC, NB, NA), (NA, NB, NC))[1] == "reverse")
# ... and the same reading with every word reversed as well: three letter-reversed words.
got, stats = run(f"{NA[::-1]} {NB[::-1]} {NC[::-1]}")
check("reverse order and letters: three reversed", got["counts"]["letter-reversed"] == 3,
      str(got["counts"]))
check("reverse order and letters: the WORDS are in order, only the letters are not",
      partial_reversal.align((NA[::-1], NB[::-1], NC[::-1]), (NA, NB, NC))[1] == "same")

# ---- 7. a permutation that is neither: pairs nothing, accuses nobody ------------------------------
# Two words swapped: the line still pairs on the third, no word is accused of reversal, and the two it cannot
# account for are `other` — never `letter-reversed`, and never silently dropped.
partial = partial_reversal.classify_pair((NA, NB, NC), (NB, NA, NC))
classes = [p["class"] for p in partial["pairs"]]
check("permuted: one word pairs, two are other", classes == ["other", "other", "same"], str(classes))
check("permuted: none reversed", partial_reversal.tally(partial["pairs"])["letter-reversed"] == 0,
      str(partial_reversal.tally(partial["pairs"])))
check("unrelated line: nothing pairs at all",
      partial_reversal.classify_pair((NA, NB), (NC, NC))["alignment"] == "none",
      str(partial_reversal.classify_pair((NA, NB), (NC, NC))))

# ---- 8. a segment with no reader twin: counted, not accused ---------------------------------------
out, stats = partial_reversal.evaluate({"r": "نصٌّ آخر تمامًا"}, VOCAB, reference(line(A, B, C)))
check("unmatched: no reader row", out == {} or out["r"]["words_judged"] == 0, str(out))
check("unmatched: one pair counted", stats["pairs_unmatched"] == 1, str(stats))
check("unmatched: no reversed word", stats["letter-reversed"] == 0, str(stats))

# ---- 9. vacuity: a reader that read nothing has no ratio -------------------------------------------
check("vacuity: ratio is null", partial_reversal.ratio(0, 0) is None, str(partial_reversal.ratio(0, 0)))
check("vacuity: a judged zero is a zero", partial_reversal.ratio(0, 4) == 0.0,
      str(partial_reversal.ratio(0, 4)))

# ---- 10. the guards the review added, each one a control on the fix -------------------------------
check("align refuses a length mismatch", partial_reversal.align((NA,), (NA, NB, NC))[:2] == ((), "none"),
      str(partial_reversal.align((NA,), (NA, NB, NC))))
got, stats = run_on(f"{A} {A}", A, A)
check("a mirror run is counted, not dropped", stats["mirror_runs"] == 1 and got["words_judged"] == 0,
      f"stats={ {k: v for k, v in stats.items() if 'mirror' in k} } got={got['words_judged']}")
# A reader with no run at all still gets a row, with a null ratio — absence is not a zero.
# A reading with no Arabic run at all (Latin only) is the reader that produced nothing to pair.
out, stats = partial_reversal.evaluate({"r": "nothing here"}, VOCAB, reference(line(A, B, C)))
check("a reader without runs still has a row", "r" in out and out["r"]["ratio"] is None, str(out))
check("a reader without runs is counted", stats["readers_without_runs"] == 1, str(stats))

# ---- 11. the reference is mandatory ----------------------------------------------------------------
out, stats = partial_reversal.evaluate({"r": f"{A} {B} {C}"}, VOCAB, None)
check("no geometry: nothing judged", out == {} and stats["reference"] == "absent", str(stats))

print(f"\n{passed} checks passed")
