#!/usr/bin/env python3
"""PR-15 stage A — the population sweep: counts only, never a value or a name.

The population is exactly the one PR-14 measured: the 66 clean corpus cases,
the four house documents, the 55 owner files (calibration inside), the 14
owner-tmp files and the 16 ZATCA SDK samples. The assignment names 161; this
script counts what is actually on disk and prints the difference instead of
patching the number.

No text, no path, no field name is stored. The per-file block carries the hash
and counts; the per-field block carries numbers and verdicts only.
"""
import argparse
import json
import os
import sys
import time
from collections import Counter

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.hashing import sha256_file          # noqa: E402
import pr14_measure                                  # noqa: E402
import pr15_fields                                   # noqa: E402


class Args:
    cases_dir = os.environ.get("CASES_DIR", "/tmp/cases-a")
    owner_dir = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", ""))
    owner_tmp = os.path.expanduser(os.environ.get("OWNER_TMP_DIR",
                                                  os.path.join(REPO, "owner-tmp")))
    skip_owner = False
    only = ""


def slim_field(field: dict) -> dict:
    forms = field.get("forms") or {}
    return {
        "field": field.get("field"), "page": field.get("page"),
        "has_arabic": field.get("has_arabic"),
        "has_arabic_extended": field.get("has_arabic_extended"),
        "join_pairs": field.get("join_pairs"),
        "join_pairs_reversed": field.get("join_pairs_reversed"),
        "value_order": field.get("value_order"),
        "ap_present": field.get("ap_present"), "ap_kind": field.get("ap_kind"),
        "ap_empty": field.get("ap_empty"),
        "ap_font_kind": field.get("ap_font_kind"),
        "ap_font_kind_arabic": field.get("ap_font_kind_arabic"),
        "ap_font_subtypes": field.get("ap_font_subtypes"),
        "ap_type3": field.get("ap_type3"), "ap_symbolic": field.get("ap_symbolic"),
        "ap_mixed_fonts": field.get("ap_mixed_fonts"),
        "glyph_order": field.get("glyph_order"),
        "code_verdict": field.get("code_verdict"),
        "positions_covered": field.get("positions_covered"),
        "decode_path": field.get("decode_path"),
        "ap_matches_value": field.get("ap_matches_value"),
        "hidden": field.get("hidden"), "comb": field.get("comb"),
        "password": field.get("password"), "multiline": field.get("multiline"),
        "forms": {view: {"presentation": (forms.get(view) or {}).get("presentation", 0),
                         "joining": (forms.get(view) or {}).get("joining", 0),
                         "isolated": (forms.get(view) or {}).get("isolated", 0),
                         "ligature": (forms.get(view) or {}).get("ligature", 0),
                         "base": (forms.get(view) or {}).get("base", 0)}
                  for view in ("declared", "by_name", "positional")},
        "would_fire": pr15_fields.would_fire(field, guarded=False),
        "would_fire_guarded": pr15_fields.would_fire(field, guarded=True),
        "notes": [n for n in (field.get("notes") or []) if n not in ("",)],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/pr15-population.json")
    ap.add_argument("--only", default="")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    Args.only = a.only
    files = pr14_measure.population(Args)
    if not files:
        raise SystemExit("REFUSED — the population is empty")
    rows, started = [], time.time()
    for n, (group, label, path) in enumerate(files, 1):
        t0 = time.time()
        try:
            record = pr15_fields.probe(path, allow_text=False)
        except Exception as exc:                       # noqa: BLE001 — a refusal is data
            rows.append({"group": group, "label": label, "sha256": sha256_file(path),
                         "refused": f"{type(exc).__name__}: {' '.join(str(exc).split())[:160]}"})
            print(f"[{n}/{len(files)}] {group}/{label} REFUSED {type(exc).__name__}")
            continue
        summary = record.get("summary", {})
        row = {
            "group": group, "label": label, "sha256": record.get("sha256"),
            "bytes": record.get("bytes"), "pages": record.get("pages"),
            "pdf_version": record.get("pdf_version"), "acroform": record.get("acroform"),
            "need_appearances": record.get("need_appearances"), "xfa": record.get("xfa"),
            "summary": summary,
            "fields": [slim_field(f) for f in record.get("fields", [])],
            "seconds": round(time.time() - t0, 2),
        }
        rows.append(row)
        print(f"[{n}/{len(files)}] {group}/{label} acro={int(bool(row['acroform']))} "
              f"text={summary.get('fields_text')} arabic={summary.get('fields_arabic')} "
              f"broken={summary.get('fields_broken')} type0={summary.get('fields_unjudged_type0')} "
              f"need={row['need_appearances']} {row['seconds']}s")
        if a.limit and len(rows) >= a.limit:
            break
    groups = Counter(r["group"] for r in rows)
    totals = {
        "files": len(rows),
        "files_with_acroform": sum(1 for r in rows if r.get("acroform")),
        "text_fields": sum((r.get("summary") or {}).get("fields_text", 0) for r in rows),
        "arabic_fields": sum((r.get("summary") or {}).get("fields_arabic", 0) for r in rows),
        "broken_fields": sum((r.get("summary") or {}).get("fields_broken", 0) for r in rows),
        "broken_fields_guarded": sum((r.get("summary") or {}).get("fields_broken_guarded", 0) for r in rows),
        "unjudged_type0": sum((r.get("summary") or {}).get("fields_unjudged_type0", 0) for r in rows),
        "no_ap": sum((r.get("summary") or {}).get("fields_no_ap", 0) for r in rows),
        "empty_ap": sum((r.get("summary") or {}).get("fields_empty_ap", 0) for r in rows),
        "need_appearances_files": sum(1 for r in rows if r.get("need_appearances")),
    }
    payload = {
        "pr": "PR-15", "stage": "A",
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "command": "env -u PYTHONPATH OWNER_CORPUS_DIR=$OWNER_DIR .venv/bin/python scripts/pr15_population.py",
        "data_sha256": pr15_fields.DATA_SHA256,
        "groups": dict(sorted(groups.items())),
        "totals": totals,
        "declared_population": 161,
        "difference_from_declared": len(rows) - 161,
        "elapsed_seconds": round(time.time() - started, 1),
        "files": rows,
    }
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"\nwrote {a.out} — {len(rows)} file(s), {payload['elapsed_seconds']}s")
    print("groups:", dict(sorted(groups.items())))
    print("totals:", json.dumps(totals, ensure_ascii=False))
    print(f"declared 161, measured {len(rows)}, difference {len(rows) - 161}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
