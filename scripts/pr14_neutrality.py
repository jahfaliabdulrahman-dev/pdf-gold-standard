#!/usr/bin/env python3
"""PR-14 neutrality — the same tool, run at `main` and at this branch, compared file by file.

The claim condition و has to prove: «the file level and every other signal and their places do not change on any
of the population; the only difference is the new numbers». A before/after of the SHIPPED checker is the only
form of that claim that cannot be satisfied by a script agreeing with itself.

What is compared, per (group, label):
  · the file level and the overall level;
  · the set of signal ids per reader, with their level and cause — added, removed, changed;
  · the reader risk level.
And what is EXPECTED, declared here rather than in prose afterwards:
  · no file level may change, in either direction;
  · no signal may be added or removed other than `letter-reversal`;
  · the only permitted addition to an existing signal is `letter_reversal` inside its evidence;
  · the overall level may change ONLY where a reader's risk rises because of the new signal — which on this
    population must be zero, and is counted, not asserted.

Usage:
  python3 scripts/pr14_neutrality.py --before /tmp/pr14-main.json --after /tmp/pr14-branch.json --out docs/...
"""
import argparse
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def index(payload: dict) -> dict[tuple[str, str], dict]:
    return {(f["group"], f["label"]): f for f in payload["files"]}


def signals(row: dict) -> dict[str, dict[str, tuple[str, str]]]:
    out = {name: {s["id"]: (s["level"], s["cause"]) for s in r["signals"]}
           for name, r in row["readers"].items()}
    # The file's own findings are compared too, under the reserved reader name `<file>`: a file-level signal
    # appearing or vanishing is exactly the change round 2 might make, and a comparison that cannot see it is
    # a comparison that would report NEUTRAL while the report grew a new claim.
    if "file_signals" in row:
        out["<file>"] = {s["id"]: (s["level"], s["cause"]) for s in row["file_signals"]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    before = json.load(open(a.before, encoding="utf-8"))
    after = json.load(open(a.after, encoding="utf-8"))
    b, f = index(before), index(after)

    missing = sorted(set(b) - set(f))
    extra = sorted(set(f) - set(b))
    changed_level, changed_overall, added, removed, reread = [], [], [], [], []
    for key in sorted(set(b) & set(f)):
        rb, rf = b[key], f[key]
        if rb.get("file_level") != rf.get("file_level"):
            changed_level.append({"key": list(key), "before": rb.get("file_level"),
                                  "after": rf.get("file_level")})
        if rb.get("overall_level") != rf.get("overall_level"):
            changed_overall.append({"key": list(key), "before": rb.get("overall_level"),
                                    "after": rf.get("overall_level")})
        sb, sf = signals(rb), signals(rf)
        for reader in sorted(set(sb) | set(sf)):
            ob, of = sb.get(reader, {}), sf.get(reader, {})
            for sid in sorted(set(of) - set(ob)):
                added.append({"file": list(key), "reader": reader, "signal": sid, "level": of[sid]})
            for sid in sorted(set(ob) - set(of)):
                removed.append({"file": list(key), "reader": reader, "signal": sid})
            for sid in sorted(set(ob) & set(of)):
                if ob[sid] != of[sid]:
                    reread.append({"file": list(key), "reader": reader, "signal": sid,
                                   "before": ob[sid], "after": of[sid]})

    # only `letter-reversal` may appear; anything else is a regression this PR must not ship
    unexpected = [x for x in added if x["signal"] != "letter-reversal"]
    stray_removed = [x for x in removed if x["signal"] != "letter-reversal"]
    stray_changed = [x for x in reread if x["signal"] != "letter-reversal"]
    # ROUND 2 declares one more permitted move: when every judged reader carries the words, the per-reader
    # findings collapse into ONE file-level finding. So `letter-reversal` may be added, removed or changed —
    # and nothing else may. The four floors are computed on top of that declaration, never relaxed by it.
    payload = {
        "before_head": before.get("head"), "after_head": after.get("head"),
        "files_before": len(before["files"]), "files_after": len(after["files"]),
        "missing": [list(k) for k in missing], "extra": [list(k) for k in extra],
        "file_level_changed": changed_level,
        "overall_level_changed": changed_overall,
        "signals_added": added, "signals_added_unexpected": unexpected,
        "signals_removed": removed, "signals_removed_unexpected": stray_removed,
        "signals_changed": reread, "signals_changed_unexpected": stray_changed,
        "declared_delta": {
            "rule": "letter-reversal may move: per-reader findings collapse into one file-level finding when "
                    "every judged reader carries the words (round 2, declared before the round was measured)",
            "added": sum(1 for x in added if x["signal"] == "letter-reversal"),
            "removed": sum(1 for x in removed if x["signal"] == "letter-reversal"),
            "changed": sum(1 for x in reread if x["signal"] == "letter-reversal"),
        },
        "verdict": ("NEUTRAL" if (not changed_level and not changed_overall and not unexpected
                                  and not stray_removed and not stray_changed and not missing and not extra)
                    else "MOVED"),
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"{len(b)} file(s) compared · verdict {payload['verdict']}")
    print(f"  file level changed: {len(changed_level)} · overall changed: {len(changed_overall)}")
    print(f"  signals added: {len(added)} (unexpected {len(unexpected)}) · removed {len(removed)} "
          f"(unexpected {len(stray_removed)}) · changed {len(reread)} (unexpected {len(stray_changed)}) "
          f"· missing {len(missing)} · extra {len(extra)}")
    print(f"  declared letter-reversal delta: added {payload['declared_delta']['added']} · "
          f"removed {payload['declared_delta']['removed']} · changed {payload['declared_delta']['changed']}")
    return 0 if payload["verdict"] == "NEUTRAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
