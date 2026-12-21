"""TXT-7 — the header and footer (`/Artifact` with `/Type /Pagination`) are excluded from the comparison,
and their own text is checked on its own by the same exact match.

The standard (draft 0.4, amended 21 Dec 2026, §TXT-7):

    «يُستبعد من المقارنة رأس الصفحة وتذييلها فقط، بشرط أن يكونا موسومين `/Artifact` بنوع `/Pagination`،
    وأن يطابق نصهما وحده نصًّا مرجعيًّا مستقلًّا لهما بالتطابق نفسه. وبلا هذا المرجع لا تُدّعى المطابقة.
    وما يظهر منهما في صفحة واحدة يُذكر في التقرير باسمه وصفحته.»

How the checker reads that, no more:

  · WHICH text is the header/footer is the file's own marking: text drawn inside `/Artifact` blocks typed
    `/Pagination` — the one classifier `conformance.pdfops.marked_kind`, read from the content stream. No
    word list, no page position, and no «repeated only» condition: the single-page case is met by naming it
    in the report, not by holding it back. (The repetition rule of round 2 is gone with the amended text.)
  · THE ONE PREDICATE — `interleave_check`: the reader's words are an INTERLEAVING (shuffle) of the
    reference text's words and the header/footer reference's words — each sequence in its own order, no word
    added and none lost. Decided by the classic dynamic program (`_interleaves`, O(|reference|·|header/footer|)
    states, one row of memory). No greedy embedding and no tie-breaking: a header that starts with the same
    word as the body is an ordinary interleaving, not a special case.
  · TIED TO THE FILE: the header/footer reference's characters (no spaces) must be exactly the characters
    drawn inside `/Artifact /Pagination` — a reference larger or smaller than the marked text is not it.
  · WITHOUT THE REFERENCE there is no exact match: the exclusion alone never grants `exact` (CHK-2, AGT-6).
  · A REAL PARAGRAPH marked `/Artifact` (typed or bare) fails by name (`content_in_artifacts`); so does
    marked text nested inside `/Artifact`, or `/Artifact` nested inside marked text — read from EVERY frame
    of the marked-content stack (`mcid_text.scan["nesting"]`), not only the nearest one.
"""
from collections import Counter

from . import metrics


_DIGITS = frozenset("0123456789٠١٢٣٤٥٦٧٨٩")


def blocks(scan: dict) -> dict:
    """{page_no: [{'kind': 'pagination'|'artifact', 'text': str}]} — every /Artifact sequence the scan read."""
    return {int(k): list(v) for k, v in (scan.get("artifact_blocks") or {}).items()}


def raw_pages(scan: dict) -> dict:
    """{page_no: the decoded /Artifact /Pagination text of that page, in content order}."""
    return {int(k): v for k, v in (scan.get("pagination") or {}).items()}


def page_texts(scan: dict) -> dict:
    """{page_no: the excluded /Artifact /Pagination text of that page} — the same text `raw_pages` reads."""
    return raw_pages(scan)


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
    """The character multiset (non-space) the excluded /Artifact /Pagination shows draw, the whole document."""
    return Counter(ch for text in page_texts(scan).values() for ch in text if not ch.isspace())


def _nonspace(text: str) -> Counter:
    return Counter(ch for ch in text if not ch.isspace())


def _is_digit_token(word: str) -> bool:
    return bool(word) and all(ch in _DIGITS for ch in word)


def _key(text: str) -> str:
    """The block's text with page-number-only words set aside (for the one-page listing only)."""
    return " ".join(w for w in metrics.N(text).split() if not _is_digit_token(w))


def one_page_blocks(scan: dict) -> list:
    """[(page, text)] — /Artifact /Pagination blocks whose text (page-number-only words set aside) is drawn
    on ONE page only.

    Report only: the amended TXT-7 asks that «what of them appears on one page be named in the report with
    its page». It does NOT change the comparison: the block is still excluded when the reference matches it.
    """
    pages: dict = {}
    for page, items in blocks(scan).items():
        for b in items:
            if b["kind"] == "pagination":
                pages.setdefault(_key(b["text"]), set()).add(page)
    out = []
    for page, items in sorted(blocks(scan).items()):
        for b in items:
            if b["kind"] == "pagination":
                k = _key(b["text"])
                if k and len(pages.get(k, ())) == 1:
                    out.append((page, b["text"]))
    return out


def nesting(scan: dict) -> list:
    """[{'page', 'kind', 'text'}] — marked content nested with /Artifact (either way), from the scan.

    `kind` is 'mcid-in-artifact' (a show carrying an /MCID inside an /Artifact sequence) or
    'artifact-in-marked' (an /Artifact sequence opened inside marked content). The chunks of one page and
    kind are joined back into the text that was drawn. Empty is the clean state.
    """
    out = []
    for page, items in sorted((scan.get("nesting") or {}).items()):
        merged: dict = {}
        for item in items:
            merged[item["kind"]] = merged.get(item["kind"], "") + item["text"]
        for kind, text in merged.items():
            out.append({"page": int(page), "kind": kind, "text": text})
    return out


def _interleaves(r: list, t: list, f: list) -> bool:
    """True when `r` is an interleaving (shuffle) of `t` and `f`: each of the two keeps its own order.

    Classic dynamic program. A[i][j] = «r[:i+j] is a shuffle of t[:i] and f[:j]»; the last word of r[:i+j] is
    either t[i-1] (then A[i-1][j]) or f[j-1] (then A[i][j-1]). One row of memory, O(|t|·|f|) time.
    """
    if len(r) != len(t) + len(f):
        return False
    row = [False] * (len(f) + 1)
    row[0] = True
    for j in range(1, len(f) + 1):                      # i = 0: f alone
        row[j] = row[j - 1] and r[j - 1] == f[j - 1]
    for i in range(1, len(t) + 1):
        cur = [False] * (len(f) + 1)
        cur[0] = row[0] and r[i - 1] == t[i - 1]        # j = 0: t alone
        for j in range(1, len(f) + 1):
            k = i + j - 1
            cur[j] = (cur[j - 1] and r[k] == f[j - 1]) or (row[j] and r[k] == t[i - 1])
        row = cur
    return row[len(f)]


def interleave_check(reading: str, truth_text: str, furniture_text: str, bag_: Counter) -> dict:
    """TXT-7's one predicate: are the reader's words a shuffle of the reference's and the header/footer's?

    Returns {'ok', 'chars', 'order', 'detail'}:
      · `chars` — the tie to the file's structure: the header/footer reference's characters (no spaces) are
        exactly the characters drawn inside `/Artifact /Pagination` (`bag_`);
      · `order` — the dynamic program's answer: the reader's word list is an interleaving of the reference's
        words and the header/footer reference's words (both in their own order, nothing extra, nothing lost).
    `ok` is `chars and order`. There is no greedy step anywhere: any ambiguity is decided by searching all
    interleavings, not by taking the first matching word.
    """
    ref_chars = _nonspace(metrics.N(furniture_text))
    chars = ref_chars == bag_
    r = metrics.N(reading).split()
    t = metrics.N(truth_text).split()
    f = metrics.N(furniture_text).split()
    order = _interleaves(r, t, f) if chars else False
    ok = bool(chars and order)
    detail = ""
    if not ok:
        if not chars:
            detail = ("the header/footer reference's characters are not the characters inside "
                      f"/Artifact /Pagination ({sum(ref_chars.values())} vs {sum(bag_.values())})")
        else:
            detail = ("the reader's words are not an interleaving of the reference words and the "
                      f"header/footer reference words ({len(r)} read · {len(t)} reference · {len(f)} header/footer)")
    return {"ok": ok, "chars": chars, "order": order, "detail": detail}


def furniture_check(reading: str, truth_text: str, furniture_text: str, bag_: Counter) -> dict:
    """The header/footer text checked on its own, against the user's independent reference.

    `ok` is True/False by `interleave_check`; None when there is nothing to judge — no /Artifact /Pagination
    text in the file (nothing was excluded) — «not judged», never a silent pass (CHK-2, AGT-6).
    """
    if not bag_:
        return {"ok": None, "chars": None, "order": None,
                "detail": "no /Artifact /Pagination text in the file — nothing was excluded"}
    got = interleave_check(reading, truth_text, furniture_text, bag_)
    return {"ok": got["ok"], "chars": got["chars"], "order": got["order"], "detail": got["detail"]}


def excluded_report(scan: dict, limit: int = 6) -> str:
    """One line a human can review: what was excluded, page by page, in its own text — and what appears on
    one page only (named with its page, as the amended TXT-7 asks; it is still excluded if the reference
    matches it)."""
    pages = page_texts(scan)
    single = one_page_blocks(scan)
    parts = []
    for page in sorted(pages):
        text = metrics.N(pages[page])
        parts.append(f"p{page} «{text[:60]}»" + ("…" if len(text) > 60 else ""))
    head = " · ".join(parts[:limit])
    if len(parts) > limit:
        head += f" · … {len(parts) - limit} more page(s)"
    if not parts:
        head = "no /Artifact /Pagination text in the file — nothing was excluded"
    if single:
        shown = ", ".join(f"p{p} «{metrics.N(t)[:40]}»" for p, t in single[:limit])
        head += (" · drawn on one page only (named for a human to review, still excluded only when the "
                 "reference matches it): " + shown + (f" · … {len(single) - limit} more" if len(single) > limit else ""))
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
