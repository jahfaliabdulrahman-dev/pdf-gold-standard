#!/usr/bin/env python3
"""Dump every candidate line pair and what the rule did with it — the report's per-site evidence.

Not a second implementation: it calls `fix_text_layer.space_wrapped_lines` itself (with `sites=`), so the
decisions here are the writer's decisions. The per-page plumbing (font map, content stream, parent tree)
is the same four lines the writer's `process()` runs.

    python experiments/p1-6/sites.py reports/line-space-rule-2026-12-11/sites.json \
        guide-v2-ar.raw.pdf report.raw.pdf report-print.raw.pdf

The raw Chrome outputs are the right input: the rule reads the producer's own structure tree, and the
published documents carry the writer's repaired tree — a different tree would make the dump describe a
different decision.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fix_text_layer as F  # noqa: E402


def sites_of(pdf_path):
    F.SITE_LOG = []
    with tempfile.TemporaryDirectory(prefix="sites-") as tmp:
        stats = dict(F.process(pdf_path, os.path.join(tmp, "out.pdf"), strict_widths=True))
    log = F.SITE_LOG
    F.SITE_LOG = None
    import pikepdf
    with pikepdf.open(pdf_path) as pdf:
        numbers = {tuple(page.obj.objgen): n for n, page in enumerate(pdf.pages, 1)}
    for rec in log:
        rec["page"] = numbers.get(tuple(rec["page"]))
    return {"document": os.path.basename(pdf_path), "stats": stats, "sites": log}


def main():
    out = sys.argv[1]
    docs = sys.argv[2:]
    report = {"rule": "one mapped U+0020 at the logical end of every wrapped line whose break is inside one "
                      "text block (the ParentTree element that owns the content item) and whose source "
                      "carries a space",
              "documents": [sites_of(d) for d in docs]}
    for doc in report["documents"]:
        counts = {}
        for site in doc["sites"]:
            counts[site["action"]] = counts.get(site["action"], 0) + 1
        doc["counts"] = counts
        print(f"{doc['document']}: {counts}")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print(f"written {out} ({len(report['documents'])} documents)")


if __name__ == "__main__":
    main()
