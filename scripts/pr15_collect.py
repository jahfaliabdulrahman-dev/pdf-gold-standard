#!/usr/bin/env python3
"""PR-15 stage A — assemble `fields.json` from the labelled fixtures.

    env -u PYTHONPATH .venv/bin/python scripts/pr15_collect.py
    env -u PYTHONPATH .venv/bin/python scripts/pr15_collect.py \
        --fixtures /tmp/pr15-lo/fixtures --out /tmp/pr15-lo/fields.json

This is the generator the committed `fields.json` names: one probe per
labelled fixture, the absolute `path` replaced by the label (no device path),
the label kept for the eye table, and the declared/raw/guarded `rule_inputs`
written by the probe. No field value is dropped here: the fixtures are the
dummy set and `--allow-text` is intentional.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

import pr15_fields  # noqa: E402

DEFAULT_FIXTURES = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15", "fixtures")
LABELS = (
    ("A-chrome", "A-chrome-filled.pdf"),
    ("A-rebuilt", "A-rebuilt.pdf"),
    ("A-needtrue", "A-needtrue.pdf"),
    ("Latin", "latin-filled.pdf"),
    ("Empty", "form-empty.pdf"),
    ("Preview", "preview-filled.pdf"),
    ("pypdf-true", "pypdf-true.pdf"),
    ("pypdf-false", "pypdf-false.pdf"),
    ("LibreOffice", "lo-form.pdf"),
    ("C-ours-flat", "C-ours-flat.pdf"),
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default=DEFAULT_FIXTURES)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(DEFAULT_FIXTURES), "fields.json"))
    a = ap.parse_args()
    records = []
    for label, name in LABELS:
        path = os.path.join(a.fixtures, name)
        if not os.path.exists(path):
            raise SystemExit(f"REFUSED — missing fixture: {path}")
        record = pr15_fields.probe(path, allow_text=True)
        record["label"] = label
        record["path"] = label
        records.append(record)
    payload = {
        "schema": "pr15-fields/1",
        "data_sha256": pr15_fields.DATA_SHA256,
        "command": ("env -u PYTHONPATH .venv/bin/python scripts/pr15_collect.py "
                    "--fixtures docs/checker-v0/measurements/pr15/fixtures "
                    "--out docs/checker-v0/measurements/pr15/fields.json"),
        "files": records,
    }
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"wrote {a.out} — {len(records)} labelled fixture(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
