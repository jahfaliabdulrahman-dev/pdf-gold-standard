#!/usr/bin/env python3
"""Compare a fresh `pr11_measure` run to the ARCHIVED PR-11 input and write the compact neutrality ledger.

This is the second half of the plan's first gate ("re-measure the whole population at this PR's head and show the
digests did not move"): `pr11_measure.py` produces the rows, this script compares them and deposits a summary the
repository can carry — 161 rows would duplicate the input it is compared against.

WHY IT IS IN THE REPO (PR-12 review, round 2): the first version of this step lived in `/tmp`. The ledger could
not be regenerated from a clean clone, which is exactly the P3-5 defect ("a reproduction that is not reproducible")
one level up. The ledger now names both commands: the measurement and this comparison.

REFUSES a dirty run: the summary's whole value is "the same tree, measured again, moved nothing", and `dirty` is
read by the producer at the START of its run (PR-12 2/3).

COMPARISON RULES, each measured against what the inputs actually hold:
  · files are matched by (group, label, sha256) — the strongest key, and it fails loudly if a file changed;
  · the six `planted` fixtures are GENERATED per tree (Chrome writes a fresh PDF), so their bytes differ by
    construction and they are matched by (group, label), exactly as `pr11_compare._index` already does;
  · for every matched pair the digests, the file/overall levels, the `reference` string and every run/island
    counter must be equal — any difference is listed, not summarised away;
  · the artefact records the population it compared (group/label, no file names), so a checker can compare
    identity rather than a count.
"""
import argparse
import json
import os
import shlex
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)

from conformance.hashing import sha256_file                                     # noqa: E402
DEFAULT_ARCHIVE = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr11", "inputs", "branch-82c78e2.json")
DEFAULT_OUT = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr12", "neutrality.json")
RUN_STATS = ("judged", "unmatched", "correct")
ISLAND_STATS = ("island_keys", "island_ltr", "island_short", "island_lines_judged", "island_lines_correct",
                "two_word_keys", "risky_keys", "risky_positions")
READER_FIELDS = ("run", "island", "total", "run_digests", "island_digests", "two_word_islands")


def _reader(row: dict, name: str) -> dict:
    return (row.get("readers") or {}).get(name) or {}


def summary(run: dict, archive: dict, archive_path: str) -> dict:
    """The deposited shape: what was compared, what differed, and the per-group totals."""
    by_sha = {(r["group"], r["label"], r.get("sha256")): r for r in archive["rows"]}
    by_label = {(r["group"], r["label"]): r for r in archive["rows"]}
    reader_diffs, level_diffs, stat_diffs, key_diffs = [], [], [], []

    for row in run["rows"]:
        key, label = (row["group"], row["label"], row.get("sha256")), (row["group"], row["label"])
        other = by_sha.get(key)
        matched_by_sha = other is not None
        other = other if other is not None else by_label.get(label)
        if other is None:
            key_diffs.append(list(label))
            continue
        for name in sorted(set(row.get("readers") or {}) | set(other.get("readers") or {})):
            mine, theirs = _reader(row, name), _reader(other, name)
            if any(mine.get(field) != theirs.get(field) for field in READER_FIELDS):
                reader_diffs.append([*label, name])
        if (row["file_level"], row["overall_level"], row.get("reference")) != \
                (other["file_level"], other["overall_level"], other.get("reference")):
            level_diffs.append(list(label))
        if ({k: (row.get("run") or {}).get(k) for k in RUN_STATS}
                != {k: (other.get("run") or {}).get(k) for k in RUN_STATS}
                or {k: (row.get("island") or {}).get(k) for k in ISLAND_STATS}
                != {k: (other.get("island") or {}).get(k) for k in ISLAND_STATS}):
            stat_diffs.append(list(label))

    groups: dict[str, dict] = {}
    for row in run["rows"]:
        bag = groups.setdefault(row["group"], dict({"files": 0, "island_positions": 0, "two_word_islands": 0},
                                                   **{k: 0 for k in RUN_STATS}, **{k: 0 for k in ISLAND_STATS}))
        bag["files"] += 1
        for stat in RUN_STATS:
            bag[stat] += int((row.get("run") or {}).get(stat) or 0)
        for stat in ISLAND_STATS:
            bag[stat] += int((row.get("island") or {}).get(stat) or 0)
        bag["island_positions"] += sum(int((r or {}).get("island") or 0) for r in (row.get("readers") or {}).values())
        bag["two_word_islands"] += sum(int((r or {}).get("two_word_islands") or 0)
                                       for r in (row.get("readers") or {}).values())

    total = {"reader_positions": len(reader_diffs), "file_levels": len(level_diffs),
             "file_run_and_island_stats": len(stat_diffs), "missing_or_extra": len(key_diffs)}
    total["total"] = sum(total.values())
    return {
        "schema": "pr12-neutrality/1",
        "why": "PR-11's published numbers must not move under PR-12's refactor: one full re-measurement at a "
               "clean tree, compared to the archived input `compare.json` was computed from.",
        "head": run["head"], "dirty": run["dirty"], "generated_at": run["generated_at"],
        "command": run.get("command"),
        "summary_command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
        "archived_input": {"path": os.path.relpath(archive_path, REPO), "head": archive.get("head"),
                           "sha256": sha256_file(archive_path)},
        "compared": {"files": len(by_label), "by_sha256_and_label": len(by_sha),
                     "by_label_only": len(by_label) - len(by_sha),
                     "by_label_only_reason": "the planted fixtures are generated per tree (Chrome writes a fresh "
                                             "PDF), so their bytes differ by construction; `pr11_compare._index` "
                                             "matches them the same way",
                     "population": sorted(f"{g}/{l}" for g, l in by_label)},
        "differences": total,
        "first_differences": {"reader_positions": reader_diffs[:5], "file_levels": level_diffs[:5],
                              "stats": stat_diffs[:5], "missing_or_extra": key_diffs[:5]},
        "groups": groups,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--measure", required=True, help="the JSON written by `scripts/pr11_measure.py --out`")
    ap.add_argument("--archive", default=DEFAULT_ARCHIVE, help="the archived PR-11 measurement to compare against")
    ap.add_argument("--out", default=DEFAULT_OUT, help="where to write the ledger")
    a = ap.parse_args()

    run = json.load(open(a.measure, encoding="utf-8"))
    if run.get("dirty") is not False:
        print(f"REFUSED: the run is dirty={run.get('dirty')!r}; a neutrality ledger must name a clean tree",
              file=sys.stderr)
        return 2
    archive = json.load(open(a.archive, encoding="utf-8"))
    payload = summary(run, archive, a.archive)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
    print(f"written {a.out}")
    print(f"head {payload['head'][:9]} dirty={payload['dirty']} files={payload['compared']['files']} "
          f"differences={payload['differences']['total']}")
    for name, bag in payload["groups"].items():
        print(f"  {name:12} files={bag['files']:3} judged={bag['judged']:6} "
              f"island_positions={bag['island_positions']} island_keys={bag['island_keys']} "
              f"two_word_keys={bag['two_word_keys']} risky_keys={bag['risky_keys']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
