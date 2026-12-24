"""copied-words — do the words a reader copies match the words the author separated, page by page?

A lost or an added space leaves every letter in place, so a check that compares letters, or one that joins the
reader's pieces with a space, cannot see it (measured 2026-12-23: PDFium pasted «الصحيحمقابل» and no check
named it). This compares WORDS, in both directions, without caring about order (readers order a table or a
mixed line differently, and that is another check's question):

  glued     the reader has a word the source does not, and it is exactly two or more source words it lacks
  split     the source has a word the reader lacks, and the reader has its pieces
  moved     two words were read as two other words with the same letters: a space moved inside them
  boundary  a glued word whose every join is between two scripts (Arabic · Latin · digit). Readers other than
            PDFium join these as a habit; it is counted and shown apart, never hidden.
  recombined  words are missing AND other words appeared, and no rule above pairs them: a join and a cut that hand
            each other the other's words, or a phrase copied in another arrangement. One word read with its letters in
            another order is not one — unless its letters are all Arabic (U+0621–U+064A; harakat, digits and brackets
            written onto the word are not letters): «js.pdf» for «pdf.js» is a reader reordering a run, «عمل» for «علم»
            is another word.
  count     the page has a different number of words and none of the above names why.
The last two are asked of the strict reader only (`page_findings(..., strict=True)`).

A word here is a run between white space, reduced to its letters, marks and digits: punctuation moves from side
to side between readers and is not what this asks about. NOT seen: a word a reader drops or garbles without
joining or cutting it (the copy-fidelity checks own that), and punctuation that loses or gains a space.

One definition for the repository gate (scripts/copied_words.py, source = the rendered pages) and for the
certificate (source = the truth text).
"""
import re
import unicodedata
from collections import Counter

KINDS = ("glued", "split", "moved", "recombined", "count", "boundary")
#: MuPDF copies an Arabic-Indic number of two digits or more reversed (measured: 45 of 45 in the report). It is its
#: own defect with its own guard (`scripts/test_label_position.py`), not a matter of word boundaries.
REVERSES_DIGITS = ("mupdf",)
ARABIC_NUMBER = re.compile("[\u0660-\u0669]{2,}")
PURE_ARABIC = re.compile("[\u0621-\u064a]+\\Z")


def purely_arabic(word: str) -> bool:
    """The word has letters and every one is in U+0621–U+064A: «عَلِمَ» and «علم2» are Arabic words, «146» is not."""
    letters = "".join(ch for ch in word if unicodedata.category(ch)[0] == "L")
    return bool(PURE_ARABIC.match(letters))


def keys(text: str) -> list[str]:
    """The words of one text, in order: NFKC, format controls removed, letters/marks/digits kept."""
    text = "".join(ch for ch in unicodedata.normalize("NFKC", text or "") if unicodedata.category(ch) != "Cf")
    out = []
    for chunk in text.split():
        key = "".join(ch for ch in chunk if unicodedata.category(ch)[0] in "LMN")
        if key:
            out.append(key)
    return out


def as_read(reader: str, page: str) -> str:
    """A reader's page text with the one defect that is not a word boundary turned back."""
    if reader in REVERSES_DIGITS:
        return ARABIC_NUMBER.sub(lambda match: match.group(0)[::-1], page)
    return page


def script_of(word: str, last: bool = False) -> str:
    """The script at one end of a word: arabic · latin · digit · other. Marks take their letter's script."""
    for ch in (reversed(word) if last else word):
        category = unicodedata.category(ch)
        if category[0] == "M":
            continue
        if category == "Nd":
            return "digit"
        name = unicodedata.name(ch, "")
        return "arabic" if name.startswith("ARABIC") else "latin" if name.startswith("LATIN") else "other"
    return "other"


def _cover(word: str, pool: Counter, pieces: int = 0, dead: set | None = None) -> list[str] | None:
    """`word` as two or more words of `pool`, each used no more often than the pool holds it; or None."""
    dead = set() if dead is None else dead
    if (word, pieces > 0) in dead:
        return None
    for length in range(len(word), 0, -1):
        head = word[:length]
        if pool[head] <= 0 or (length == len(word) and not pieces):
            continue
        if length == len(word):
            return [head]
        pool[head] -= 1
        tail = _cover(word[length:], pool, pieces + 1, dead)
        pool[head] += 1
        if tail:
            return [head] + tail
    dead.add((word, pieces > 0))
    return None


def _take(pool: Counter, words) -> None:
    for word in words:
        pool[word] -= 1


def compare_words(source: list[str], read: list[str]) -> list[tuple[str, str]]:
    """[(kind, description)] for one page: how the reader's word boundaries differ from the source's."""
    return _compare(source, read)[0]


def _compare(source: list[str], read: list[str]) -> tuple[list[tuple[str, str]], Counter, Counter]:
    """(findings, source words nothing accounts for, read words nothing accounts for)."""
    missing = Counter(source) - Counter(read)          # the source has it, the reader lacks it
    extra = Counter(read) - Counter(source)            # the reader has it, the source does not
    found = []
    for word in sorted(extra.elements(), key=lambda w: (-len(w), w)):
        parts = _cover(word, missing) if extra[word] > 0 else None
        if parts:
            _take(missing, parts)
            extra[word] -= 1
            joins = zip(parts, parts[1:])
            boundary = all(script_of(a, last=True) != script_of(b) for a, b in joins)
            found.append(("boundary" if boundary else "glued", " + ".join(parts)))
    for word in sorted(missing.elements(), key=lambda w: (-len(w), w)):
        parts = _cover(word, extra) if missing[word] > 0 else None
        if parts:
            _take(extra, parts)
            missing[word] -= 1
            found.append(("split", "%s = %s" % (word, " | ".join(parts))))
    # a space that MOVED: «ab cd» read as «a bcd» is neither a join nor a cut of any one word
    pairs = {}
    words = sorted((+missing).elements())
    for i, a in enumerate(words):
        for j, b in enumerate(words):
            if i != j:
                pairs.setdefault(a + b, (a, b))
    words = sorted((+extra).elements())
    for i, c in enumerate(words):
        for j, d in enumerate(words):
            hit = pairs.get(c + d) if i != j else None
            if hit and extra[c] and extra[d] and missing[hit[0]] and missing[hit[1]] and c not in hit:
                _take(extra, (c, d))
                _take(missing, hit)
                found.append(("moved", "%s | %s = %s | %s" % (hit + (c, d))))
    return found, +missing, +extra


def page_findings(source: list[str], read: list[str], strict: bool = False) -> list[tuple[str, str]]:
    """`compare_words`, plus — for the reader held to zero — what is left unexplained, and the page's word count."""
    found, missing, extra = _compare(source, read)
    if not strict:
        return found
    for word in list(missing.elements()):
        if purely_arabic(word):
            continue
        twin = next((other for other in extra.elements() if sorted(other) == sorted(word)), None)
        if twin:
            missing[word] -= 1
            extra[twin] -= 1
    if +missing and +extra:
        found.append(("recombined", "%s → %s" % (" ".join(sorted((+missing).elements())),
                                                 " ".join(sorted((+extra).elements())))))
    if not found and len(read) != len(source):
        found.append(("count", "%d word(s) read, %d in the source" % (len(read), len(source))))
    return found


def compare_pages(source_pages: list[str], read_pages: list[str],
                  strict: bool = False) -> list[tuple[int, str, str]]:
    """[(page number, kind, description)]. A page count that differs is refused: pages are what is compared."""
    if len(source_pages) != len(read_pages):
        raise ValueError("the source has %d page(s), the reader %d" % (len(source_pages), len(read_pages)))
    return [(number, kind, what)
            for number, (source, read) in enumerate(zip(source_pages, read_pages), 1)
            for kind, what in page_findings(keys(source), keys(read), strict)]
