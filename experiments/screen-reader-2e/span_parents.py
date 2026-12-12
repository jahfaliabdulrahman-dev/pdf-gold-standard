"""List every /Span with /ActualText and its immediate parent role.

This is a parent-role census, not the fallback witness: the `/P` fallback is pinned by the `roles` line
(`p 68 vs /P 69` on the guide, `p 16 vs /P 55` on the report). Guide: 69 Spans under a semantic role
(68 original + the one /P fallback) and 10 under a /NonStruct; report/print: 6 under an original semantic
role (5 /P + 1 /H2), 2 under a /NonStruct, and 39 under a /P fallback.

    env -u PYTHONPATH .venv/bin/python experiments/screen-reader-2e/span_parents.py [file.pdf]
"""
import os
import sys
from collections import Counter

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def parents(path):
    pdf = pikepdf.open(path)
    rows = []

    def walk(node, parent):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, parent)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/ActualText" in node and str(node.get("/S", "")) == "/Span":
            rows.append(str(parent.get("/S", "?")) if parent is not None else "?")
        walk(node.get("/K", []), node)

    walk(pdf.Root.StructTreeRoot.get("/K", []), None)
    return rows


path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "guide-v2-ar.partial.pdf")
rows = parents(path)
print(path, "spans", len(rows), "parents", dict(sorted(Counter(rows).items())))
