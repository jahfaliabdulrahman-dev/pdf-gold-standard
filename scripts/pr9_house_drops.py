#!/usr/bin/env python3
"""Condition ج: the positions PR-8 lost on the four house documents, against the RETIRED rule (PR-9).

PR-8 measured pdf.js at 25 positions on the clean set before, 32 after, with 6 DROPPED (19 kept). Two of the
six were traced to a word the reference split («حروفًا» -> «حرو»); the other four "found no match". This script
re-measures the four house documents on THIS checkout against the retired majority rule (the same comparator
`scripts/pr8_measure.py` and the committed PR-8 artifact use) and prints, per file and reader, the positions the
retired rule found that the geometric rule does not — so condition ج is read from a measurement, not a claim.

Environment: CHROME_PATH must be set (the report build inside `blind.check` needs the pinned Chrome).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from conformance.certificate import pipeline_commit                           # noqa: E402
import pr8_measure as M                                                        # noqa: E402

HOUSE = ("report.pdf", "report-print.pdf", "najd.pdf", "guide-v2-ar.pdf")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    # The tree this run STARTED on (PR-12): read before the first file, not after the last one.
    head, dirty = pipeline_commit()
    thresholds = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
    from conformance.checks import lexical
    vocab = lexical.lexicon()

    rows = []
    for name in HOUSE:
        path = os.path.join(a.docs_dir, name)
        if not os.path.exists(path):
            print(f"MISSING {name} — not measured (a house document the clean set needs)")
            continue
        got = M.measure(path, thresholds, vocab)
        label = "doc:" + name.replace("-v2-ar.pdf", "").replace(".pdf", "").replace("report-print", "print")
        rows.append({"label": label, **{k: got[k] for k in ("readers", "dropped", "new", "coverage", "judged",
                                                            "unmatched")}})
        print(f"{label:12} " + "  ".join(
            f"{r}: {v['before']}->{v['after']} (kept {v['kept']}, dropped {v['dropped']}, new {v['new']})"
            for r, v in sorted(got["readers"].items()) if v["before"] or v["after"]))
    total = {"before": 0, "after": 0, "dropped": 0, "new": 0, "kept": 0}
    for row in rows:
        got = row["readers"].get("pdfjs") or {}
        for k in total:
            total[k] += got.get(k, 0)
    print(f"\npdf.js on the four house documents: {total['before']} -> {total['after']} "
          f"(kept {total['kept']}, dropped {total['dropped']}, new {total['new']})")
    payload = {"head": head, "dirty": dirty,
               "rule": "retired majority vs the geometric reference of THIS checkout",
               "pdfjs_house_total": total, "files": rows}
    if a.out:
        open(a.out, "w", encoding="utf-8").write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
