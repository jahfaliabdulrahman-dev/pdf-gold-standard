#!/usr/bin/env python3
"""Before/after diff of `segment-order` positions between two checkouts (PR-9, conditions ب/ج/د).

Reads the two `--positions` files `scripts/pr9_silence.py` writes (one per checkout) and reports, per group and
reader: positions before, positions after, KEPT, DROPPED and NEW, matched by the only key that names a place —
(page, words). Also prints the coverage and the cause tallies the two tally files carry, so the report's numbers
come from one run and not from typing.

`dropped` is the number condition ب must see at zero; `new` is the population condition هـ inspects by eye.
"""
from __future__ import annotations

import argparse
import collections
import json


def key(reader: str, page: int | None, words: list[str]) -> tuple:
    return reader, page, tuple(words)


def load(path: str) -> dict[tuple, dict]:
    out: dict[tuple, dict] = {}
    for row in json.load(open(path, encoding="utf-8")):
        for pos in row["positions"]:
            out[(row["group"], row["label"]) + key(row["reader"], pos["page"], pos["words"])] = {
                "group": row["group"], "label": row["label"], "reader": row["reader"],
                "page": pos["page"], "line": pos["line"], "band": pos.get("band")}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--before-tally", default=None)
    ap.add_argument("--after-tally", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    before, after = load(a.before), load(a.after)
    groups: dict[str, dict] = {}
    labels = {k[:2] for k in list(before) + list(after)}
    per_group_label: dict[str, list[str]] = collections.defaultdict(list)
    for group, label in labels:
        if label not in per_group_label[group]:
            per_group_label[group].append(label)

    for group in sorted(per_group_label):
        for label in sorted(per_group_label[group]):
            for reader in sorted({k[2] for k in list(before) + list(after) if k[0] == group and k[1] == label} or {""}):
                b = {k for k in before if k[0] == group and k[1] == label and k[2] == reader}
                f = {k for k in after if k[0] == group and k[1] == label and k[2] == reader}
                if not b and not f:
                    continue
                bucket = groups.setdefault(group, {"before": 0, "after": 0, "kept": 0, "dropped": 0,
                                                   "new": 0, "dropped_list": [], "readers": {}})
                bucket["before"] += len(b)
                bucket["after"] += len(f)
                bucket["kept"] += len(b & f)
                bucket["dropped"] += len(b - f)
                bucket["new"] += len(f - b)
                rd = bucket["readers"].setdefault(reader, {"before": 0, "after": 0, "kept": 0,
                                                           "dropped": 0, "new": 0})
                rd["before"] += len(b)
                rd["after"] += len(f)
                rd["kept"] += len(b & f)
                rd["dropped"] += len(b - f)
                rd["new"] += len(f - b)
                for k in sorted(b - f, key=lambda k: (k[3] or 0, k[4])):
                    bucket["dropped_list"].append({"label": label, "reader": reader, "page": k[3],
                                                   "words": list(k[4])})

    payload = {"groups": groups}
    if a.before_tally and a.after_tally:
        tb = json.load(open(a.before_tally, encoding="utf-8"))
        ta = json.load(open(a.after_tally, encoding="utf-8"))
        payload["coverage"] = {
            g: {"before": tb["groups"].get(g, {}).get("coverage"), "after": ta["groups"].get(g, {}).get("coverage"),
                "matched_before": tb["groups"].get(g, {}).get("matched"),
                "matched_after": ta["groups"].get(g, {}).get("matched"),
                "judged_before": tb["groups"].get(g, {}).get("majority_judged"),
                "judged_after": ta["groups"].get(g, {}).get("majority_judged")}
            for g in sorted(set(tb["groups"]) | set(ta["groups"]))}
        payload["causes"] = {g: {"before": tb["groups"].get(g, {}).get("causes"),
                                 "after": ta["groups"].get(g, {}).get("causes")}
                            for g in sorted(set(tb["groups"]) | set(ta["groups"]))}
        payload["totals"] = {"before": tb.get("total"), "after": ta.get("total")}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(text + "\n")

    print(f"{'group':12} {'before':>7} {'after':>7} {'kept':>6} {'dropped':>8} {'new':>5}  coverage before -> after")
    for g, row in groups.items():
        cov = payload.get("coverage", {}).get(g, {})
        print(f"{g:12} {row['before']:7} {row['after']:7} {row['kept']:6} {row['dropped']:8} {row['new']:5}"
              f"  {cov.get('before')} -> {cov.get('after')}")
    if payload.get("causes"):
        print("\ncauses:")
        for g, row in payload["causes"].items():
            parts = []
            for cause in sorted(set(row["before"]) | set(row["after"])):
                b, af = row["before"].get(cause), row["after"].get(cause)
                if b != af:
                    parts.append(f"{cause} {b}->{af}")
            print(f"  {g:12} " + ("; ".join(parts) if parts else "unchanged"))
    dropped = [(g, r) for g, row in groups.items() for r in row["dropped_list"]]
    if dropped:
        print(f"\nDROPPED ({len(dropped)}):")
        for group, row in dropped[:40]:
            print(f"  {group:12} {row['label']:10} {row['reader']:9} p{row['page']} {len(row['words'])}w "
                  + " ".join(row["words"][:5]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
