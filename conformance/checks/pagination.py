"""TXT-7 — the running header/footer (`/Artifact` with `/Type /Pagination`) is excluded from the comparison,
and its own text is checked by the same exact match.

What the rule allows, no more:
  · only text drawn inside an `/Artifact` block **typed** `/Pagination` is furniture. The classification is
    the one classifier of the gate (`conformance.pdfops.marked_kind`); a bare `/Artifact`, an untyped one,
    or a `/Pagination` block that is not inside `/Artifact` is NOT excluded. There is no word list here and
    no page position: a header is furniture because the file marks it so — not because it sits at the top.
  · only the RUNNING header/footer: a `/Artifact /Pagination` sequence whose text (page-number-only tokens
    removed) appears on ONE page only is kept in the comparison (`allowed_blocks` / `held_blocks`). A block
    that is only the page number is allowed — the number differs per page by design. This is the rule the
    standard's word «المتكرران» asks for; it is stated in `docs/checker-v0/pagination-rule.md`.
  · "excluded" is COUNTED and, on its own, it never makes a reading exact: `exact` is granted only when the
    excess (what the reader carries beyond the reference, in order) equals the user's header/footer
    reference told to us (`furniture_text`). Without that reference a file with furniture is NOT JUDGED —
    never exact, never PASS (CHK-2, AGT-6).
  · a real paragraph marked `/Artifact` (typed or bare) is caught by name: its words are in the reference,
    are absent from the file's tagged text, and are present inside an `/Artifact` sequence. The check names
    them, and the page they were found on.

What is NOT claimed: which occurrence of a character belongs to the header. The predicate is an existence
statement over character multisets — it asks whether removing exactly the artifact's characters yields the
reference, and the token sequence fixes the word order the characters must keep.
"""
from collections import Counter

from . import metrics


_DIGITS = frozenset("0123456789٠١٢٣٤٥٦٧٨٩")


def blocks(scan: dict) -> dict:
    """{page_no: [{'kind': 'pagination'|'artifact', 'text': str}]} — every /Artifact sequence the scan read."""
    return {int(k): list(v) for k, v in (scan.get("artifact_blocks") or {}).items()}


def block_key(text: str) -> str:
    """The block's text with the page number alone removed (a digit-only token is not part of the text).

    TXT-7 excludes «the running header/footer»; the page number inside it changes every page and is not what
    makes it running. `2 الحرف المقلوب — تقرير إثبات` and `5 الحرف المقلوب — تقرير إثبات` share the key
    `الحرف المقلوب — تقرير إثبات`. A block that is ONLY the number keys to ''.
    """
    return " ".join(w for w in metrics.N(text).split() if not all(ch in _DIGITS for ch in w))


def _pages_of(scan: dict) -> dict:
    """{key: set(pages)} over the `/Artifact /Pagination` blocks."""
    pages: dict = {}
    for page, items in blocks(scan).items():
        for b in items:
            if b["kind"] != "pagination":
                continue
            pages.setdefault(block_key(b["text"]), set()).add(page)
    return pages


def allowed_blocks(scan: dict) -> dict:
    """{page_no: [text]} — the `/Artifact /Pagination` blocks TXT-7 may exclude, and only those.

    The rule added to the check (the standard excludes «the running header/footer» — the REPEATED one):
    a pagination block whose key (`block_key`) appears on ONE page only is not running — a text drawn once
    is kept in the comparison (the `held` list names it). A block whose key is empty (the page number
    alone) is always allowed: the number differs per page by design.
    """
    pages = _pages_of(scan)
    out: dict = {}
    for page, items in blocks(scan).items():
        for b in items:
            if b["kind"] != "pagination":
                continue
            key = block_key(b["text"])
            if key == "" or len(pages.get(key, ())) >= 2:
                out.setdefault(page, []).append(b["text"])
    return out


def held_blocks(scan: dict) -> list:
    """[(page, text)] — /Artifact /Pagination blocks NOT excluded: their text is drawn on one page only."""
    pages = _pages_of(scan)
    out = []
    for page, items in sorted(blocks(scan).items()):
        for b in items:
            if b["kind"] == "pagination" and block_key(b["text"]) and len(pages.get(block_key(b["text"]), ())) < 2:
                out.append((page, b["text"]))
    return out


def raw_pages(scan: dict) -> dict:
    """{page_no: the decoded /Artifact /Pagination text of that page, in content order} (before the rule)."""
    return {int(k): v for k, v in (scan.get("pagination") or {}).items()}


def page_texts(scan: dict) -> dict:
    """{page_no: the EXCLUDED /Artifact /Pagination text of that page} — allowed blocks only (see allowed_blocks)."""
    if "artifact_blocks" not in scan:              # a scan made before blocks existed: no rule to apply
        return raw_pages(scan)
    return {p: " ".join(ts) for p, ts in allowed_blocks(scan).items()}


def artifact_pages(scan: dict) -> dict:
    """{page_no: text of EVERY /Artifact block} — typed or bare (for `pagination-content`)."""
    if "artifact_blocks" not in scan:
        return raw_pages(scan)
    out: dict = {}
    for page, items in blocks(scan).items():
        texts = [b["text"] for b in items]
        if texts:
            out[page] = " ".join(texts)
    return out


def bag(scan: dict) -> Counter:
    """The character multiset (non-space) the EXCLUDED /Artifact /Pagination shows draw, the whole document."""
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
    """One line a human can review: what was excluded, page by page, in its own text — and what was held."""
    pages = page_texts(scan)
    held = held_blocks(scan)
    parts = []
    for page in sorted(pages):
        text = metrics.N(pages[page])
        parts.append(f"p{page} «{text[:60]}»" + ("…" if len(text) > 60 else ""))
    head = " · ".join(parts[:limit])
    if len(parts) > limit:
        head += f" · … {len(parts) - limit} more page(s)"
    if not parts:
        head = "no /Artifact /Pagination text in the file — nothing was excluded"
    if held:
        shown = ", ".join(f"p{p} «{metrics.N(t)[:40]}»" for p, t in held[:limit])
        head += (f" · held (drawn on one page only — not «running», kept in the comparison): {shown}"
                 + (f" · … {len(held) - limit} more" if len(held) > limit else ""))
    return head


def content_in_artifacts(scan: dict, truth_text: str, limit: int = 12) -> list:
    """Reference words that live in the file only inside `/Artifact` text — typed OR bare.

    A real paragraph tagged as decoration is a defect TXT-7 names: its words are in the reference, they are
    absent from the file's TAGGED text (the text with an MCID), and they are present in an `/Artifact`
    sequence. That is read from EVERY `/Artifact` block (`artifact_pages`), not only `/Type /Pagination`:
    a paragraph in a bare `/Artifact` is the same defect with the type left off.
    The structure's own text comes out character-reversed for RTL runs (Chrome writes visual order), so a
    word counts as present in either direction.

    Returns [{'word', 'page'}]; empty is the clean state.
    """
    pages = artifact_pages(scan)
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
