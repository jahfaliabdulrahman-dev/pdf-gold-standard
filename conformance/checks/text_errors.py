"""TXT-8 — every error, by its kind and its place; CHK-8 — counted by characters, not by blocks.

The published requirement (`https://arabicdocumentstandard.org/#TXT-8`): the report names **every** error of
TXT-7 by its position (page and line) and its kind — not an overall score. CHK-8 counts the error by its
characters, not by the number of blocks. `verify` and the corpus certificate carry this list per reader
(`certificate/3`); the PASS/FAIL verdict and `exact` are NOT computed here — this module explains them.

Why `rapidfuzz` and a thin layer written here: `rapidfuzz.distance.Levenshtein` (4.0.1, MIT) computes the edit
distance with the least number of differences (`difflib` does not guarantee it), and its C++ core is two
orders of magnitude faster on a whole document. But the library knows nothing about a word **moved** to
another place, nothing about two words **glued** into one (or one cut into two), and it has no way to give
one word pair a cost of its own — so the word alignment is `Indel.opcodes` (maximum number of matched words,
never calling a word that stayed put "moved"), the character ops inside a pair are `Levenshtein.opcodes`, and
the pairing / displacement / boundary rules are the small dynamic programs in this file.

Inputs are normalised by `metrics.N` and split by `metrics.words` — nothing else normalises here.
Positions: `page` and `line` are the reader's OWN text: page number from the reader's `pages_many` (1-based),
line from `splitlines()` on that page's raw text (1-based, empty lines counted) — the reader's text line, not
necessarily a visual line on the page. `where` is a weighted attribution: when a header/footer reference and
`/Artifact /Pagination` text exist, the reader's words are separated into `furniture` and `body` by alignment
(step 1 below), never by position on the page. Every displayed string passes `reference.sanitize_line`.

Indices: `ref_index` is a half-open range `[start, end)` into the reference of the error's own section (the
truth text for `body`, the header/footer reference for `furniture`); `got_index` is a half-open range into
the reader's words of that section. An absent side is an empty range at its insertion point. From these
ranges and the two word lists every error is rebuilt and every word position is covered exactly once (by a
match or by one error).

`chars` is `{missing, extra, wrong, moved}` — the error counted by characters: a pair's character edit ops
for `wrong/missing/extra-char` and `mixed`; the word's characters for `missing-word`/`extra-word`; one space
per separator for `glued`/`split`/`space-moved`; the moved words' characters for `reordered`/`displaced`.
The sum over the errors is NOT a Levenshtein distance (a displaced character and a replaced one are counted
under different names, and a moved word counts its characters once in `moved`).
"""
from __future__ import annotations

import bisect
from collections import Counter

import rapidfuzz
from rapidfuzz.distance import Indel, Levenshtein

from . import metrics

KINDS = ("reordered", "wrong-char", "missing-char", "extra-char", "mixed", "split", "glued", "space-moved",
         "displaced", "missing-word", "extra-word")
CHAR_KEYS = ("missing", "extra", "wrong", "moved")
REASONS = ("furniture-not-supplied", "furniture-marking-mismatch")
WINDOW = 80
_CHAR_KINDS = ("wrong-char", "missing-char", "extra-char", "mixed")


def version() -> str:
    """The `rapidfuzz` version the error list is derived with — recorded in the certificate's `tools`."""
    return rapidfuzz.__version__


def _sanitize(text: str) -> str:
    from ..reference import sanitize_line
    return sanitize_line(text)


def _zero_chars() -> dict:
    return {k: 0 for k in CHAR_KEYS}


def count_errors(errors: list[dict]) -> dict:
    """`error_counts` derived from an error list — by kind, and by characters. The one definition.

    `by_kind` carries every kind with a zero for the ones that did not occur (a fixed shape: an absent key
    and a zero would otherwise be two spellings of the same fact). `by_chars` sums each error's `chars`.
    """
    by_kind = {k: 0 for k in KINDS}
    by_chars = _zero_chars()
    for e in errors:
        by_kind[e["kind"]] = by_kind.get(e["kind"], 0) + 1
        for k in CHAR_KEYS:
            by_chars[k] += int((e.get("chars") or {}).get(k, 0))
    return {"by_kind": by_kind, "by_chars": by_chars}


def furniture_chars_match(furniture_text: str | None, bag: Counter) -> bool | None:
    """Do the header/footer reference's characters equal the characters drawn inside `/Artifact /Pagination`?

    `None` = not judged: no reference text was supplied, or the file carries no `/Artifact /Pagination` text
    to compare it with. This is the certificate-level field `furniture_chars_match` (never a new check in
    `checks`: the check count is pinned by `test_certificate.py`).
    """
    if furniture_text is None or not bag:
        return None
    ref_chars = Counter(ch for ch in metrics.N(furniture_text) if not ch.isspace())
    return ref_chars == bag


def reader_layout(pages: list[str]) -> list[dict]:
    """The reader's words with their place: `{word, page, line, line_text, offset}` in reading order.

    `line` is 1-based from `splitlines()` on the page's raw text, empty lines counted. `line_text` is the
    page line normalised to single spaces (used for the 80-character window), `offset` is the character
    offset of `word` in it. The words of all lines, joined with a space, are `metrics.words` of the reading:
    a reader whose pages do not join into its words is refused by `errors_for` (never a silent fallback).
    """
    out = []
    for page_no, text in enumerate(pages, 1):
        for line_no, raw in enumerate((text or "").splitlines(), 1):
            words = metrics.words(raw)
            line_text = " ".join(metrics.N(raw).split())
            offset = 0
            for word in words:
                out.append({"word": word, "page": page_no, "line": line_no,
                            "line_text": line_text, "offset": offset})
                offset += len(word) + 1
    return out


def _indel_matches(first: list, second: list) -> dict:
    """{first index: second index} for the equal opcodes of the word alignment (maximum matched words)."""
    out = {}
    if not first or not second:
        return out
    for op in Indel.opcodes(first, second):
        if op.tag == "equal":
            for k in range(op.src_end - op.src_start):
                out[op.src_start + k] = op.dest_start + k
    return out


def _pairok(x: str, y: str) -> bool:
    """May these two words be named one error? They must share half the longer one's characters.

    This threshold is for NAMING only and has no effect on the verdict or on `exact`.
    """
    if not x or not y:
        return False
    share = sum((Counter(x) & Counter(y)).values())
    return 2 * share >= max(len(x), len(y))


def _pair_cost(x: str, y: str) -> float:
    if sorted(x) == sorted(y):
        return 0.5
    return Levenshtein.distance(x, y) / max(len(x), len(y))


def _monotone(a: list[str], b: list[str]) -> list[tuple[int, int]]:
    """Pair what remains in order at least cost; an unpaired word costs 1; ties prefer pairing.

    Backtracking starts from the last cell of the region, so an equal cost prefers the pair nearer the end.
    """
    n, m = len(a), len(b)
    if not n or not m:
        return []
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            options = []
            if i and j and _pairok(a[i - 1], b[j - 1]):
                options.append(d[i - 1][j - 1] + _pair_cost(a[i - 1], b[j - 1]))
            if i:
                options.append(d[i - 1][j] + 1.0)
            if j:
                options.append(d[i][j - 1] + 1.0)
            d[i][j] = min(options)
    pairs = []
    i, j = n, m
    while i and j:
        if _pairok(a[i - 1], b[j - 1]) and abs(d[i][j] - d[i - 1][j - 1] - _pair_cost(a[i - 1], b[j - 1])) < 1e-9:
            pairs.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif abs(d[i][j] - d[i - 1][j] - 1.0) < 1e-9:
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def _joins(a: list[str], b: list[str]) -> tuple[list[tuple[int, int, int, int]], list[int], list[int]]:
    """Word-boundary groups inside one difference region: `(i, p, k, q)` where `a[i:p]` and `b[k:q]` are
    consecutive groups (at least one side two words or more) whose letters, concatenated, are equal.

    Left to right; a side may grow only while it is a prefix of the other. Everything not in a group is a
    leftover (indices into `a` and `b`). Two single equal words are not a boundary error.
    """
    out, ua, ub = [], [], []
    i = k = 0
    while i < len(a):
        hit = None
        for k0 in range(k, len(b)):
            x, y = a[i], b[k0]
            p, q = i + 1, k0 + 1
            while x != y:
                if y.startswith(x) and p < len(a):
                    x += a[p]
                    p += 1
                elif x.startswith(y) and q < len(b):
                    y += b[q]
                    q += 1
                else:
                    break
            if x == y and (p - i, q - k0) != (1, 1):
                hit = (i, p, k0, q)
                break
        if hit:
            out.append(hit)
            ub += list(range(k, hit[2]))
            i, k = hit[1], hit[3]
        else:
            ua.append(i)
            i += 1
    ub += list(range(k, len(b)))
    return out, ua, ub


def _pair_kind(x: str, y: str) -> tuple[str, str | None]:
    """The kind of a paired word: same characters `reordered` (full/partial); one character-op type
    `wrong-char`/`missing-char`/`extra-char`; anything else `mixed`."""
    if sorted(x) == sorted(y):
        return "reordered", ("full" if x == y[::-1] else "partial")
    tags = {op.tag for op in Levenshtein.opcodes(x, y) if op.tag != "equal"}
    if len(tags) == 1:
        tag = tags.pop()
        if tag == "replace":
            return "wrong-char", None
        if tag == "delete":
            return "missing-char", None
        if tag == "insert":
            return "extra-char", None
    return "mixed", None


def _char_ops(x: str, y: str) -> dict:
    """{missing, extra, wrong, moved} from the character edit operations between two paired words."""
    out = _zero_chars()
    for op in Levenshtein.editops(x, y):
        if op.tag == "delete":
            out["missing"] += 1
        elif op.tag == "insert":
            out["extra"] += 1
        elif op.tag == "replace":
            out["wrong"] += 1
    return out


def _word_chars(word: str, key: str) -> dict:
    """One unpaired word counted in its own characters (`missing-word` -> missing, `extra-word` -> extra)."""
    out = _zero_chars()
    out[key] = len(word)
    return out


def _moved_chars(words: list[str]) -> dict:
    """Moved words counted in `moved` alone: the words' characters, nothing in the other three keys."""
    out = _zero_chars()
    out["moved"] = sum(len(w) for w in words)
    return out


def _anchor_match(i: int, matched: dict, matched_keys: list[int]) -> int | None:
    """The reader position of the last MATCHED reference word before `i`; None when there is none."""
    pos = bisect.bisect_left(matched_keys, i) - 1
    return matched[matched_keys[pos]] if pos >= 0 else None


def _body_lacks_like(word: str, body_missing: Counter) -> bool:
    """Header-repair rule condition 3: the body alignment still lacks a word equal to `word`."""
    return body_missing.get(word, 0) > 0


def _better_candidate(best: tuple[float, int] | None, cost: float, position: int) -> tuple[float, int]:
    """Header-repair candidate choice: the lowest `_pair_cost`, then the earliest position."""
    cand = (cost, position)
    return cand if best is None or cand < best else best


def split_sections(got_words: list[str], truth_words: list[str], furniture_words: list[str] | None,
                   has_bag: bool, layout: list[dict]) -> tuple[list[int], list[int]]:
    """Step 1 — separate the reader's words into `body` and `furniture` (global reader indices).

    Only when there is BOTH a header/footer reference AND `/Artifact /Pagination` text (`has_bag`).
    Align the reader with the header/footer reference first then the rest with the body; then the reverse
    order; keep the order that matched more words (a tie starts with the header/footer). Then every
    header/footer reference word left unmatched is looked up among the unmatched reader words between its
    nearest matched neighbours from the header/footer — that candidate belongs to the header/footer too
    (otherwise one wrong character in the header would become two errors in two sections) ONLY when:
      1. it is not matched, lies between the nearest matched neighbours and passes `_pairok`;
      2. its reader line also holds a MATCHED header/footer word (a body line must never be stolen);
      3. the body alignment does not still lack a word equal to it (then it is a displaced body word).
    Among several candidates take the lowest `_pair_cost`, then the earliest — not the first.
    """
    n = len(got_words)
    if not (has_bag and furniture_words):
        return list(range(n)), []

    def two_pass(first, second):
        m1 = _indel_matches(first, got_words)
        hit = set(m1.values())
        rest = [i for i in range(n) if i not in hit]
        m2_local = _indel_matches(second, [got_words[i] for i in rest])
        m2 = {k: rest[v] for k, v in m2_local.items()}
        return m1, m2, len(m1) + len(m2)

    f_first, b_second, score_f = two_pass(furniture_words, truth_words)
    b_first, f_second, score_b = two_pass(truth_words, furniture_words)
    if score_f >= score_b:
        fm, bm = f_first, b_second
    else:
        fm, bm = f_second, b_first

    used = set(fm.values()) | set(bm.values())
    fpos = set(fm.values())
    furniture_lines = {(layout[p]["page"], layout[p]["line"]) for p in fpos}
    body_missing = Counter(truth_words[j] for j in range(len(truth_words)) if j not in bm)
    for i in range(len(furniture_words)):
        if i in fm:
            continue
        lo = max((v for k, v in fm.items() if k < i), default=-1)
        hi = min((v for k, v in fm.items() if k > i), default=n)
        best = None
        for p in range(lo + 1, hi):
            if p in used:
                continue
            word = got_words[p]
            if not _pairok(furniture_words[i], word):
                continue
            if (layout[p]["page"], layout[p]["line"]) not in furniture_lines:
                continue
            if _body_lacks_like(word, body_missing):
                continue
            best = _better_candidate(best, _pair_cost(furniture_words[i], word), p)
        if best is not None:
            p = best[1]
            used.add(p)
            fpos.add(p)
    furniture = sorted(fpos)
    body = [i for i in range(n) if i not in fpos]
    return body, furniture


def _window(line_text: str, offset: int) -> str:
    """An 80-character window of the reader's line AROUND the error (40 before the first word, 40 after),
    clamped to the line — never just its first 80 characters."""
    length = len(line_text)
    if length <= WINDOW:
        return line_text
    lo = max(0, min(offset - WINDOW // 2, length - WINDOW))
    return line_text[lo:lo + WINDOW]


def _displaced_runs(ref: list[str], got: list[str], ms: set[int], xs: set[int]) -> list[dict]:
    """Step 4 — the longest identical run between what is missing and what appeared (`displaced`).

    Ties: the nearer position first, then the earlier reference word. Consumed positions are removed from
    `ms`/`xs`; when the rule is off (no runs) the sets are left untouched for step 5.
    """
    where_by_word: dict[str, list[int]] = {}
    for k in sorted(xs):
        where_by_word.setdefault(got[k], []).append(k)
    runs = []
    for i in sorted(ms):
        for k in where_by_word.get(ref[i], ()):
            if i - 1 in ms and k - 1 in xs and ref[i - 1] == got[k - 1]:
                continue                                # not the start of a run
            n = 0
            while i + n in ms and k + n in xs and ref[i + n] == got[k + n]:
                n += 1
            runs.append((-n, abs(i - k), i, k))
    out = []
    for neg_n, _dist, i0, k0 in sorted(runs):
        n = -neg_n
        pairs = [(p, q) for p, q in zip(range(i0, i0 + n), range(k0, k0 + n)) if p in ms and q in xs]
        if not pairs:
            continue
        cur: list[tuple[int, int]] = []
        for item in pairs + [(None, None)]:
            if cur and (item[0] is None or item[0] != cur[-1][0] + 1 or item[1] != cur[-1][1] + 1):
                p0, p1 = cur[0][0], cur[-1][0] + 1
                q0, q1 = cur[0][1], cur[-1][1] + 1
                words = ref[p0:p1]
                out.append({"words": words, "r0": p0, "r1": p1, "g0": q0, "g1": q1,
                            "chars": _moved_chars(words),
                            "expected_after": ref[p0 - 1] if p0 > 0 else None})
                cur = []
            if item[0] is not None:
                cur.append(item)
                ms.discard(item[0])
                xs.discard(item[1])
    return out


def _missing_word_record(rank, i, b_pos, pairs, ref, d1, matched, matched_keys) -> dict | None:
    """One unpaired reference word as `missing-word`: insertion point, its characters, its anchor match."""
    next_pairs = [qj for pi, qj in pairs if pi > rank]
    g_ins = b_pos[min(next_pairs)] if next_pairs else d1
    return {"exp": [ref[i]], "got": None, "r0": i, "r1": i + 1, "g0": g_ins, "g1": g_ins,
            "chars": _word_chars(ref[i], "missing"),
            "anchor_match": _anchor_match(i, matched, matched_keys)}


def _extra_word_record(rank, k, a_pos, pairs, got, s0) -> dict | None:
    """One unpaired reader word as `extra-word`: insertion point in the reference, its characters."""
    prev_pairs = [pi for pi, qj in pairs if qj < rank]
    r_ins = a_pos[max(prev_pairs)] + 1 if prev_pairs else s0
    return {"exp": None, "got": [got[k]], "r0": r_ins, "r1": r_ins, "g0": k, "g1": k + 1,
            "chars": _word_chars(got[k], "extra")}


def _section_errors(ref: list[str], layout: list[dict], indices: list[int],
                    where: str) -> list[tuple[int, int, str, dict]]:
    """Every error of ONE section: reference words `ref`, reader words at global indices `indices`.

    Returns `(global reader position, reference index, kind, record)` tuples for the caller's ordering.
    """
    got = [layout[i]["word"] for i in indices]
    matched = _indel_matches(ref, got)
    matched_keys = sorted(matched)
    region_ops = []
    if ref or got:
        for op in Indel.opcodes(ref, got):
            if op.tag == "equal":
                continue
            if region_ops and region_ops[-1][1] == op.src_start and region_ops[-1][3] == op.dest_start:
                region_ops[-1][1] = op.src_end
                region_ops[-1][3] = op.dest_end
            else:
                region_ops.append([op.src_start, op.src_end, op.dest_start, op.dest_end])

    # Collect raw records: dict(kind, reversal, exp(list|None), got(list|None), ref_range, got_range, chars,
    #                        sort_key, anchor_ref_matched(None|int), expected_after(str|None))
    records: list[dict] = []
    missing_pos: list[int] = []
    extra_pos: list[int] = []

    def add(kind, exp, got_w, r0, r1, g0, g1, chars, reversal=None, anchor_match=None, expected_after=None):
        records.append({"kind": kind, "reversal": reversal, "exp": exp, "got": got_w,
                        "ref_range": (r0, r1), "got_range": (g0, g1), "chars": chars,
                        "anchor_match": anchor_match, "expected_after": expected_after})

    # 3 — word boundaries inside each region.
    for s0, s1, d0, d1 in region_ops:
        a, b = ref[s0:s1], got[d0:d1]
        hits, ua, ub = _joins(a, b)
        for i, p, k, q in hits:
            r0, r1 = s0 + i, s0 + p
            g0, g1 = d0 + k, d0 + q
            chars = _zero_chars()
            if p - i >= 2:
                chars["missing"] = (p - i) - 1          # the lost spaces
            if q - k >= 2:
                chars["extra"] = (q - k) - 1            # the new spaces
            if p - i >= 2 and q - k == 1:
                kind = "glued"
            elif p - i == 1 and q - k >= 2:
                kind = "split"
            else:
                kind = "space-moved"
            add(kind, ref[r0:r1], got[g0:g1], r0, r1, g0, g1, chars)
        missing_pos += [s0 + i for i in ua]
        extra_pos += [d0 + k for k in ub]

    ms, xs = set(missing_pos), set(extra_pos)

    # 4 — displacement: the longest identical run between what is missing and what appeared.
    for rec in _displaced_runs(ref, got, ms, xs):
        add("displaced", rec["words"], rec["words"], rec["r0"], rec["r1"], rec["g0"], rec["g1"],
            rec["chars"], expected_after=rec["expected_after"])

    # 5/6/7 — pair what remains inside each region, then unpaired words.
    for s0, s1, d0, d1 in region_ops:
        a_pos = [i for i in range(s0, s1) if i in ms]
        b_pos = [k for k in range(d0, d1) if k in xs]
        pairs = _monotone([ref[i] for i in a_pos], [got[k] for k in b_pos])
        paired_a = {p for p, _ in pairs}
        paired_b = {q for _, q in pairs}
        for pi, qj in pairs:
            i, k = a_pos[pi], b_pos[qj]
            kind, reversal = _pair_kind(ref[i], got[k])
            if kind == "reordered":
                chars = _moved_chars([ref[i]])              # the moved word's characters, in `moved` alone
            else:
                chars = _char_ops(ref[i], got[k])
            add(kind, [ref[i]], [got[k]], i, i + 1, k, k + 1, chars, reversal=reversal)
        # Unpaired reference words -> missing-word; insertion points follow the monotone pairs.
        for rank, i in enumerate(a_pos):
            if rank in paired_a:
                continue
            rec = _missing_word_record(rank, i, b_pos, pairs, ref, d1, matched, matched_keys)
            if rec is not None:
                add("missing-word", rec["exp"], rec["got"], rec["r0"], rec["r1"], rec["g0"], rec["g1"],
                    rec["chars"], anchor_match=rec["anchor_match"])
        for rank, k in enumerate(b_pos):
            if rank in paired_b:
                continue
            rec = _extra_word_record(rank, k, a_pos, pairs, got, s0)
            if rec is not None:
                add("extra-word", rec["exp"], rec["got"], rec["r0"], rec["r1"], rec["g0"], rec["g1"],
                    rec["chars"])

    # Assemble the published records.
    out = []
    for rec in records:
        exp_raw = " ".join(rec["exp"]) if rec["exp"] is not None else None
        got_raw = " ".join(rec["got"]) if rec["got"] is not None else None
        expected = _sanitize(exp_raw) if exp_raw is not None else None
        got_text = _sanitize(got_raw) if got_raw is not None else None
        kind = rec["kind"]
        g0, g1 = rec["got_range"]
        r0, r1 = rec["ref_range"]
        page = line = None
        line_text = None
        if rec["got"] is not None:
            global_first = indices[g0]
            meta = layout[global_first]
            page, line = meta["page"], meta["line"]
            line_text = _sanitize(_window(meta["line_text"], meta["offset"]))
            sort_key = global_first
        else:
            if rec["anchor_match"] is not None:
                meta = layout[indices[rec["anchor_match"]]]
                page, line = meta["page"], meta["line"]
                sort_key = indices[rec["anchor_match"]] + 1
            else:
                sort_key = -1
        item = {
            "kind": kind,
            "where": where,
            "expected": expected,
            "got": got_text,
            "page": page,
            "line": line,
            "line_text": line_text,
            "ref_index": [r0, r1],
            "got_index": [g0, g1],
            "chars": rec["chars"],
        }
        if kind == "reordered":
            item["reversal"] = rec["reversal"]
        if kind == "missing-word":
            item["anchor"] = "after" if rec["anchor_match"] is not None else "start"
        if kind == "displaced":
            item["expected_after"] = (_sanitize(rec["expected_after"])
                                      if rec["expected_after"] is not None else None)
        needed = kind in _CHAR_KINDS
        if not needed and exp_raw is not None and _sanitize(exp_raw) != exp_raw:
            needed = True
        if not needed and got_raw is not None and _sanitize(got_raw) != got_raw:
            needed = True
        if needed:
            item["codepoints"] = {
                "expected": [ord(c) for c in exp_raw] if exp_raw is not None else None,
                "got": [ord(c) for c in got_raw] if got_raw is not None else None,
            }
        out.append((sort_key, r0, kind, item))
    return out


def errors_for(reading_pages: list[str], truth_text: str, furniture_text: str | None, bag: Counter,
               exact: float) -> dict:
    """The error list for ONE reader: `{errors, error_counts}` and `errors_reason` where table 3.1 says.

    Table (TXT-8 §3.1), in this order:
      · `exact == 1`                                -> `[]`, no reason;
      · `/Pagination` text and no header/footer ref  -> `null`, `furniture-not-supplied`;
      · reader words are a clean interleaving but the header/footer reference's characters are not the
        characters inside `/Artifact /Pagination`                          -> `[]`, `furniture-marking-mismatch`;
      · otherwise                                    -> a non-empty list, no reason.

    `reading_pages` is `pages_many` for this reader (the full reading derives from it; a reader whose pages
    do not join into its words is refused, never a silent fallback). `bag` is `pagination.bag(scan)`.
    """
    if not isinstance(reading_pages, list):
        raise RuntimeError("text_errors: the reader gave no page list; a reader without pages is not read here")
    truth_text = truth_text or ""
    layout = reader_layout(reading_pages)
    got_words = [x["word"] for x in layout]
    full = "\n".join(reading_pages)
    if got_words != metrics.words(full):
        raise RuntimeError("text_errors: the reader's pages do not join into the reader's words")
    if exact == 1:
        return {"errors": [], "error_counts": count_errors([])}
    has_bag = bool(bag)
    if has_bag and furniture_text is None:
        return {"errors": None, "errors_reason": "furniture-not-supplied", "error_counts": None}
    truth_words = metrics.words(truth_text)
    if has_bag and furniture_text is not None:
        from . import pagination
        # `interleave_check` returns `order=False` whenever `chars` is False; table 3.1's third row is
        # exactly «the order is a clean interleaving while the characters are not», so ask `_interleaves`
        # directly (the same dynamic program, not a second predicate).
        order_ok = pagination._interleaves(metrics.N(full).split(), truth_words, metrics.words(furniture_text))
        chars_ok = furniture_chars_match(furniture_text, bag)
        if order_ok and chars_ok is False:
            return {"errors": [], "errors_reason": "furniture-marking-mismatch", "error_counts": count_errors([])}

    furniture_words = metrics.words(furniture_text) if (has_bag and furniture_text is not None) else None
    body_idx, furniture_idx = split_sections(got_words, truth_words, furniture_words, has_bag, layout)
    numbered: list[tuple[int, int, str, dict]] = []
    if furniture_words is not None:
        # THE SECTION IS PROCESSED WHENEVER ITS REFERENCE EXISTS — even when no reader word was assigned to
        # it: reference words left with no reader word are `missing-word` errors (table 3.1 row 4), never
        # silently dropped.
        numbered += _section_errors(furniture_words, layout, furniture_idx, "furniture")
    numbered += _section_errors(truth_words, layout, body_idx, "body")
    # Document order: the reader's position (global word index; -1 for a missing word at the very start),
    # then the reference index, then the kind — deterministic across the two sections.
    numbered.sort(key=lambda x: (x[0], x[1], KINDS.index(x[2])))
    errors = [x[3] for x in numbered]
    return {"errors": errors, "error_counts": count_errors(errors)}
