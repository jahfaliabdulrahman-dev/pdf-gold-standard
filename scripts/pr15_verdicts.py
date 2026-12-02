#!/usr/bin/env python3
"""PR-15 stage A — refresh eye-verdicts `source_sha256` from fields.json.

    env -u PYTHONPATH .venv/bin/python scripts/pr15_verdicts.py \
        --verdicts docs/checker-v0/measurements/pr15/eye-verdicts.json \
        --fields docs/checker-v0/measurements/pr15/fields.json

This is the derived half of `eye-verdicts.json`: the per-field verdicts stay
the agent's; only the fixture identity is refreshed. `build_all --install`
runs it after the fixtures/fields are collected, so a rebuilt fixture cannot
leave the verdicts pinned to a previous hash.
"""
import argparse
import json
import os

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "docs", "checker-v0", "measurements", "pr15")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verdicts", default=os.path.normpath(os.path.join(HERE, "eye-verdicts.json")))
    ap.add_argument("--fields", default=os.path.normpath(os.path.join(HERE, "fields.json")))
    ap.add_argument("--accept-eye", action="store_true",
                    help="the agent re-read the new crops and accepts the new fixture bytes")
    a = ap.parse_args()
    fields = json.load(open(a.fields, encoding="utf-8"))
    sha = {f["label"]: f.get("sha256") for f in fields.get("files", [])}
    verdicts = json.load(open(a.verdicts, encoding="utf-8"))
    field_labels = set(sha)
    verdict_labels = {f.get("label") for f in verdicts.get("files", [])}
    if field_labels != verdict_labels:
        extra = sorted(field_labels - verdict_labels)
        unknown = sorted(verdict_labels - field_labels)
        raise SystemExit("REFUSED — label sets differ; fields without a verdict: "
                         + (", ".join(extra) or "—") + "; verdicts without a field: "
                         + (", ".join(unknown) or "—"))
    stale = [f.get("label") for f in verdicts.get("files", [])
             if f.get("source_sha256") != sha.get(f.get("label"))]
    if not a.accept_eye:
        if stale:
            raise SystemExit("REFUSED — eye verdicts do not match the new fixtures: "
                             + ", ".join(stale) + "; re-read the crops, then --accept-eye")
        print(f"consistent: {len(verdicts.get('files', []))} source_sha256 in {a.verdicts}")
        return 0
    for f in verdicts.get("files", []):
        f["source_sha256"] = sha.get(f["label"])
    verdicts["read_at"] = __import__("time").strftime("%Y-%m-%d")
    with open(a.verdicts, "w", encoding="utf-8") as fh:
        json.dump(verdicts, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"accepted {len(verdicts.get('files', []))} source_sha256 in {a.verdicts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
