#!/usr/bin/env python3
"""PR-11 measurement — the run key (unchanged) and the island key (new), one reading per file.

The artifact carries LABELS, COUNTS and per-position DIGESTS only: no text and no file names (the owner and
vendor samples are measured without publishing either). A digest is `sha256(page + words)` truncated to 16
hex characters — enough to compare two trees position by position, useless as text.

`before` in the comparison is the run scope; the run pass is the same code as `main` (the island pass only
adds a second loop). `after` is both scopes. `scripts/pr11_compare.py` matches the run digests against a
measurement of `main` and refuses a dropped one.

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr11_measure.py --out /tmp/pr11-branch.json
  env -u PYTHONPATH .venv/bin/python scripts/pr11_measure.py --skip-owner --out /tmp/pr11-smoke.json
"""
import argparse
import glob
import json
import os
import shlex
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.certificate import pipeline_commit                              # noqa: E402
from conformance.checks import lexical, segment_order                            # noqa: E402
from conformance.hashing import sha256_file                                      # noqa: E402
from pr7_measure import population                                               # noqa: E402
from reading import read_once                                                     # noqa: E402
from pr11_common import digest as _digest                                           # noqa: E402


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _scope(position) -> str:
    return position.get("scope") or segment_order.SCOPE_RUN   # a `main` position has no scope; it is a run


def summarise(path: str, thresholds: dict, vocab: frozenset[str]) -> tuple[dict, list[dict]]:
    """One file: ONE reading (`reading.read_once`) and the geometric verdicts — no vote anywhere.

    The reading is the shared one since PR-12; before that this function called `pr8_measure.measure`, which ran
    the retired majority on every file of the population to build a column PR-11 does not publish. The published
    shape is unchanged: the same levels, the same reference tag, the same counters.
    """
    read = read_once(path, thresholds)
    texts, pages, boxes = read["texts"], read["pages"], read["boxes"]
    reference = segment_order.reference_pages(boxes) if boxes else None
    found, stats = segment_order.evaluate(texts, vocab, reference, pages)
    risky_keys = sum(1 for page in (reference or [])
                     if int(page.get("page_la") or 0) > int(page.get("page_ar") or 0)
                     for _key in (page.get("islands") or []))
    risky_positions = sum(1 for p in (pos for reader in found.values() for pos in reader)
                          if _scope(p) == segment_order.SCOPE_ISLAND and reference
                          and 0 < p["page"] <= len(reference)
                          and int(reference[p["page"] - 1].get("page_la") or 0)
                          > int(reference[p["page"] - 1].get("page_ar") or 0))
    two_word_keys = sum(1 for page in (reference or []) for key in (page.get("islands") or [])
                        if len(key["words"]) == 2)
    readers = {}
    positions_out = []
    for name in texts:
        positions = found.get(name) or []
        run = [p for p in positions if _scope(p) == segment_order.SCOPE_RUN]
        island = [p for p in positions if _scope(p) == segment_order.SCOPE_ISLAND]
        readers[name] = {
            "run": len(run), "island": len(island), "total": len(positions),
            "run_digests": sorted(_digest(p["page"], p["words"]) for p in run),
            "island_digests": sorted(_digest(p["page"], p["words"]) for p in island),
            "two_word_islands": sum(1 for p in island if len(p["words"]) == 2),
        }
        for p in positions:
            positions_out.append({"reader": name, "scope": _scope(p), "page": p["page"],
                                  "band": p.get("band"), "run": p.get("run"),
                                  "words": p["words"], "reversed_of": p["reversed_of"],
                                  "reader_line": p.get("reader_line")})
    return {
        "file_level": read["file_level"], "overall_level": read["overall_level"],
        "reference": "geometry" if reference is not None else "no glyph positions", "readers": readers,
        "run": {k: stats.get(k, 0) for k in ("judged", "unmatched", "correct")},
        "island": {**{k: stats.get(k, 0) for k in (
            "island_keys", "island_ltr", "island_short", "island_letter",
            "island_lines_guarded", "island_lines_judged", "island_lines_correct",
            "island_lines_unmatched", "island_lines_other")},
            "two_word_keys": two_word_keys, "risky_keys": risky_keys,
            "risky_positions": risky_positions},
    }, positions_out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner-dir", default=os.path.expanduser(
        os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO))
    ap.add_argument("--owner-tmp", default=os.path.join(REPO, "owner-tmp"))
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--allow-missing", action="append", default=[], metavar="KEY=REASON")
    ap.add_argument("--out", required=True)
    ap.add_argument("--positions-out", default=None,
                    help="optional scratch file with the positions and their words, for the manual page check")
    a = ap.parse_args()
    # THE TREE THIS RUN STARTED ON (PR-12). Read BEFORE the first file: a run of 161 files takes minutes, and
    # reading the state at the END lets an edit during the run stamp a clean start as dirty — or, worse, a dirty
    # start as clean. The process runs the code it imported, so the start is what the artifact must name.
    head, dirty = pipeline_commit()

    thresholds = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
    vocab = lexical.lexicon()
    files = population(None if a.skip_owner else a.owner_dir, a.cases_dir, a.docs_dir, a.allow_missing)
    owner_tmp = sorted(glob.glob(os.path.join(os.path.abspath(a.owner_tmp), "*.pdf")), key=os.path.basename)
    print(f"{len(files)} declared file(s) + {len(owner_tmp)} owner-tmp file(s)", flush=True)

    rows = []
    positions_rows = []
    zatca_no = 0
    for i, (group, label, path) in enumerate(files, 1):
        label_out = label
        if group == "zatca":
            # The SDK samples are public, but the artifact's contract is labels only: `zatca-NN`, never the
            # vendor's file name. The order is the measured population's order.
            zatca_no += 1
            label_out = f"zatca-{zatca_no:02d}"
        try:
            got, positions = summarise(path, thresholds, vocab)
        except Exception as exc:                     # noqa: BLE001 — named, never a silent zero
            rows.append({"group": group, "label": label_out, "sha256": sha256_file(path),
                         "error": type(exc).__name__})
            print(f"  {i:3}/{len(files)} {group:12} {label_out:22} ERROR {type(exc).__name__}", flush=True)
            continue
        rows.append({"group": group, "label": label_out, "sha256": sha256_file(path), **got})
        positions_rows.append({"group": group, "label": label_out, "positions": positions})
        print(f"  {i:3}/{len(files)} {group:12} {label_out:22} "
              f"run={sum(r['run'] for r in got['readers'].values())} "
              f"island={sum(r['island'] for r in got['readers'].values())} "
              f"keys={got['island']['island_keys']} ltr={got['island']['island_ltr']}", flush=True)
    for i, path in enumerate(owner_tmp, 1):
        try:
            got, positions = summarise(path, thresholds, vocab)
        except Exception as exc:                     # noqa: BLE001
            rows.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "sha256": sha256_file(path),
                         "error": type(exc).__name__})
            continue
        rows.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "sha256": sha256_file(path), **got})
        positions_rows.append({"group": "owner-tmp", "label": f"tmp-{i:02d}", "positions": positions})
        print(f"  tmp {i:3}/{len(owner_tmp)} tmp-{i:02d} run={sum(r['run'] for r in got['readers'].values())} "
              f"island={sum(r['island'] for r in got['readers'].values())}", flush=True)

    payload = {
        "generated_at": _now(),
        "head": head, "dirty": dirty,
        "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
        "scope": segment_order.SCOPE_RUN if not hasattr(segment_order, "line_keys")
        else f"{segment_order.SCOPE_RUN}+{segment_order.SCOPE_ISLAND}",
        "note": "labels, counts and per-position digests only; no text, no file names. run = the shipped run "
                "key; island = the PR-11 line key across a Latin island.",
        "constants": {"WORD_GAP": segment_order.WORD_GAP, "COLUMN_GAP": segment_order.COLUMN_GAP,
                      "LINE_OVERLAP": segment_order.LINE_OVERLAP,
                      "ISLAND_MIN_WORDS": getattr(segment_order, "ISLAND_MIN_WORDS", 0),
                      "segment_order_min": thresholds["values"]["segment_order_min"]["value"]},
        "rows": rows,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    if a.positions_out:
        os.makedirs(os.path.dirname(os.path.abspath(a.positions_out)), exist_ok=True)
        with open(a.positions_out, "w", encoding="utf-8") as handle:
            json.dump(positions_rows, handle, ensure_ascii=False, indent=1)
            handle.write("\n")
        print(f"positions (scratch): {a.positions_out}")
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
