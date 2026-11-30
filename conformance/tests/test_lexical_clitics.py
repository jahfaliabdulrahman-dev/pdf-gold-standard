#!/usr/bin/env python3
"""PR-7 — the declared clitic rule, tested on synthetic words from the shipped lexicon.

Assignment condition أ: unit tests with made-up words (never owner text) covering
  a prefix · a prefix + «ال» · «لل» · a suffix · both · a two-letter stem refused · a reversed word with a prefix.

Two structural guards ride along, because the prefix set is GENERATED and a generator can drift:
  · `prefixes-match-the-declaration` — the generated set equals the assignment's literal list in BOTH
    directions (nothing added, nothing dropped), and the wrong lam forms are absent;
  · `suffixes-longest-first` — the declared tie-break is the shipped order.

The words are asserted to be in the lexicon (or not) INSIDE the test, so a word that falls out of a future
lexicon makes the test fail loudly instead of silently measuring the wrong thing.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))

from conformance.checks import lexical                    # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


V = lexical.lexicon()
N = lexical.normalize


def known(word):
    """The rule as MEASURED — `allow_clitics=True`. The shipped judgement is the other variant, tested below."""
    return lexical.is_known(N(word), V, allow_clitics=True)


# ---- the shipped decision: the route exists, is tested, and is OFF in the judgement -------------------
check("shipped-default-route", lexical.is_known(N("وبمدرسه"), V) == (False, "none"),
      str(lexical.is_known(N("وبمدرسه"), V)))
check("shipped-default-constant", lexical.CLITIC_ROUTE is False, str(lexical.CLITIC_ROUTE))
check("shipped-validity-ignores-clitics", lexical.validity("وبمدرسه", V)["known_clitic"] == 0,
      str(lexical.validity("وبمدرسه", V)))
check("measured-variant-counts-clitics",
      lexical.validity("وبمدرسه", V, allow_clitics=True)["known_clitic"] == 1)


# ---- the fixture words are real lexicon entries (asserted here, not assumed) --------------------------
for w in ("مدرسه", "كتاب", "تقليد"):
    check(f"fixture-in-lexicon:{w}", N(w) in V, "the fixture word is not in the shipped lexicon")

# 1 · prefix only: وب + مدرسه
check("prefix", known("وبمدرسه") == (True, "clitic"), str(known("وبمدرسه")))
check("prefix:not-exact", N("وبمدرسه") not in V, "the fixture is already an exact entry, so it tests nothing")

# 2 · prefix + «ال»: وبال + مدرسه
check("prefix+article", known("وبالمدرسه") == (True, "clitic"), str(known("وبالمدرسه")))
check("prefix+article:not-exact", N("وبالمدرسه") not in V, "the fixture is already an exact entry")

# 3 · «لل» = ل + ال (the article restored by the ellipsis, not a separate prefix)
check("lam-lam:not-exact", N("للتقليد") not in V, "the fixture is already an exact entry, so it proves nothing")
check("lam-lam", known("للتقليد") == (True, "clitic"), str(known("للتقليد")))

# 4 · suffix only: كتاب + هم
check("suffix", known("كتابهم") == (True, "clitic"), str(known("كتابهم")))
check("suffix:not-exact", N("كتابهم") not in V, "the fixture is already an exact entry")

# 5 · both: وب + كتاب + هم
check("prefix+suffix", known("وبكتابهم") == (True, "clitic"), str(known("وبكتابهم")))
check("prefix+suffix:not-exact", N("وبكتابهم") not in V, "the fixture is already an exact entry")

# 6 · a two-letter stem is refused: a word whose only cut leaves two letters, and which is not exact
TWO = next((w for w in ("وقد", "وما", "وفم", "وله", "بهو") if N(w) not in V and N(w)[1:] in V), None)
check("two-letter:fixture-exists", TWO is not None, "no fixture word with a two-letter stem and a real stem")
if TWO:
    check("two-letter:refused", known(TWO) == (False, "none"), f"{TWO} -> {known(TWO)}")
    check("two-letter:stem-is-real", N(TWO)[1:] in V, "the fixture stem is not a lexicon word, so nothing refused")

# 7 · a reversed word whose reverse needs a prefix: the reader stores the letters backwards
REV = N("وبمدرسه")[::-1]
check("reversed+clitic", known(REV) == (True, "reversed_clitic"), str(known(REV)))
check("reversed+clitic:not-exact-either-way", N(REV) not in V and N(REV)[::-1] not in V,
      "the fixture is known without the clitic rule, so it tests nothing")

# 8 · negative control: shaped Arabic, no lexicon stem on any route
check("negative", known("وزقنبط") == (False, "none"), str(known("وزقنبط")))

# 9 · `exact` wins over stripping: a folded ta-marbuta word must not be relabelled
check("exact-first", known("مدرسه") == (True, "exact"), str(known("مدرسه")))

# ---- structural guards -------------------------------------------------------------------------------
# The litteral list the assignment declares, with the lam-elision spelled out: one prefix + optional «ال»,
# «ال» alone excluded, «لل» the form of ل+ال. Generation is allowed only if it equals this, both ways.
ONE = ("و", "ف", "ب", "ك", "ل")
TWO_BASES = ("وب", "ول", "وك", "فب", "فل", "فك")
DECLARED = set(ONE) | set(TWO_BASES) | {"وال", "فال", "بال", "كال", "لل"} | \
           {"وبال", "ولل", "وكال", "فبال", "فلل", "فكال"}
check("prefixes-match-the-declaration", set(lexical.PREFIXES) == DECLARED,
      f"added={sorted(set(lexical.PREFIXES) - DECLARED)} dropped={sorted(DECLARED - set(lexical.PREFIXES))}")
check("prefixes-no-duplicates", len(lexical.PREFIXES) == len(set(lexical.PREFIXES)), str(lexical.PREFIXES))
for wrong in ("لال", "ولال", "فلال", "ال"):
    check(f"prefixes-absent:{wrong}", wrong not in lexical.PREFIXES, "a non-word or the bare article is a prefix")
check("prefixes-longest-first",
      list(lexical.PREFIXES) == sorted(set(lexical.PREFIXES), key=lambda p: (-len(p), p)), str(lexical.PREFIXES))
check("suffixes-are-the-declared-ten", set(lexical.SUFFIXES) ==
      {"ه", "ها", "هم", "هما", "هن", "ك", "كم", "كن", "نا", "ي"}, str(sorted(lexical.SUFFIXES)))
check("suffixes-longest-first", list(lexical.SUFFIX_ORDER) ==
      sorted(lexical.SUFFIXES, key=lambda s: (-len(s), s)), str(lexical.SUFFIX_ORDER))

# ---- validity() shape: the count is added, and known never double-counts ------------------------------
sample = "وبمدرستهم كتابهم للمدرسه وزقنبط"
v = lexical.validity(sample, V)
check("validity:keys", set(v) == {"runs", "known", "ratio", "reversed", "known_clitic", "lam_alef"}, str(sorted(v)))
check("validity:known-is-a-count", 0 <= v["known"] <= v["runs"], str(v))
check("validity:clitic-not-above-known", v["known_clitic"] <= v["known"], str(v))
check("validity:ratio-is-known-over-runs",
      v["ratio"] == (round(v["known"] / v["runs"], 4) if v["runs"] else 0.0), str(v))
empty = lexical.validity("", V)
check("validity:empty-has-the-same-keys", set(empty) == set(v), str(sorted(empty)))
check("validity:empty-is-zero", empty["runs"] == 0 and empty["known"] == 0 and empty["known_clitic"] == 0,
      str(empty))

print()
if fails:
    print(f"LEXICAL CLITICS FAILED — {fails}")
    raise SystemExit(1)
print("LEXICAL CLITICS PASSED — the declared rule, its literal prefix list, and its attempt order")
