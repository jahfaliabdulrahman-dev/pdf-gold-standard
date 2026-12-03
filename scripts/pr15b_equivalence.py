#!/usr/bin/env python3
"""PR-15b condition B — the checker rule = `pr15_fields.py --guarded`, field by field.

For every one of the ten stage-A fixtures this runs:
  · the checker's per-field verdict (`form_field_signals.evaluate`);
  · `scripts/pr15_fields.py --guarded` (the stage-A CLI) and parses each field;
  · the expected table the assignment declared before the measurement.

A single mismatch exits 1. The artifact is `docs/checker-v0/measurements/pr15b/equivalence.json`.
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)

from arabic_pdf_check import form_field_signals as fs  # noqa: E402

M = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15")
FIX = os.path.join(M, "fixtures")
LABELS = (("A-chrome", "A-chrome-filled.pdf"), ("A-rebuilt", "A-rebuilt.pdf"),
          ("A-needtrue", "A-needtrue.pdf"), ("Latin", "latin-filled.pdf"),
          ("Empty", "form-empty.pdf"), ("Preview", "preview-filled.pdf"),
          ("pypdf-true", "pypdf-true.pdf"), ("pypdf-false", "pypdf-false.pdf"),
          ("LibreOffice", "lo-form.pdf"), ("C-ours-flat", "C-ours-flat.pdf"))
# Declared in the assignment before this measurement.
EXPECTED = {
    "A-chrome": {"fields_arabic": 4, "fields_separated": 4, "fields_missing_letters": 0,
                 "fields_empty_ap": 0, "signals": [("form-field-appearance", "high")]},
    "A-rebuilt": {"fields_arabic": 4, "fields_separated": 4, "fields_missing_letters": 0,
                  "fields_empty_ap": 0, "signals": [("form-field-appearance", "high")]},
    "A-needtrue": {"fields_arabic": 4, "fields_separated": 4, "fields_missing_letters": 0,
                   "fields_empty_ap": 0, "signals": [("form-field-appearance", "medium")]},
    "Preview": {"fields_arabic": 4, "fields_separated": 0, "fields_missing_letters": 0,
                "fields_empty_ap": 0, "signals": []},
    "Latin": {"fields_arabic": 0, "fields_separated": 0, "fields_missing_letters": 0,
              "fields_empty_ap": 0, "signals": []},
    "Empty": {"fields_arabic": 0, "fields_separated": 0, "fields_missing_letters": 0,
              "fields_empty_ap": 0, "signals": []},
    "pypdf-true": {"fields_arabic": 4, "fields_separated": 0, "fields_missing_letters": 4,
                   "fields_empty_ap": 0, "signals": [("form-field-missing-letters", "medium")]},
    "pypdf-false": {"fields_arabic": 4, "fields_separated": 0, "fields_missing_letters": 4,
                    "fields_empty_ap": 0, "signals": [("form-field-missing-letters", "high")]},
    "LibreOffice": {"fields_arabic": 4, "fields_separated": 0, "fields_missing_letters": 0,
                    "fields_empty_ap": 4,
                    "signals": [("form-field-empty-appearance", "low")]},
    "C-ours-flat": {"fields_arabic": 0, "fields_separated": 0, "fields_missing_letters": 0,
                    "fields_empty_ap": 0, "signals": []},
}


def guarded_from_cli(path):
    """{field number: bool} from the stage-A CLI's --guarded output."""
    r = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "pr15_fields.py"),
                        path, "--guarded"], capture_output=True, text=True, check=True)
    out = {}
    for line in r.stdout.splitlines():
        m = re.search(r"guarded #(\d+) p\d+ = (true|false)", line)
        if m:
            out[int(m.group(1))] = m.group(2) == "true"
    return out


def main() -> int:
    rows, mismatches = [], []
    for label, name in LABELS:
        path = os.path.join(FIX, name)
        verdicts = fs.evaluate(path)
        cli = guarded_from_cli(path)
        checker = {f["field"]: f["appearance"] for f in verdicts["per_field"]}
        if set(checker) != set(cli):
            mismatches.append(f"{label}: field sets differ checker={sorted(checker)} cli={sorted(cli)}")
        for fnum in sorted(set(checker) & set(cli)):
            if checker[fnum] != cli[fnum]:
                mismatches.append(f"{label} field {fnum}: checker={checker[fnum]} cli={cli[fnum]}")
        c = verdicts["counts"]
        got = [(s["id"], s["level"]) for s in verdicts["signals"]]
        exp = EXPECTED[label]
        for key in ("fields_arabic", "fields_separated", "fields_missing_letters", "fields_empty_ap"):
            if c[key] != exp[key]:
                mismatches.append(f"{label}: {key}={c[key]} expected {exp[key]}")
        if got != exp["signals"]:
            mismatches.append(f"{label}: signals={got} expected {exp['signals']}")
        rows.append({"label": label, "counts": c, "signals": [
            {"id": s["id"], "level": s["level"], "detail": s["detail"]} for s in verdicts["signals"]],
            "fields": verdicts["per_field"], "cli_guarded": cli})
    payload = {"schema": "pr15b-equivalence/1", "fixtures": len(rows),
               "mismatches": mismatches, "rows": rows,
               "command": "env -u PYTHONPATH .venv/bin/python scripts/pr15b_equivalence.py"}
    out = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15b", "equivalence.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    for row in rows:
        c = row["counts"]
        sig = ", ".join(f"{s['id']}:{s['level']}" for s in row["signals"]) or "—"
        print(f"{row['label']:<12} text={c['fields_text']} ar={c['fields_arabic']} "
              f"sep={c['fields_separated']} miss={c['fields_missing_letters']} "
              f"empty={c['fields_empty_ap']} unj={c['fields_unjudged']} "
              f"need={c['need_appearances']} => {sig}")
    if mismatches:
        print("\nMISMATCHES:")
        for m in mismatches:
            print(" -", m)
        print("EQUIVALENCE FAILED")
        return 1
    print(f"\nEQUIVALENCE PASSED — {len(rows)} fixtures, {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
