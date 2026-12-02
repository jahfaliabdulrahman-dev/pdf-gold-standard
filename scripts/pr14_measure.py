#!/usr/bin/env python3
"""PR-14 measurement — the product's own report, one `blind.check` per file, over the declared population.

WHY THE FULL CHECK AND NOT A REIMPLEMENTATION: the claim this PR must prove is «the file level and every other
signal are untouched, and the only difference is `letter-reversal`». A script that recomputed the classifier
would prove something about the script. So this runs the shipped `blind.check` — the exact function a customer's
file goes through — and records what it returned.

WHAT IS STORED (privacy): group, label, sha256, the file level, the overall level, and per reader the signal
ids with their level and cause, plus the `letter_reversal` numbers when they fired. No text, no page position,
no file name, no device path. `owner-NN` / `tmp-NN` / `calibration-NN` / `zatca-NN` / `doc:*` / `case:*` only.

WHAT IT COUNTS, because the assignment asks for it explicitly: per group, how many readers carried the new
numbers INSIDE an existing `visual-order` (the dedup branch) and how many carried a standalone `letter-reversal`
(the branch that must exist, and that no file in this population reaches).

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr14_measure.py --out /tmp/pr14.json
  env -u PYTHONPATH .venv/bin/python scripts/pr14_measure.py --only zatca --out /tmp/pr14-zatca.json
"""
import argparse
import collections
import glob
import json
import os
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.certificate import pipeline_commit                              # noqa: E402
from conformance.hashing import sha256_file                                       # noqa: E402
from conformance.corpus import cases as corpus_cases                              # noqa: E402
from conformance.checks import partial_reversal                                   # noqa: E402

from pr7_measure import DOCS, ZATCA_GLOB                                          # noqa: E402

THRESHOLDS = os.path.join(REPO, "arabic_pdf_check", "thresholds.json")


def population(a) -> list[tuple[str, str, str]]:
    """(group, label, path) for the declared population — the deployed files, no fixture build."""
    out: list[tuple[str, str, str]] = []
    for idx, path in enumerate(sorted(glob.glob(ZATCA_GLOB, recursive=True)), 1):
        out.append(("zatca", f"zatca-{idx:02d}", path))
    for label, rel in DOCS.items():
        path = os.path.join(REPO, rel)
        if os.path.exists(path):
            out.append(("house", f"doc:{label}", path))
        else:
            print(f"   absent: doc:{label} — {rel} (not built on this host, named not dropped)")
    for case in corpus_cases.load_all():
        path = os.path.join(a.cases_dir, f"{case['id']}.pdf")
        if os.path.exists(path):
            out.append(("clean", case["id"], path))
        else:
            print(f"   absent: {case['id']} — not built on this host, named not dropped")
    if not a.skip_owner and os.path.isdir(a.owner_dir or ""):
        manifest = os.path.join(a.owner_dir, "calibration.json")
        calib: set[str] = set()
        if os.path.exists(manifest):
            with open(manifest, encoding="utf-8") as fh:
                calib = {row["file"] for row in json.load(fh).get("files", [])}
        for name in sorted(os.listdir(a.owner_dir)):
            if not name.lower().endswith(".pdf"):
                continue
            label = "calibration-" + name.split("-")[-1].split(".")[0] if name in calib else None
            if label is None:
                idx = sorted(n for n in os.listdir(a.owner_dir)
                             if n.lower().endswith(".pdf")).index(name) + 1
                label = f"owner-{idx:02d}"
            out.append(("calibration" if name in calib else "owner", label,
                        os.path.join(a.owner_dir, name)))
    if os.path.isdir(a.owner_tmp or ""):
        for idx, name in enumerate(sorted(os.listdir(a.owner_tmp)), 1):
            if name.lower().endswith(".pdf"):
                out.append(("owner-tmp", f"tmp-{idx:02d}", os.path.join(a.owner_tmp, name)))
    if a.only:
        out = [row for row in out if row[0] == a.only or row[1] == a.only]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(REPO, "docs/checker-v0/measurements/pr14/report-signals.json"))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--owner-dir", default=os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", "")))
    ap.add_argument("--owner-tmp", default=os.path.expanduser(os.environ.get("OWNER_TMP_DIR", os.path.join(REPO, "owner-tmp"))))
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()

    from arabic_pdf_check import blind
    with open(THRESHOLDS, encoding="utf-8") as fh:
        thresholds = json.load(fh)
    commit, dirty = pipeline_commit()

    files = population(a)
    if not files:
        raise SystemExit("REFUSED — the population is empty; nothing to measure")

    rows, started = [], time.time()
    dedup = collections.Counter()
    standalone = collections.Counter()
    for n, (group, label, path) in enumerate(files, 1):
        t0 = time.time()
        try:
            report = blind.check(path, thresholds)
        except Exception as exc:                        # noqa: BLE001 — a refusal is data, not a crash
            rows.append({"group": group, "label": label, "sha256": sha256_file(path),
                         "refused": f"{type(exc).__name__}: {' '.join(str(exc).split())[:160]}"})
            print(f"[{n}/{len(files)}] {group}/{label} REFUSED: {type(exc).__name__}")
            continue
        readers = {}
        for name, row in report["readers"].items():
            sigs = [{"id": s["id"], "level": s["level"], "cause": s["cause"]} for s in row["signals"]]
            entry = {"risk": row["risk"], "signals": sigs}
            numbers = next((s["evidence"].get("letter_reversal") for s in row["signals"]
                            if "letter_reversal" in (s.get("evidence") or {})), None)
            alone = any(s["id"] == "letter-reversal" for s in row["signals"])
            if numbers:
                entry["letter_reversal"] = numbers
                dedup[group] += 1
            if alone:
                standalone[group] += 1
            readers[name] = entry
        rows.append({
            "group": group, "label": label, "sha256": sha256_file(path),
            "file_level": report["risk"]["file"]["level"],
            "overall_level": report["risk"]["level"],
            "causes": report["risk"]["causes"],
            # The FILE's own findings, not only the readers'. Without them the neutrality comparison cannot
            # see a file-level signal being added — and the round-2 rule adds exactly one.
            "file_signals": [{"id": s["id"], "level": s["level"], "cause": s["cause"]}
                             for s in report["signals"]],
            "readers": readers,
            "seconds": round(time.time() - t0, 2),
        })
        flag = "".join(sorted({s["id"] for r in readers.values() for s in r["signals"]
                               if s["id"] == "letter-reversal"}))
        print(f"[{n}/{len(files)}] {group}/{label} file={report['risk']['file']['level']} "
              f"overall={report['risk']['level']} {flag} {time.time() - t0:.1f}s")

    payload = {
        "pr": "PR-14",
        "head": commit,
        "dirty": dirty,
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "command": "env -u PYTHONPATH .venv/bin/python scripts/pr14_measure.py --out /tmp/pr14.json",
        "threshold": (thresholds["values"].get("letter_reversal_min") or {}).get("value"),
        "thresholds_has_the_key": "letter_reversal_min" in thresholds["values"],
        "thresholds_sha256": sha256_file(THRESHOLDS),
        "files": rows,
        "dedup_by_group": dict(sorted(dedup.items())),
        "standalone_by_group": dict(sorted(standalone.items())),
        "elapsed_seconds": round(time.time() - started, 1),
    }
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"\nwrote {out} — {len(rows)} file(s), {payload['elapsed_seconds']}s, head {commit[:7]} dirty={dirty}")
    print("dedup (numbers inside visual-order):", dict(sorted(dedup.items())))
    print("standalone letter-reversal       :", dict(sorted(standalone.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
