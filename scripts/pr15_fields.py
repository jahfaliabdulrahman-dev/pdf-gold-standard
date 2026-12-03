#!/usr/bin/env python3
"""PR-15 stage-A measurement CLI — a thin wrapper over the checker module.

The implementation lives in `arabic_pdf_check/form_fields.py` (the stage-A
code, unchanged) because the stage-B checker consumes the same rule. This
file keeps the stage-A commands working:

    env -u PYTHONPATH .venv/bin/python scripts/pr15_fields.py FILE.pdf --allow-text
    env -u PYTHONPATH .venv/bin/python scripts/pr15_fields.py FILE.pdf --guarded
"""
import argparse
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)

from arabic_pdf_check.form_fields import (  # noqa: E402,F401
    DATA, DATA_SHA256, analyze_field, classify_positional, field_tree,
    finalize_rule, join_pairs, literal_fire, probe, raw_fire, summarize, table,
    would_fire,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", nargs="+")
    parser.add_argument("--json", default="")
    parser.add_argument("--summary", action="store_true",
                        help="store lengths only (the default when --allow-text is absent)")
    parser.add_argument("--allow-text", action="store_true",
                        help="include /V and the drawn text; dummy fixtures only")
    parser.add_argument("--guarded", action="store_true",
                        help="print the guarded verdict per field (the stage-B rule)")
    a = parser.parse_args()
    allow = a.allow_text and not a.summary
    records = [probe(p, allow_text=allow) for p in a.pdf]
    for r in records:
        print(table(r))
        if a.guarded:
            for f in r.get("fields", []):
                print(f"  guarded #{f['field']} p{f['page']} = "
                      f"{str(would_fire(f, guarded=True)).lower()}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"schema": "pr15-fields/1", "data_sha256": DATA_SHA256,
                       "files": records}, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        print(f"\nwritten: {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
