"""Lexical validity — do the readers' words exist in Arabic, or are they only shaped like Arabic?

The measured problem this answers (owner's review, 2026-11-23): two files with the SAME structural fact — a
/ToUnicode map that covers none of the drawn codes — have opposite realities. In one, the readers infer the
letters from the embedded font and return real words; in the other they return letters that are individually
correct and lexically nonexistent ("إضدب مدب اةعدب…"). A structural scan cannot tell them apart; the words can.

Method, deterministic and declared:
  · each reader's text is split into Arabic-letter runs of ≥3 letters (digits and Arabic punctuation are not
    letters, so «٢٠٢٦» is not a word);
  · a run counts as known when it is in the lexicon, or when its reverse is (a visual-order run reads
    backwards, and that is a different signal's finding — here it is evidence the letters are real), or when
    clitic stripping reaches a lexicon word (PR-7, below);
  · normalization: arafix's presentation-form fold, then diacritics/tatweel removed and the hamza/alef,
    ya, ta-marbuta and waw/ya-hamza variants folded;
  · the ratio is `known / runs` — never printed as a percentage in a report (the assignment's rule), only
    as counts.

The lexicon is the Wikipedia Arabic 50k list (arwiki-2022-08-29, written prose): CC-BY-SA for the
content and MIT for the list repository — open, attributed in `data/LICENSE-ar_words.txt`. It replaces
the FrequencyWords/OpenSubtitles 50k list (spoken subtitles), which stays in the tree as the PR-2
baseline (`BASELINE_DATA`) so the comparison can be re-run; the decision and the measured table are in
`docs/checker-v0/08-pr2-evidence-2026-11-24.md`. The script that builds it is
`scripts/build_wiki_lexicon.py` (pinned source commit and both sha256 digests).

This is a LEXICON, not a language model: a correct document full of proper nouns and dialect will score lower,
which is why the threshold is derived from measured sets and why a failing majority — never one reader — is
what raises the file.

CLITIC STRIPPING (PR-7) — declared before it was measured, and NOT tuned after.
It is also NOT the shipped judgement: the two-sided gap (worst graded deceptive reader vs best graded sound
reader) is 0.142 without the route and 0.106 with it, so the wider gap ships and `CLITIC_ROUTE` is False. The
route stays here, tested, callable as `is_known(..., allow_clitics=True)` for measurement — and the numbers that
keep it off are in `docs/checker-v0/measurements/pr7/README.md`.

  An Arabic word token carries up to three proclitics and one pronominal enclitic (CAMeL's `prc2` conjunction +
  `prc1` preposition + `prc0` article + `enc0`). The lexicon holds free forms, so «وبمدرستهم» is not a
  dictionary entry even though every one of its parts is real. The rule below is the light-stemming family
  (Larkey/Lucene, Snowball, BAMA — BAMA's own description is «all possible prefix-stem-suffix segmentations»:
  stripping GENERATES candidates, and the lexicon is the judge).

  · PROCLITICS — one prefix, generated as `base` and `base + «ال»`, from
      bases {و, ف, ب, ك, ل} ∪ {وب, ول, وك, فب, فل, فك}.
    «ال» is written with the lam-elision when the base ends in lam: ل+ال → «لل», ول+ال → «ولل», فل+ال → «فلل».
    Bare «ال» is NOT a candidate: the lexicon already holds the definite forms.
  · ENCLITICS — at most ONE, from {ه, ها, هم, هما, هن, ك, كم, كن, نا, ي}.
  · ACCEPTANCE — the candidate stem is at least `MIN_LETTERS` (3) letters AND present in the lexicon as is.
    No repeated stripping; no two-letter stem. «The longest possible prefix» means the longest one that yields
    an acceptable stem: a failed longer prefix does not abandon the word (measured: one run in each of
    `doc:guide` and `doc:najd` — the same run seen by five of the six readers — is reachable only through a
    shorter prefix; `fallback_prefix_runs` in measurements/pr7/lexical-before-after.json).
  · ATTEMPT ORDER — exact → reversed → prefix only → suffix only → prefix + one suffix, all longest-first, then
    the same rule on the reversed key (`reversed_clitic`). Order cannot change `known` (acceptance is yes/no);
    it can change the LABEL, and the label is published, so the overlap is measured and recorded in
    `docs/checker-v0/measurements/pr7/README.md`.
  · The rule runs on the key AFTER `normalize`, so «ة» has already become «ه»: a final «ه» is stripped only when
    what remains is a ≥3-letter lexicon word, the same condition as every other clitic. Consequence, declared:
    «مدرسه» could reach «مدرس», which is why `exact` is tried before any stripping (measured: the overlap
    between the two routes is published, not assumed).

  LIMITS, declared and not papered over: no future «س», no interrogative «أ» (it collides with the root hamza),
  and the enclitic list is the assignment's ten — «ني» and «كما» are absent from it. The rule is one prefix and
  one suffix by construction, so a word carrying two enclitics stays unknown.

  This rule is hand-built because the assignment declares it verbatim; the vendor alternative (Snowball's Arabic
  stemmer, kept alongside the reversed route) is MEASURED in `docs/checker-v0/measurements/pr7/README.md` and is
  a decision for the owner, not a mid-PR swap: measured on the same runs it scores higher on calibration-55 and
  lower on separation, and the two rules give the same derived threshold.
"""
from __future__ import annotations

import gzip
import os
import re
import unicodedata
from functools import lru_cache

from conformance.checks.visual_order import fold, lam_alef

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SHIPPED_DATA = os.path.join(_DATA_DIR, "ar_words_wiki50k.txt.gz")
BASELINE_DATA = os.path.join(_DATA_DIR, "ar_words_50k.txt.gz")
#: Does the judgement USE the clitic route? Decided by measurement, not by preference, and declared before the
#: measurement that decided it (2026-11-30): the two-sided gap — the worst graded deceptive reader against the
#: best graded sound reader — is 0.142 without stripping and 0.106 with it, so the wider gap ships: the route
#: stays in this module, tested and callable for measurement, and is OFF in the judgement. Turning it on is one
#: constant, and measurements/pr7/README.md §١٢ records the numbers that keep it off.
CLITIC_ROUTE = False

MIN_LETTERS = 3

ARABIC_RUN = re.compile(r"[\u0621-\u063A\u0641-\u064A\u066E-\u06D3\u06FA-\u06FF]+")
DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


VARIANT_FOLDS = (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"), ("ة", "ه"),
                 ("ؤ", "و"), ("ئ", "ي"))

# ---- PR-7: the declared clitic rule ---------------------------------------------------------------
# The bases are the assignment's two lists; the article is a suffix of the prefix, not a second prefix.
PREFIX_BASES = ("و", "ف", "ب", "ك", "ل", "وب", "ول", "وك", "فب", "فل", "فك")
SUFFIXES = ("ه", "ها", "هم", "هما", "هن", "ك", "كم", "كن", "نا", "ي")
ARTICLE = "ال"


def with_article(base: str) -> str:
    """`base + «ال»` — with the lam-elision when the base ends in lam: ل→لل, ول→ولل, فل→فلل."""
    return base + "ل" if base.endswith("ل") else base + ARTICLE


#: Longest first, then lexicographic — a deterministic order over a generated set. The unit test's
#: `prefixes-match-the-declaration` pins this generator to the assignment's literal list in BOTH directions
#: (nothing added, nothing dropped), so the spelling rule cannot drift away from what was declared.
PREFIXES: tuple[str, ...] = tuple(sorted({p for base in PREFIX_BASES for p in (base, with_article(base))},
                                         key=lambda p: (-len(p), p)))
#: Longest first, the declared tie-break (the assignment fixed the prefix order and left this one open).
SUFFIX_ORDER: tuple[str, ...] = tuple(sorted(SUFFIXES, key=lambda s: (-len(s), s)))

EXACT, REVERSED, CLITIC, REVERSED_CLITIC = PATHS = ("exact", "reversed", "clitic", "reversed_clitic")
#: Not a path — what `is_known` returns when no route accepts the run. Declared beside the paths so a caller
#: that switches on the label has one place to read the whole vocabulary from.
UNKNOWN = "unknown"


def _fold_letters(word: str) -> str:
    """The letter-variant fold only — the last step of `normalize`, and the whole of a token's key."""
    for src, dst in VARIANT_FOLDS:
        word = word.replace(src, dst)
    return word


def normalize(word: str) -> str:
    """The one normalization — declared above, applied to the text AND to the lexicon at load time."""
    word = fold(word)                            # arafix's fold, through the one wrapper (visual_order.fold)
    word = unicodedata.normalize("NFC", word)
    word = DIACRITICS.sub("", word)
    return _fold_letters(word)


def tokens(text: str) -> list[tuple[str, str]]:
    """[(word as read, its normalised key)] — the ONE tokenisation pipeline.

    `words()` is this function's keys; `segment_order` needs the two forms side by side: the comparison runs on
    the key, and the report's excerpt must quote the word as read (a printed normalised word is not a quote of
    the file). Two pipelines would let an Arabic run mean two things in one report.
    """
    folded = unicodedata.normalize("NFC", fold(text or ""))
    stripped = DIACRITICS.sub("", folded)
    return [(w, _fold_letters(w)) for w in ARABIC_RUN.findall(stripped) if len(w) >= MIN_LETTERS]


@lru_cache(maxsize=2)
def _lexicon(path: str) -> frozenset[str]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return frozenset(normalize(w) for w in fh.read().split("\n") if w)


def lexicon(path: str | None = None) -> frozenset[str]:
    return _lexicon(SHIPPED_DATA if path is None else path)


def words(text: str) -> list[str]:
    """Arabic runs of at least MIN_LETTERS — punctuation, Latin and digits are not words here.

    Tokenising happens AFTER the one normalization (fold → strip tashkeel/tatweel → fold the letter
    variants): cutting first broke every word that carried a mark or a kashida, and turned presentation
    forms into `[]`. The lexicon is normalized the same way at load, so a token and an entry are comparable.
    """
    return [key for _raw, key in tokens(text)]


def prefix_cuts(key: str) -> list[str]:
    """Every declared proclitic the key starts with, longest first, that leaves at least MIN_LETTERS.

    A failed longer prefix does not abandon the word: «the longest POSSIBLE prefix» is the longest one that
    yields an acceptable stem, and the caller tries each candidate against the lexicon.
    """
    return [key[len(p):] for p in PREFIXES if key.startswith(p) and len(key) - len(p) >= MIN_LETTERS]


def suffix_cuts(key: str) -> list[str]:
    """Every declared enclitic the key ends with, longest first, that leaves at least MIN_LETTERS."""
    return [key[: len(key) - len(s)] for s in SUFFIX_ORDER
            if key.endswith(s) and len(key) - len(s) >= MIN_LETTERS]


def via_clitic(key: str, vocab: frozenset[str]) -> bool:
    """prefix only, then suffix only, then prefix + one suffix — the declared attempt order, one route."""
    prefixes = prefix_cuts(key)          # computed once: the same list serves all three attempts
    if any(stem in vocab for stem in prefixes):
        return True
    suffixes = suffix_cuts(key)
    if any(stem in vocab for stem in suffixes):
        return True
    return any(stem in vocab for mid in prefixes for stem in suffix_cuts(mid))


def is_known(key: str, vocab: frozenset[str], allow_clitics: bool = CLITIC_ROUTE) -> tuple[bool, str]:
    """(known?, path) — path is `exact` | `reversed` | `clitic` | `reversed_clitic` | `none`.

    `key` is the normalised word. The path is what `validity()` counts, so every published number can be traced
    to the route that produced it; `none` is returned with False and is never counted.
    """
    if key in vocab:
        return True, EXACT
    if key[::-1] in vocab:
        return True, REVERSED
    if allow_clitics:
        if via_clitic(key, vocab):
            return True, CLITIC
        if via_clitic(key[::-1], vocab):
            return True, REVERSED_CLITIC
    return False, "none"


def validity(text: str, vocab: frozenset[str] | None = None,
             allow_clitics: bool = CLITIC_ROUTE) -> dict:
    """{'runs', 'known', 'ratio', 'reversed', 'known_clitic', 'lam_alef'} for one reader's text.

    `ratio` is a count, not a claim. `known` counts each run once, on the first route that accepts it:
    known = exact + reversed + clitic + reversed_clitic. `reversed` counts every run known through the
    reversed key, with or without stripping (the assignment's definition), and `known_clitic` counts every
    run known through stripping, with or without the reversed key — the two overlap on `reversed_clitic`, and
    `known` never double-counts. `known_clitic` is a measurement field: it does not enter the client report
    or its schema.

    `vocab` is the measurement's one seam: the checker calls it with the shipped lexicon, and the PR-2
    comparison passes the baseline or the candidate set to the same function — one metric, not two.
    """
    runs = words(text)
    n_sure, _n_maybe = lam_alef(text or "")
    if not runs:
        return {"runs": 0, "known": 0, "ratio": 0.0, "reversed": 0, "known_clitic": 0, "lam_alef": int(n_sure)}
    vocab = lexicon() if vocab is None else vocab
    known = back = clitic = 0
    for w in runs:
        found, path = is_known(normalize(w), vocab, allow_clitics)
        if found:
            known += 1
            back += path in (REVERSED, REVERSED_CLITIC)
            clitic += path in (CLITIC, REVERSED_CLITIC)
    return {"runs": len(runs), "known": known, "ratio": round(known / len(runs), 4), "reversed": back,
            "known_clitic": clitic, "lam_alef": int(n_sure)}
