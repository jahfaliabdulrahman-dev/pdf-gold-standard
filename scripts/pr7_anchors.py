#!/usr/bin/env python3
"""Write `measurements/pr7/lexical-anchors.json` — the owner's calibration readings, as numbers.

The two-sided lexical floor needs a population CI can never see: the three calibration files the owner
adjudicated by hand. This script turns the committed PR-7 artifact into the smallest thing the derivation
needs — per-reader ratios under both variants, the owner's verdict, and the hashes of the lexicon and the rule
they were measured with — so `checker_measure --skip-owner` reaches the same floor as a machine carrying the
private corpus.

    python3 scripts/pr7_anchors.py            # rewrite the anchors
    python3 scripts/pr7_anchors.py --check    # exit 1 if the file on disk differs

WHY A SEPARATE FILE AND NOT calibration.json:
  · `calibration.json` also carries file names and defect evidence; the anchors carry labels and numbers only,
    because the derivation has no business reading a document.
  · `calibration.json` records one lexicon's ratios, not "before and after the clitic route". The whole point of
    the anchors is the two variants side by side, which is what selects the shipped one.

THE MAPPING label -> verdict is by sha256, not by position: the owner corpus is read, each file's hash is looked
up in `calibration.json`, and only a hash match is accepted. A renamed file cannot silently change a verdict.
"""
import argparse
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

from conformance.checks import lexical                                          # noqa: E402

MEAS = os.path.join(REPO, "docs", "checker-v0", "measurements")
ARTIFACT = os.path.join(MEAS, "pr7", "lexical-before-after.json")
CALIBRATION = os.path.join(MEAS, "calibration.json")
OUT = os.path.join(MEAS, "pr7", "lexical-anchors.json")
LEXICAL_PY = os.path.join(REPO, "conformance", "checks", "lexical.py")
CORPUS = os.path.expanduser("~/Projects/.owner-corpus-55")

#: Which calibration files are an END of the rule, and which one is excluded. The verdict text is the owner's own
#: adjudication, quoted from `calibration.json`'s `defect` field — never inferred from `defect_types`, which tags
#: calibration-55 `lexical-validity` and calibration-51 `lam-alef-transposition` and so does not separate them.
NEGATIVE = {"calibration-12": "garbled words; all five readers below"}
POSITIVE = {"calibration-51": "the text is lexically valid"}
EXCLUDED = {"calibration-55": "lam-alef transposition: the lexical ratio is a symptom of the real defect, "
                              "so the file is neither a sound end nor a deceptive one"}


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verdict_for(label: str, corpus: str, calibration: dict) -> dict:
    """label -> the owner's verdict, proven by the file's sha256 and never by its position in a directory."""
    index = int(label.split("-")[1])
    files = sorted(glob.glob(os.path.join(corpus, "*.pdf")))
    if index > len(files):
        raise SystemExit(f"REFUSED — {label} is beyond the {len(files)} files in {corpus}")
    digest = sha256(files[index - 1])
    for row in calibration["files"]:
        if row.get("sha256") == digest:
            return {"sha256": digest, "defect": row["defect"], "defect_type": row.get("defect_type")}
    raise SystemExit(f"REFUSED — {label} hashes to {digest[:12]}, which no row of calibration.json names")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=CORPUS)
    ap.add_argument("--check", action="store_true", help="do not write; exit 1 if the committed file differs")
    a = ap.parse_args()

    artifact = json.load(open(ARTIFACT, encoding="utf-8"))
    calibration = json.load(open(CALIBRATION, encoding="utf-8"))
    min_runs = int(json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"),
                                  encoding="utf-8"))["values"]["lexical_min_runs"]["value"])
    rows = {r["label"]: r for r in artifact["files"]}

    anchors = {
        "schema_version": "1",
        "purpose": "the two graded ends of lexical-validity that the CI runner cannot measure: the owner's "
                   "calibration files, as per-reader ratios, under both variants of the rule",
        "artifact": os.path.relpath(ARTIFACT, REPO),
        "artifact_head": artifact["head"],
        "verdicts_from": os.path.relpath(CALIBRATION, REPO),
        "verdict_mapping": "by sha256 of the corpus file, not by position",
        "lexicon_sha256": sha256(lexical.SHIPPED_DATA),
        "lexical_py_sha256": sha256(LEXICAL_PY),
        "min_runs": min_runs,
        "variants": {
            "a": "no clitic route (main's rule; lexical.CLITIC_ROUTE = False)",
            "b": "the declared clitic route (lexical.is_known(..., allow_clitics=True))",
        },
        "shipped_variant": "a",
        "negatives": {}, "positives": {}, "excluded": {},
    }
    for bucket, labels in (("negatives", NEGATIVE), ("positives", POSITIVE), ("excluded", EXCLUDED)):
        for label, why in labels.items():
            row = rows.get(label)
            if row is None:
                raise SystemExit(f"REFUSED — {label} is not in {ARTIFACT}")
            judged = {n: v for n, v in row["readers"].items() if v["runs"] >= min_runs}
            if not judged:
                raise SystemExit(f"REFUSED — {label} has no reader at or above the {min_runs}-run floor")
            verdict = verdict_for(label, a.corpus, calibration)
            anchors[bucket][label] = {
                "owner_verdict": why,
                "defect": verdict["defect"],
                "by_reader": {
                    "a": {n: v["ratio_before"] for n, v in sorted(judged.items())},
                    "b": {n: v["ratio_after"] for n, v in sorted(judged.items())},
                },
            }

    gaps = {}
    for variant in ("a", "b"):
        neg = max(max(v["by_reader"][variant].values()) for v in anchors["negatives"].values())
        pos = min(min(v["by_reader"][variant].values()) for v in anchors["positives"].values())
        gaps[variant] = {"neg_max": round(neg, 4), "pos_min": round(pos, 4),
                         "gap": round(pos - neg, 4), "threshold": round((pos + neg) / 2, 2)}
    anchors["gaps_within_the_calibration_set_only"] = gaps
    anchors["note"] = ("These are the calibration ends ALONE. The full derivation also folds in the clean house "
                       "documents and the planted letter-swap measured on the runner (checker_measure.derive); "
                       "the calibration-51 minimum and the calibration-12 maximum are what it cannot measure.")

    text = json.dumps(anchors, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if a.check:
        current = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if current != text:
            print(f"STALE — {os.path.relpath(OUT, REPO)} does not match a fresh derivation")
            return 1
        print(f"ANCHORS CURRENT — {os.path.relpath(OUT, REPO)} reproduces from the artifact")
        return 0
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"written: {os.path.relpath(OUT, REPO)}")
    print("   gaps (calibration alone): " + json.dumps(gaps))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
