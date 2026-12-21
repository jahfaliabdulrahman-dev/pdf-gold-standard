"""TXT-7 — the running header/footer (`/Artifact` with `/Type /Pagination`) is excluded from the comparison,
and its own text is checked by the same exact match.

What the rule allows, no more:
  · only text drawn inside an `/Artifact` block **typed** `/Pagination` is furniture. The classification is
    the one classifier of the gate (`conformance.pdfops.marked_kind`); a bare `/Artifact`, an untyped one,
    or a `/Pagination` block that is not inside `/Artifact` is NOT excluded. There is no word list here and
    no page position: a header is furniture because the file marks it so — not because it sits at the top.
  · "excluded" is COUNTED. The reader's words must equal the reference words in order (a token-subsequence
    of the reader's reading), and the characters left over — multiset of the reader's non-space characters
    minus the reference's — must be exactly the characters the `/Artifact /Pagination` shows draw: not one
    more (a real paragraph tagged as furniture leaves a larger multiset -> fails) and not one less (a header
    the reader dropped -> fails). Identical characters may sit anywhere in the reading: readers place the
    running head where they place it. Removing exactly those characters anywhere leaves `N(truth)` — which
    is what "excluded from the comparison" means.
  · the header/footer text is then checked ON ITS OWN, by the same exact match, against a reference text the
    user supplies (`furniture_text`). Without that reference the result is `not checked` — never `pass`
    (CHK-2, AGT-6): the characters a reader loses from the furniture are not "checked" just because the
    rest of the document matched.
  · a real paragraph marked `/Artifact /Pagination` is caught by name: its words are in the reference, are
    absent from the file's tagged text, and are present inside the pagination text. The check names them,
    and the page they were found on.

What is NOT claimed: which occurrence of a character belongs to the header. The predicate is an existence
statement over character multisets — it asks whether removing exactly the artifact's characters yields the
reference, and the token sequence fixes the word order the characters must keep.
"""
from collections import Counter

from . import metrics


def page_texts(scan: dict) -> dict:
    """{page_no: the decoded /Artifact /Pagination text of that page, in content order}."""
    return {int(k): v for k, v in (scan.get("pagination") or {}).items()}


def bag(scan: dict) -> Counter:
    """The character multiset (non-space) the /Artifact /Pagination shows draw, the whole document."""
    return Counter(ch for text in page_texts(scan).values() for ch in text if not ch.isspace())


def _nonspace(text: str) -> Counter:
    return Counter(ch for ch in text if not ch.isspace())


def _is_subsequence(needle: list, haystack: list) -> bool:
    """True when `needle` appears in `haystack` in order (not necessarily contiguously)."""
    i = 0
    n = len(needle)
    for item in haystack:
        if i < n and item == needle[i]:
            i += 1
    return i == n


def strip_check(reading: str, truth_text: str, bag_: Counter) -> dict:
    """Does `reading` equal `truth_text` once the `/Artifact /Pagination` characters are excluded?

    Returns {'ok', 'short', 'extra', 'ordered'}: `short` are furniture characters the reading does not carry
    beyond the truth, `extra` are characters the reading carries that the furniture does not account for.
    The multiset difference is computed after `metrics.N` on both sides, so it is the one normalization the
    standard defines — nothing else is folded.
    """
    out_n, truth_n = metrics.N(reading), metrics.N(truth_text)
    delta = _nonspace(out_n) - _nonspace(truth_n)
    short = bag_ - delta
    extra = delta - bag_
    ordered = _is_subsequence(truth_n.split(), out_n.split())
    return {"ok": not short and not extra and ordered,
            "short": short, "extra": extra, "ordered": ordered}


def _embedding(reading: str, truth_text: str) -> tuple[list, bool]:
    """The words the reader carries beyond the reference, in order, and whether the reference was found.

    Greedy left-to-right embedding of the reference words in the reader's words: every reference word is
    matched to the earliest reader word that equals it, and what is left over is the reader's excess — once
    the exclusion holds, that excess is the header/footer reading, in the reader's own order. A reader that
    did not carry every reference word in order leaves `found=False` and the leftover is not furniture.
    """
    out_tokens = metrics.N(reading).split()
    truth_tokens = metrics.N(truth_text).split()
    i, rest = 0, []
    for token in out_tokens:
        if i < len(truth_tokens) and token == truth_tokens[i]:
            i += 1
        else:
            rest.append(token)
    return rest, i == len(truth_tokens)


def furniture_check(reading: str, truth_text: str, furniture_text: str, bag_: Counter) -> dict:
    """The header/footer text alone, by the same exact match, against the user's reference.

    Only meaningful when the exclusion itself holds (the reading is the reference plus exactly the
    /Artifact /Pagination characters): then the excess is the header/footer as the reader read it, and it
    must equal the reference after `N` — word for word, in order. A reader that read one letter in the
    footer swapped has the same character multiset (so the exclusion still holds) and fails HERE: the
    excessive text is not the reference. When the reading is not exact after exclusion, ok is None —
    «not judged» — because the header/footer cannot be told apart from the other differences (never pass).
    """
    stripped = strip_check(reading, truth_text, bag_)
    if not stripped["ok"]:
        return {"ok": None, "same_multiset": None, "ordered": None,
                "detail": "not judged — the reader's text is not the reference after the exclusion"}
    rest, found = _embedding(reading, truth_text)
    excess = metrics.N(" ".join(rest))
    same = _nonspace(excess) == bag_
    equals = excess == metrics.N(furniture_text)
    return {"ok": bool(found and same and equals), "same_multiset": same, "ordered": equals,
            "detail": "" if (found and same and equals) else
            f"the header/footer read is «{excess[:60]}»"}


def excluded_report(scan: dict, limit: int = 6) -> str:
    """One line a human can review: what was excluded, page by page, in its own text."""
    pages = page_texts(scan)
    if not pages:
        return "no /Artifact /Pagination text in the file — nothing was excluded"
    parts = []
    for page in sorted(pages):
        text = metrics.N(pages[page])
        parts.append(f"p{page} «{text[:60]}»" + ("…" if len(text) > 60 else ""))
    head = " · ".join(parts[:limit])
    if len(parts) > limit:
        head += f" · … {len(parts) - limit} more page(s)"
    return head


def content_in_artifacts(scan: dict, truth_text: str, limit: int = 12) -> list:
    """Reference words that live in the file only inside /Artifact /Pagination text.

    A real paragraph tagged as decoration is a defect TXT-7 names: its words are in the reference, they are
    absent from the file's TAGGED text (the text with an MCID), and they are present in the pagination text.
    The structure's own text comes out character-reversed for RTL runs (Chrome writes visual order), so a
    word counts as present in either direction.

    Returns [{'word', 'page'}]; empty is the clean state.
    """
    pages = page_texts(scan)
    if not pages:
        return []
    tagged = "\n".join(v for k, v in scan.get("text", {}).items() if k[1] >= 0)
    tagged_words = set(metrics.N(tagged).split())
    tagged_words |= {w[::-1] for w in tagged_words}
    truth_words = set(metrics.N(truth_text).split())
    out = []
    seen = set()
    for page in sorted(pages):
        for word in metrics.N(pages[page]).split():
            if len(word) < 2:
                continue
            if word in tagged_words:
                continue
            # the structure's text is visual order: name the word by the form the reference carries
            logical = word if word in truth_words else (word[::-1] if word[::-1] in truth_words else None)
            if logical is None or logical in seen:
                continue
            seen.add(logical)
            out.append({"word": logical, "page": page})
            if len(out) >= limit:
                return out
    return out
