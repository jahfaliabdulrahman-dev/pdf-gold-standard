#!/usr/bin/env python3
"""Compare two `pr11_measure.py` artifacts — `main` and the branch — position by position.

The run pass is the shipped rule and must be identical: every `main` run digest must exist in the branch
(condition ج: zero dropped) and every branch run digest must exist in `main` (no silent new run position,
which would be a change to the shipped rule rather than the new key). Island digests are new by construction.

Output: counts per group, the dropped/new run positions (labels and counts only), the island positions for the
manual check (labels, page, band, run and word COUNT — no words), and every file whose file level changed
(condition ط).

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr11_compare.py --main /tmp/pr11-main.json \
      --branch /tmp/pr11-branch.json --out docs/checker-v0/measurements/pr11/compare.json
"""
import argparse
import collections
import json
import os
import shlex
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from conformance.certificate import pipeline_commit                        # noqa: E402


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _index(payload: dict) -> dict:
    """(group, label, sha) → row. The planted fixtures are GENERATED per tree (Chrome writes a fresh PDF), so
    their bytes differ by construction; they are matched by (group, label) and their positions are 0 in both.
    Owner, SDK, house, calibration and owner-tmp files are the same bytes and keep the sha in the key."""
    return {(row["group"], row["label"],
             "" if row["group"] == "planted" else row["sha256"]): row
            for row in payload.get("rows") or []}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--main", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    # The tree this run STARTED on (PR-12): read before the first file, not after the last one.
    head, dirty = pipeline_commit()
    main = json.load(open(a.main, encoding="utf-8"))
    branch = json.load(open(a.branch, encoding="utf-8"))
    mrows, brows = _index(main), _index(branch)

    groups = {}
    dropped, fresh, island_positions, level_changes, run_stat_changes, errors = [], [], [], [], [], []
    position_changes = []
    for key, row in brows.items():
        group, label, _sha = key
        if row.get("error"):
            errors.append({"group": group, "label": label, "side": "branch", "error": row["error"]})
            continue
        other = mrows.get(key)
        if other is None or other.get("error"):
            errors.append({"group": group, "label": label, "side": "main",
                           "error": (other or {}).get("error", "missing from main")})
            continue
        g = groups.setdefault(group, {"files": 0, "main_run": 0, "branch_run": 0, "dropped": 0,
                                      "main_run_judged": 0, "branch_run_judged": 0,
                                      "main_run_unmatched": 0, "branch_run_unmatched": 0,
                                      "main_run_correct": 0, "branch_run_correct": 0,
                                      "main_positions": 0, "branch_positions": 0,
                                      "position_changes": 0,
                                      "new_run": 0, "island": 0, "island_positions_total": 0,
                                      "island_keys": 0, "island_ltr": 0, "island_short": 0,
                                      "island_letter": 0, "island_lines_judged": 0,
                                      "island_lines_correct": 0, "island_lines_unmatched": 0,
                                      "island_lines_other": 0, "island_lines_guarded": 0,
                                      "two_word_islands": 0, "two_word_keys": 0,
                                      "risky_keys": 0, "risky_positions": 0})
        g["files"] += 1
        before_readers = set((other.get("readers") or {}).keys())
        after_readers = set((row.get("readers") or {}).keys())
        if before_readers != after_readers:
            errors.append({"group": group, "label": label, "side": "reader-set",
                           "error": f"main={sorted(before_readers)} branch={sorted(after_readers)}"})
        # The run stats are per FILE (one blind pass over every reader), so they are compared once per row,
        # not once per reader — a per-reader add overstates a changed file by the jury size.
        if (row.get("run") or {}) != (other.get("run") or {}):
            run_stat_changes.append({"group": group, "label": label,
                                     "main": other.get("run"), "branch": row.get("run")})
        for stat in ("judged", "unmatched", "correct"):
            g[f"main_run_{stat}"] += int((other.get("run") or {}).get(stat) or 0)
            g[f"branch_run_{stat}"] += int((row.get("run") or {}).get(stat) or 0)
        for reader, mine in (row.get("readers") or {}).items():
            before = (other.get("readers") or {}).get(reader) or {}
            # Counters, not sets: a dropped duplicate position has the same digest as a kept one and would
            # disappear from a set difference. The count equality is the claim; the digests are its witness.
            before_run = collections.Counter(before.get("run_digests") or [])
            after_run = collections.Counter(mine.get("run_digests") or [])
            g["main_run"] += sum(before_run.values())        # positions, including duplicate digests
            g["branch_run"] += sum(after_run.values())
            g["main_positions"] += int(before.get("run") or 0)
            g["branch_positions"] += int(mine.get("run") or 0)
            if before_run != after_run or int(before.get("run") or 0) != int(mine.get("run") or 0):
                g["position_changes"] += 1
                position_changes.append({"group": group, "label": label, "reader": reader,
                                         "main": int(before.get("run") or 0),
                                         "branch": int(mine.get("run") or 0)})
            for digest, count in sorted((before_run - after_run).items()):
                g["dropped"] += count
                dropped.extend({"group": group, "label": label, "reader": reader, "digest": digest}
                               for _ in range(count))
            for digest, count in sorted((after_run - before_run).items()):
                g["new_run"] += count
                fresh.extend({"group": group, "label": label, "reader": reader, "digest": digest}
                             for _ in range(count))
            islands = mine.get("island_digests") or []
            g["island"] += len(islands)
            g["island_positions_total"] += int(mine.get("island") or 0)
            g["two_word_islands"] += int(mine.get("two_word_islands") or 0)
            for digest in islands:
                island_positions.append({"group": group, "label": label, "reader": reader,
                                         "digest": digest})
        # The island stats are per FILE (one reference and one reader-side pass for every reader), so they
        # are added ONCE per row, never once per reader — a per-reader add multiplied them by the jury size.
        if row.get("island"):
            for stat in ("island_keys", "island_ltr", "island_short", "island_letter",
                         "island_lines_judged", "island_lines_correct", "island_lines_unmatched",
                         "island_lines_other", "island_lines_guarded", "two_word_keys",
                         "risky_keys", "risky_positions"):
                g[stat] += int(row["island"].get(stat) or 0)
        if row.get("file_level") != other.get("file_level") or \
                row.get("overall_level") != other.get("overall_level"):
            level_changes.append({"group": group, "label": label,
                                  "main": [other.get("file_level"), other.get("overall_level")],
                                  "branch": [row.get("file_level"), row.get("overall_level")]})
    for group, g in groups.items():
        if g["main_positions"] != g["branch_positions"]:
            g["position_changes"] += 1
            position_changes.append({"group": group, "label": "*", "reader": "*",
                                     "main": g["main_positions"], "branch": g["branch_positions"]})

    for key in mrows.keys() - brows.keys():
        errors.append({"group": key[0], "label": key[1], "side": "branch", "error": "missing from branch"})

    payload = {
        "generated_at": _now(),
        # The PRODUCER, named separately from its inputs (PR-12). Before this, the artifact recorded only the
        # heads of the two measurement files: the compare step ran at a later commit (`abe0def`) while every
        # head in the file pointed at `82c78e2`/`161dcb7`, so "the artifact head" was ambiguous by construction.
        "producer": {"head": head, "dirty": dirty,
                     "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)]
                                           + sys.argv[1:])},
        "main": {"head": main.get("head"), "generated_at": main.get("generated_at")},
        "branch": {"head": branch.get("head"), "generated_at": branch.get("generated_at")},
        "groups": groups,
        "dropped_run": dropped,
        "new_run": fresh,
        "island_positions": sorted(island_positions, key=lambda r: (r["group"], r["label"], r["reader"])),
        "level_changes": level_changes,
        "run_stat_changes": run_stat_changes,
        "position_changes": position_changes,
        "errors": errors,
        "summary": {
            "dropped_run": len(dropped), "new_run": len(fresh), "island": len(island_positions),
            "level_changes": len(level_changes), "run_stat_changes": len(run_stat_changes),
            "position_changes": len(position_changes), "errors": len(errors),
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(json.dumps(payload["summary"], ensure_ascii=False))
    for group, g in sorted(groups.items()):
        print(group, g)
    if errors:
        print("ERRORS", errors[:5])
    return 0 if not dropped and not fresh and not run_stat_changes and not position_changes \
        and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
