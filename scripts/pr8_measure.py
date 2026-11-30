#!/usr/bin/env python3
"""PR-8 measurement: `segment-order` before (reader majority) and after (page geometry), in one pass.

ONE extraction per file, two definitions on the same reading — the method PR-7 used, for the same reason:
comparing a fresh artifact with a committed one mixes the environment's change with the rule's change.

  · before — `majority_rule()` below: a VERBATIM copy of the rule `origin/main` ships (group the readers by
    the line's word multiset, one vote per reader, a strict majority of >= 3 voters, the outlier is the exact
    reverse). It is kept here, labelled, because the conditions are stated against that rule and condition و's
    denominator is defined by it. It is measurement code; the checker never imports it.
  · after  — `conformance.checks.segment_order.evaluate`: the page is the judge.

What the artifact carries (numbers and labels only — no text, no file names):
  per file and reader: positions before and after, kept/dropped/new, lines judged by each rule, and — for the
  manual page check — the page, the segment number and the word COUNT of every change. Word sequences are used
  as identity IN MEMORY only; they never enter the artifact.
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from arabic_pdf_check import blind                                         # noqa: E402
from conformance.checks import lexical, segment_order                      # noqa: E402
from conformance.hashing import sha256_file                                # noqa: E402
from conformance.readers import available                                  # noqa: E402
from pr7_measure import population                                          # noqa: E402


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---- the RETIRED rule, verbatim, for the "before" column and the coverage denominator --------------------
def majority_rule(texts: dict[str, str], vocab: frozenset[str],
                  pages: dict[str, list[str]] | None = None) -> tuple[dict, set[tuple[str, tuple]]]:
    """(positions, {(reader, words)} the majority judged) — `origin/main`'s shipped rule, unchanged.

    Copied from `git show origin/main:conformance/checks/segment_order.py`: grouping by the sorted word
    multiset, one vote per reader (a reader whose readings of one multiset differ abstains), at least three
    voters, a strict majority, no palindrome. A reading is "judged by the majority" when its multiset reached
    a majority — that is condition و's denominator. The page of a position is recovered the old way (searching
    the reader's own pages for the line), because the retired rule had no other way to name one.
    """
    per_reader: dict[str, list[dict]] = {}
    for name, text in (texts or {}).items():
        reader_pages = (pages or {}).get(name) or []
        if reader_pages:
            # The retired rule located a page by searching the reader's text for the line; iterating the
            # reader's own pages gives the same page without a string search, and it is what the geometric
            # rule compares against.
            rows = [dict(row, page=no) for no, page in enumerate(reader_pages, 1)
                    for row in segment_order.segments(page, vocab)]
        else:
            rows = [dict(row, page=None) for row in segment_order.segments(text, vocab)]
        per_reader[name] = rows
    groups: dict[tuple[str, ...], dict[str, list[dict]]] = {}
    for name, rows in per_reader.items():
        for row in rows:
            if row["letter_reversed"]:
                continue
            groups.setdefault(tuple(sorted(row["words"])), {}).setdefault(name, []).append(row)
    out: dict[str, list[dict]] = {}
    judged: set[tuple[str, tuple]] = set()
    for by_reader in groups.values():
        votes: dict[str, dict] = {}
        for name, rows in by_reader.items():
            sequences = {row["words"] for row in rows}
            if len(sequences) != 1:
                continue
            votes[name] = rows[0]
        if len(votes) < 3:
            continue
        counts: dict[tuple[str, ...], int] = {}
        for row in votes.values():
            counts[row["words"]] = counts.get(row["words"], 0) + 1
        majority = max(counts, key=lambda seq: counts[seq])
        if counts[majority] < len(votes) // 2 + 1:
            continue
        if majority == majority[::-1]:
            continue
        for name, row in votes.items():
            judged.add((name, row["words"]))
        for name, row in votes.items():
            if row["words"] == majority[::-1]:
                out.setdefault(name, []).append({
                    "words": list(row["words"]), "display": list(row["display"]),
                    "reversed_of": list(majority), "page": row.get("page")})
    return out, judged


def _counts(positions: list[dict]) -> collections.Counter:
    return collections.Counter(tuple(p["words"]) for p in positions)


def measure(path: str, thresholds: dict, vocab: frozenset[str], keep: bool = False) -> dict:
    """One file: the real report (its file level), the retired rule, and the geometric rule on one reading."""
    recorded: dict[str, tuple] = {}
    real = blind.isolate.read

    def spy(name: str, target: str):
        got = real(name, target)
        recorded[name] = got
        return got

    blind.isolate.read = spy
    try:
        report = blind.check(path, thresholds)
    finally:
        blind.isolate.read = real
    texts, pages = {}, {}
    for name, (got_pages, text) in recorded.items():
        if got_pages is None:
            texts[name], pages[name] = text, []
        else:
            texts[name], pages[name] = "\n".join(got_pages), got_pages
    geometry, geometry_why = blind.geometry_reference(path, available()[0])
    before, judged_readings = majority_rule(texts, vocab, pages)
    after, stats = segment_order.evaluate(texts, vocab, geometry, pages)

    rows = {}
    for name in texts:
        b, a = before.get(name) or [], after.get(name) or []
        cb, ca = _counts(b), _counts(a)
        rows[name] = {"before": len(b), "after": len(a), "kept": sum((cb & ca).values()),
                      "dropped": sum((cb - ca).values()), "new": sum((ca - cb).values())}
    dropped = [{"reader": name, "page": p.get("page"), "words": len(p["words"])}
               for name in texts for p in (before.get(name) or [])
               if tuple(p["words"]) not in _counts(after.get(name) or [])]
    fresh = [{"reader": name, "page": p["page"], "line": p["line"], "words": len(p["words"])}
             for name in texts for p in (after.get(name) or [])
             if tuple(p["words"]) not in _counts(before.get(name) or [])]
    out = {
        "file_level": report["risk"]["file"]["level"],
        "overall_level": report["risk"]["level"],
        "file_signals": sorted(s["id"] for s in report["signals"]),
        "readers": rows,
        "coverage": _coverage(texts, vocab, geometry, pages, judged_readings),
        "reference": "geometry" if geometry is not None else (geometry_why or "absent"),
        "judged": stats["judged"], "unmatched": stats["unmatched"], "correct": stats["correct"],
        "letter_reversed": stats["letter_reversed"], "rotated_pages": stats["rotated_pages"],
        "dropped": sorted(dropped, key=lambda r: (r["reader"], r["page"] or 0, r["words"]))[:40],
        "new": sorted(fresh, key=lambda r: (r["reader"], r["page"] or 0, r["line"] or 0))[:40],
    }
    if keep:
        # In-memory only, for the sensitivity sweep; `main` strips every underscore key before writing.
        out["_texts"], out["_pages"], out["_boxes"] = texts, pages, blind.isolate.boxes("pdfminer", path)
    return out


def _coverage(texts: dict, vocab: frozenset[str], geometry, pages, judged_readings: set) -> dict:
    """Condition و: of the LINES the majority judged, how many did the geometry also judge?

    The denominator is the retired rule's own population — a line no reader voted on was never judged before,
    so it cannot be "lost coverage". A line counts as covered when at least one of its Arabic runs matched a
    reference segment on the same page (the geometric rule judges runs; the majority judged whole lines).
    """
    pages_ref = [page["segments"] for page in (geometry or [])]

    def canonical(pairs) -> tuple:
        out = []
        for _word, n in pairs:
            out.append(n[::-1] if (n not in vocab and n[::-1] in vocab) else n)
        return tuple(out)

    covered = total = 0
    for name, text in texts.items():
        reader_pages = (pages or {}).get(name) or []
        if reader_pages and len(reader_pages) == len(pages_ref):
            lines = [(no, line) for no, page in enumerate(reader_pages, 1) for line in (page or "").splitlines()]
        else:
            lines = [(None, line) for line in (text or "").splitlines()]
        for page_no, line in lines:
            pairs = lexical.tokens(line)
            if len(pairs) < 2:
                continue
            if (name, canonical(pairs)) not in judged_readings:
                continue
            total += 1
            candidates = (pages_ref[page_no - 1] if page_no is not None
                          else [seg for page in pages_ref for seg in page])
            matched = any(any(segment_order._verdict(row["words"], seg["words"]) is not None
                              for seg in candidates)
                          for row in segment_order.runs(line, vocab))
            covered += 1 if matched else 0
    return {"majority_judged": total, "geometry_matched": covered,
            "ratio": round(covered / total, 4) if total else None}


def sweep(cache: list, vocab: frozenset[str], grid) -> list[dict]:
    """Sensitivity of the DECLARED constants — reported, never used to select them after the fact."""
    out = []
    for word_gap, column_gap in grid:
        segment_order.WORD_GAP, segment_order.COLUMN_GAP = word_gap, column_gap
        row = {"word_gap": word_gap, "column_gap": column_gap, "sdk_pdfium": 0, "sdk_other": 0,
               "sdk_judged": 0, "house_pdfjs": 0, "house_other": 0}
        for group, boxes, texts, pages in cache:
            found, stats = segment_order.evaluate(texts, vocab, segment_order.reference_pages(boxes), pages)
            if group == "sdk":
                row["sdk_pdfium"] += len(found.get("pdfium") or [])
                row["sdk_other"] += sum(len(v) for k, v in found.items() if k != "pdfium")
                row["sdk_judged"] += stats["judged"]
            else:
                row["house_pdfjs"] += len(found.get("pdfjs") or [])
                row["house_other"] += sum(len(v) for k, v in found.items() if k != "pdfjs")
        out.append(row)
    segment_order.WORD_GAP, segment_order.COLUMN_GAP = 0.12, 1.0
    return out


def _tree_state(out_path: str | None) -> dict:
    def paths(untracked: str) -> list[str]:
        lines = subprocess.run(["git", "-C", REPO, "status", "--porcelain", f"--untracked-files={untracked}"],
                               capture_output=True, text=True).stdout.splitlines()
        out_rel = os.path.relpath(os.path.abspath(out_path), REPO) if out_path else None
        return sorted(line.split()[-1] for line in lines if not (out_rel and out_rel in line))
    tracked = paths("no")
    untracked = [p for p in paths("all") if p not in tracked]
    return {"dirty": bool(tracked), "paths": tracked, "untracked": untracked}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner-dir", default=os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR",
                                                                             "~/Projects/.owner-corpus-55")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO))
    ap.add_argument("--owner-tmp", default=os.path.join(REPO, "owner-tmp"))
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--allow-missing", action="append", default=[], metavar="KEY=REASON")
    ap.add_argument("--out", default=None)
    ap.add_argument("--sweep", action="store_true", help="also report the WORD_GAP/COLUMN_GAP sensitivity")
    a = ap.parse_args()

    thresholds = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
    vocab = lexical.lexicon()
    files = population(None if a.skip_owner else a.owner_dir, a.cases_dir, a.docs_dir, a.allow_missing)
    owner_tmp = sorted(glob.glob(os.path.join(os.path.abspath(a.owner_tmp), "*.pdf")), key=os.path.basename)
    print(f"{len(files)} declared file(s) + {len(owner_tmp)} owner-tmp file(s)", flush=True)

    rows, cache = [], []
    for i, (group, label, path) in enumerate(files, 1):
        got = measure(path, thresholds, vocab, keep=a.sweep)
        if a.sweep and group in ("zatca", "clean"):
            cache.append(("sdk" if group == "zatca" else "house", got.pop("_boxes"),
                          got.pop("_texts"), got.pop("_pages")))
        else:
            for key in [k for k in got if k.startswith("_")]:
                got.pop(key)
        rows.append({"group": group, "label": label, "sha256": sha256_file(path), **got})
        print(f"  {i:3}/{len(files)} {group:12} {label:22} level={got['file_level']} "
              f"judged={got['judged']} unm={got['unmatched']} cov={got['coverage']['ratio']}", flush=True)

    tmp_rows = []
    for i, path in enumerate(owner_tmp, 1):
        got = measure(path, thresholds, vocab)
        # `tmp-NN`, not `owner-NN`: the owner corpus keeps that label, and one label per population is how a
        # reader of the artifact can tell the two private sets apart without either being named.
        tmp_rows.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "sha256": sha256_file(path), **got})
        print(f"  tmp {i:3}/{len(owner_tmp)} tmp-{i:02d} level={got['file_level']} judged={got['judged']} "
              f"unm={got['unmatched']} cov={got['coverage']['ratio']}", flush=True)

    payload = {
        "generated_at": _now(),
        "head": os.popen(f"git -C {REPO} rev-parse HEAD").read().strip(),
        "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
        "note": "counts and labels only: no text, no file names. before = the retired reader majority; "
                "after = the geometric reference (segment_order.evaluate). Both from ONE reading per file.",
        "rule": "geometry: the reference order of a segment is its words by descending x0, read from "
                "pdfminer.six glyph boxes; a reader line is a position only when it is the exact reverse of "
                "that order (multiset match on the same page); no majority, no fallback",
        "constants": {"WORD_GAP": segment_order.WORD_GAP, "COLUMN_GAP": segment_order.COLUMN_GAP,
                      "LINE_OVERLAP": segment_order.LINE_OVERLAP,
                      "segment_order_min": thresholds["values"]["segment_order_min"]["value"]},
        # The rule is code: its digest travels with the numbers, so a regenerated artifact cannot be compared
        # with a later version of the rule by accident.
        "rule_sha256": hashlib.sha256(open(os.path.join(
            REPO, "conformance", "checks", "segment_order.py"), "rb").read()).hexdigest(),
        "thresholds_sha256": hashlib.sha256(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"),
                                                 "rb").read()).hexdigest(),
        "tree": _tree_state(a.out),
        "files": rows + tmp_rows,
    }
    if a.sweep:
        payload["sensitivity"] = sweep(cache, vocab,
                                       [(w, c) for w in (0.08, 0.12, 0.16) for c in (0.6, 1.0, 2.0, 3.0)])
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
