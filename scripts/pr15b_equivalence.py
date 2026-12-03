#!/usr/bin/env python3
"""PR-15b condition B — the checker's verdict = the FROZEN stage-A tool's, field by field.

The first commit of this branch moved the stage-A body into `arabic_pdf_check/`;
`scripts/pr15_fields.py` is now a thin adapter, so comparing the checker to it would
compare a function with its own wrapper and could never fail. This script therefore
runs the stage-A tool **as it was at 04d318b** (`git show`) and compares the two
implementations, per field, on the ten fixtures:

  · the checker's per-field verdict (`form_field_signals.evaluate`);
  · `pr15_fields.py` at 04d318b `--guarded` (the frozen old code);
  · the expected table the assignment declared before the stage-B measurement.

A single mismatch exits 1. The artifact is
`docs/checker-v0/measurements/pr15b/equivalence.json`.
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)

from arabic_pdf_check import form_field_signals as fs  # noqa: E402

FROZEN_SHA = "04d318b"  # stage A's head; the tool that produced docs/.../pr15/fields.json
M = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr15")
FIX = os.path.join(M, "fixtures")
LABELS = (("A-chrome", "A-chrome-filled.pdf"), ("A-rebuilt", "A-rebuilt.pdf"),
          ("A-needtrue", "A-needtrue.pdf"), ("Latin", "latin-filled.pdf"),
          ("Empty", "form-empty.pdf"), ("Preview", "preview-filled.pdf"),
          ("pypdf-true", "pypdf-true.pdf"), ("pypdf-false", "pypdf-false.pdf"),
          ("LibreOffice", "lo-form.pdf"), ("C-ours-flat", "C-ours-flat.pdf"))
# Declared in the assignment before any stage-B measurement; independent of both implementations.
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


def guarded_from_frozen(path: str, tool: str) -> dict:
    """{field number: bool} from the FROZEN stage-A tool at 04d318b.

    Stage A's tool has no `--guarded` flag: its `--summary` prints the per-field
    `#N ... guarded=1/0` line, which is the same `would_fire_guarded` the branch
    later exposed as a flag. Parsing the old binary's own output keeps the old
    implementation as the source, not a re-import of the moved code.
    """
    r = subprocess.run([sys.executable, tool, path, "--summary"],
                       capture_output=True, text=True, check=True, cwd=REPO)
    out = {}
    for line in r.stdout.splitlines():
        m = re.search(r"#(\d+)\b.*\bguarded=(\d)", line)
        if m:
            out[int(m.group(1))] = m.group(2) != "0"
    return out


def main() -> int:
    frozen = os.path.join(REPO, "scripts", f".pr15_fields-frozen-{FROZEN_SHA}.py")
    showed = subprocess.run(["git", "-C", REPO, "show", f"{FROZEN_SHA}:scripts/pr15_fields.py"],
                            capture_output=True, text=True, check=True)
    with open(frozen, "w", encoding="utf-8") as fh:
        fh.write(showed.stdout)
    try:
        rows, mismatches = [], []
        for label, name in LABELS:
            path = os.path.join(FIX, name)
            verdicts = fs.evaluate(path)
            old = guarded_from_frozen(path, frozen)
            checker = {f["field"]: f["appearance"] for f in verdicts["per_field"]}
            if set(checker) != set(old):
                mismatches.append(f"{label}: field sets differ checker={sorted(checker)} old={sorted(old)}")
            for fnum in sorted(set(checker) & set(old)):
                if checker[fnum] != old[fnum]:
                    mismatches.append(f"{label} field {fnum}: checker={checker[fnum]} old={old[fnum]}")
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
                "fields": verdicts["per_field"], "old_guarded": old})
        payload = {"schema": "pr15b-equivalence/1", "fixtures": len(rows),
                   "frozen_sha": FROZEN_SHA,
                   "independent_legs": [
                       "the stage-A tool at 04d318b (git show), per field",
                       "the assignment's expected table, declared before stage B"],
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
        print(f"\nEQUIVALENCE PASSED — {len(rows)} fixtures vs the frozen tool at {FROZEN_SHA}, {out}")
        return 0
    finally:
        try:
            os.remove(frozen)
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
