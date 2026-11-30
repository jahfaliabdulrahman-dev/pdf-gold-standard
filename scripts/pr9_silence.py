#!/usr/bin/env python3
"""Classify the SILENCE of `segment-order`: every reader run the geometric reference cannot judge, by cause.

PR-9, declared before it was measured. This script CHANGES NO RULE and, without `--out`, writes nothing: it
counts why a run went unjudged, with the seven causes of the closed list in SPEC §`segment-order` (PR-9):

  1 `ambiguous`     two or more candidate segments disagree, so the rule refuses to guess;
  2 `split-word`    a reference word was cut inside the word: the reader's word starts with it and the tail the
                    tokenizer dropped is marks/a sub-3-letter remainder («حروفًا» reached the reference «حرو»);
  3 `merged-words`  two reference words were glued into one on the reader's side (or the reverse);
  4 `pua-or-form`   the words differ only by presentation forms / PUA / marks (folded on both sides);
  5 `column-merge`  two segments of the SAME band (a gutter) form the reader's run as one;
  6 `reader-reflow` the reader merged or split LINES: the run's words lie across two or more segments;
  7 `other`         none of the above.

Order matters and is fixed: ambiguous, split-word, merged-words, pua-or-form, column-merge, reader-reflow,
other. The attribution works on the REFERENCE THE CHECKOUT BUILDS (`reference_pages`), so the same script run
in a worktree of `main` and on the branch measures the cause tally before and after the word-boundary repair.

Fidelity guard: the number of runs this script classifies must equal `evaluate`'s own `unmatched` count for
that reader, or it exits non-zero — a classifier that disagrees with the rule it describes is not evidence.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from conformance.checks import lexical, segment_order                          # noqa: E402
import pr8_measure as M                                                         # noqa: E402

CAUSES = ("ambiguous", "split-word", "merged-words", "pua-or-form", "column-merge", "reader-reflow", "other")


def _bare(word: str) -> str:
    """The word without its marks and tatweel — the tokenizer's own class, so the classifier cannot disagree."""
    return lexical.DIACRITICS.sub("", word)


def _fold(word: str) -> str:
    """A comparison key that ignores presentation forms and marks: what `pua-or-form` is about."""
    from conformance import reference as ref
    return lexical.normalize(ref.sanitize_line(_bare(word)) or "")


def _pairs_joined(words: list[str]) -> list[list[str]]:
    return [words[:i] + [words[i] + words[i + 1]] + words[i + 2:] for i in range(len(words) - 1)]


def classify(run_words: tuple[str, ...], segments: list[dict]) -> str:
    """One cause for one unjudged reader run, from the closed list. No rule change, no invention."""
    run = list(run_words)
    cands = [seg for seg in segments if segment_order.verdict(tuple(run), seg["words"]) is not None]
    if cands:
        answers = {segment_order.verdict(tuple(run), seg["words"]) for seg in cands}
        return "ambiguous" if len(answers) != 1 else "other"      # a single answer would have been judged

    # split-word: the reader's word starts with a reference word and the rest is what the tokenizer drops
    for seg in segments:
        seg_words = list(seg["words"])
        if len(seg_words) != len(run):
            continue
        for i, word in enumerate(run):
            for j, ref_word in enumerate(seg_words):
                if word == ref_word or not word.startswith(ref_word):
                    continue
                tail = _bare(word[len(ref_word):])
                if len(tail) >= lexical.MIN_LETTERS or not tail:
                    continue
                swapped = run[:i] + [ref_word] + run[i + 1:]
                if sorted(swapped) == sorted(seg_words):
                    return "split-word"

    # merged-words: one word on the reader's side where the page has two adjacent ones
    for seg in segments:
        seg_words = list(seg["words"])
        if len(seg_words) != len(run) + 1:
            continue
        for joined in _pairs_joined(seg_words):
            if sorted(joined) == sorted(run):
                return "merged-words"

    # pua-or-form: identical once presentation forms and marks are folded away
    folded_run = sorted(_fold(w) for w in run)
    for seg in segments:
        if sorted(_fold(w) for w in seg["words"]) == folded_run:
            return "pua-or-form"

    # column-merge: two segments of the same band, together they are the run
    bands = collections.defaultdict(list)
    for seg in segments:
        bands[seg.get("band")].append(list(seg["words"]))
    for words_list in bands.values():
        for i in range(len(words_list)):
            for j in range(i + 1, len(words_list)):
                if sorted(words_list[i] + words_list[j]) == sorted(run):
                    return "column-merge"

    # reader-reflow: the run's words lie across two or more segments
    pool: list[str] = []
    for seg in segments:
        pool.extend(seg["words"])
    wanted = collections.Counter(run)
    have = collections.Counter(pool)
    if all(have[w] >= n for w, n in wanted.items()) and len(run) > 0:
        return "reader-reflow"
    return "other"


def unjudged(texts: dict, pages: dict, geometry: list[dict] | None, vocab: frozenset[str]) -> tuple[list, dict]:
    """[(reader, page, words)] for every unjudged reader run, plus the stats the rule itself reports."""
    if geometry is None:
        return [], {"judged": 0, "unmatched": 0, "letter_reversed": 0, "palindrome": 0, "correct": 0}
    _, stats = segment_order.evaluate(texts, vocab, geometry, pages)
    pages_ref = [page.get("segments") or [] for page in geometry]
    out = []
    for name, text in texts.items():
        reader_pages = pages.get(name) or []
        if reader_pages and len(reader_pages) == len(pages_ref):
            per_run = [(row, no) for no, page in enumerate(reader_pages, 1)
                       for row in segment_order.runs(page, vocab)]
        else:
            per_run = [(row, None) for row in segment_order.runs(text, vocab)]
        for row, page_no in per_run:
            if row["letter_reversed"] or row["words"] == row["words"][::-1]:
                continue
            segments = pages_ref[page_no - 1] if page_no is not None else [s for p in pages_ref for s in p]
            exact = [s for s in segments if segment_order._same_multiset(s["words"], row["words"])]
            pool = exact or [s for s in segments if segment_order.verdict(row["words"], s["words"]) is not None]
            if not pool:
                out.append((name, page_no, row["words"], classify(row["words"], segments)))
                continue
            answers = {segment_order.verdict(row["words"], s["words"]) for s in pool}
            if len(answers) != 1:
                out.append((name, page_no, row["words"], "ambiguous"))
    if len(out) != stats["unmatched"]:
        raise SystemExit(f"classifier/rule mismatch: {len(out)} classified vs {stats['unmatched']} unmatched")
    return out, stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner-dir", default=os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR",
                                                                             "~/Projects/.owner-corpus-55")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO))
    ap.add_argument("--owner-tmp", default=os.path.join(REPO, "owner-tmp"))
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--out", default=None, help="write the tally here (JSON); omit to print only")
    ap.add_argument("--detail", default=None, help="write the unjudged runs here (LABELS + words, no file names)")
    ap.add_argument("--positions", default=None,
                    help="write every reader's positions (page + words) here, for a before/after diff by key")
    a = ap.parse_args()

    thresholds = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
    vocab = lexical.lexicon()
    files = M.population(None if a.skip_owner else a.owner_dir, a.cases_dir, a.docs_dir, [])
    owner_tmp = sorted(glob.glob(os.path.join(os.path.abspath(a.owner_tmp), "*.pdf")), key=os.path.basename)
    print(f"{len(files)} declared file(s) + {len(owner_tmp)} owner-tmp file(s)", flush=True)

    groups: dict[str, dict] = {}
    detail: list[dict] = []
    positions: list[dict] = []
    zatca_no = 0
    for i, (group, label, path) in enumerate(files, 1):
        if group == "zatca":
            zatca_no += 1
            label = f"zatca-{zatca_no:02d}"
        got = M.measure(path, thresholds, vocab, keep=True)
        geometry = segment_order.reference_pages(got["_boxes"]) if got["_boxes"] else None
        runs_unjudged, stats = unjudged(got["_texts"], got["_pages"], geometry, vocab)
        tally = collections.Counter(cause for _n, _p, _w, cause in runs_unjudged)
        bucket = groups.setdefault(group, {"files": 0, "judged": 0, "unmatched": 0,
                                           "letter_reversed": 0, "palindrome": 0,
                                           "matched": 0, "majority_judged": 0,
                                           "causes": collections.Counter()})
        bucket["files"] += 1
        bucket["judged"] += stats["judged"]
        bucket["unmatched"] += stats["unmatched"]
        bucket["letter_reversed"] += stats["letter_reversed"]
        bucket["palindrome"] += stats["palindrome"]
        bucket["matched"] += int((got.get("coverage") or {}).get("geometry_matched") or 0)
        bucket["majority_judged"] += int((got.get("coverage") or {}).get("majority_judged") or 0)
        bucket["causes"].update(tally)
        for name, page_no, words, cause in runs_unjudged:
            detail.append({"group": group, "label": label, "reader": name, "page": page_no,
                           "cause": cause, "words": list(words)})
        found, _ = segment_order.evaluate(got["_texts"], vocab, geometry, got["_pages"])
        for name, rows in found.items():
            positions.append({"group": group, "label": label, "reader": name,
                              "positions": [{"page": r["page"], "words": list(r["words"]),
                                             "line": r["line"], "band": r.get("band")} for r in rows]})
        print(f"  {i:3}/{len(files)} {group:12} {label:14} judged={stats['judged']:5} "
              f"unm={stats['unmatched']:4} " + " ".join(f"{c}={tally[c]}" for c in CAUSES if tally[c]), flush=True)

    for i, path in enumerate(owner_tmp, 1):
        got = M.measure(path, thresholds, vocab, keep=True)
        geometry = segment_order.reference_pages(got["_boxes"]) if got["_boxes"] else None
        runs_unjudged, stats = unjudged(got["_texts"], got["_pages"], geometry, vocab)
        tally = collections.Counter(cause for _n, _p, _w, cause in runs_unjudged)
        bucket = groups.setdefault("owner-tmp", {"files": 0, "judged": 0, "unmatched": 0,
                                                 "letter_reversed": 0, "palindrome": 0,
                                                 "matched": 0, "majority_judged": 0,
                                                 "causes": collections.Counter()})
        bucket["files"] += 1
        bucket["judged"] += stats["judged"]
        bucket["unmatched"] += stats["unmatched"]
        bucket["letter_reversed"] += stats["letter_reversed"]
        bucket["palindrome"] += stats["palindrome"]
        bucket["matched"] += int((got.get("coverage") or {}).get("geometry_matched") or 0)
        bucket["majority_judged"] += int((got.get("coverage") or {}).get("majority_judged") or 0)
        bucket["causes"].update(tally)
        for name, page_no, words, cause in runs_unjudged:
            detail.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "reader": name, "page": page_no,
                           "cause": cause, "words": list(words)})
        found, _ = segment_order.evaluate(got["_texts"], vocab, geometry, got["_pages"])
        for name, rows in found.items():
            positions.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "reader": name,
                              "positions": [{"page": r["page"], "words": list(r["words"]),
                                             "line": r["line"], "band": r.get("band")} for r in rows]})
        print(f"  tmp {i:3}/{len(owner_tmp)} tmp-{i:02d} judged={stats['judged']:5} unm={stats['unmatched']:4} "
              + " ".join(f"{c}={tally[c]}" for c in CAUSES if tally[c]), flush=True)

    payload = {
        "head": os.popen(f"git -C {REPO} rev-parse HEAD").read().strip(),
        "causes": list(CAUSES),
        "note": "counts only; labels are the deposit's own (no file names, no text in the tally).",
        "groups": {g: {**v, "causes": {c: v["causes"].get(c, 0) for c in CAUSES},
                       "coverage": (round(v["matched"] / v["majority_judged"], 4)
                                    if v["majority_judged"] else None)}
                   for g, v in sorted(groups.items())},
    }
    total = collections.Counter()
    for g in payload["groups"].values():
        total.update(g["causes"])
    payload["total"] = {c: total[c] for c in CAUSES}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    if a.detail:
        with open(a.detail, "w", encoding="utf-8") as handle:
            json.dump(detail, handle, ensure_ascii=False, indent=1)
    if a.positions:
        with open(a.positions, "w", encoding="utf-8") as handle:
            json.dump(positions, handle, ensure_ascii=False, indent=1)
    print(json.dumps(payload["total"], ensure_ascii=False))
    for group, row in payload["groups"].items():
        print(f"{group:12} files={row['files']:3} judged={row['judged']:6} unmatched={row['unmatched']:5} "
              + " ".join(f"{c}={row['causes'][c]}" for c in CAUSES if row["causes"][c]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
