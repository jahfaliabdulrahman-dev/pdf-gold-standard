"""The interview exhibit: the authority's own PDF beside ours, measured the same way.

Input is the local SDK samples folder (outside this repository). For `Standard_Invoice` and
`Simplified_Invoice` it builds our PDF from the SAME XML, then runs the blind checker and veraPDF (3b, ua1)
on the authority's PDF and on ours, and writes one Markdown table.

Counts only. No sample text is echoed beyond the two file names the report already publishes.

    python3 scripts/invoice_demo.py --samples ~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples \
        --out ~/Projects/.f1-invoice-notes/invoice_demo.md

`--verapdf` defaults to whatever is on PATH. A missing sample is reported as NOT RUN, never as a pass.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
if PROJ not in sys.path:
    sys.path.insert(0, PROJ)

from pdf_gold.invoice.render import build  # noqa: E402

CASES = [
    ("Standard_Invoice", "Standard_Invoice.pdf"),
    ("Simplified_Invoice", "Simplified_Invoice.pdf"),
]


def verapdf(pdf: str, flavour: str) -> str:
    binary = shutil.which("verapdf")
    if not binary:
        return "NOT RUN"
    out = subprocess.run([binary, "--format", "text", "-f", flavour, pdf], capture_output=True, text=True)
    line = (out.stdout or out.stderr).strip().splitlines()[-1:] or [""]
    word = line[0].split()[0] if line[0].split() else "UNKNOWN"
    return {"PASS": "PASS", "FAIL": "FAIL"}.get(word, word)


def checker(pdf: str) -> str:
    """The blind checker, its own mode: a number, or the word its CLI prints."""
    work = tempfile.mkdtemp(prefix="invoice-demo-check-")
    try:
        out = os.path.join(work, "report.json")
        run = subprocess.run([sys.executable, "-m", "arabic_pdf_check", "check", pdf, "-o", out],
                             capture_output=True, text=True, cwd=PROJ)
        if os.path.exists(out):
            with open(out, encoding="utf-8") as fh:
                data = json.load(fh)
            # the checker reports a MAJORITY per reader; this table shows the majority's verdict, so a
            # disagreement between readers stays visible in the report and is not flattened to "pass".
            # The checker does not issue a pass/fail verdict — it reports whether the readers recovered
            # the text. Printing "PASS" here would be inventing a judgement the tool refuses to make, so
            # the cell prints what it actually says: the recovery and how many readers read the file.
            majority = data.get("majority") or {}
            readers = majority.get("readers") or {}
            return (f"recovery={majority.get('recovery', '?')} · "
                    f"readers {readers.get('read', '?')}/{majority.get('declared', '?')}")
        tail = (run.stdout or run.stderr).strip().splitlines()
        return tail[-1] if tail else "NO OUTPUT"
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render_ours(xml: str, out_pdf: str) -> str:
    with open(xml, "rb") as fh:
        data = fh.read()
    try:
        facts = build(data, out_pdf)
    except Exception as exc:                                    # noqa: BLE001 — reported, not raised
        return f"REFUSED ({type(exc).__name__})"
    return f"built ({facts['lines']} lines)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", required=True, help="the SDK's Data/Samples directory")
    parser.add_argument("--out", required=True, help="where to write the Markdown table")
    args = parser.parse_args(argv)

    work = tempfile.mkdtemp(prefix="invoice-demo-")
    rows = []
    try:
        for stem, official_pdf in CASES:
            # the SDK nests the XML one level (Standard/Invoice/, Simplified/Invoice/); the PDF-A3
            # report copies sit flat in PDF-A3/. Resolve both instead of hard-coding a layout.
            found = [os.path.join(root, stem + ".xml")
                     for root, _dirs, files in os.walk(args.samples) if stem + ".xml" in files]
            xml = found[0] if found else os.path.join(args.samples, stem + ".xml")
            official = os.path.join(args.samples, "PDF-A3", official_pdf)
            if not os.path.exists(xml) or not os.path.exists(official):
                rows.append((stem, "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN", "NOT RUN"))
                continue
            ours = os.path.join(work, stem + "-ours.pdf")
            state = render_ours(xml, ours)
            if not os.path.exists(ours):
                rows.append((stem, "-", "-", "-", state, "-", "-", "-"))
                continue
            rows.append((
                stem,
                verapdf(official, "3b"), verapdf(ours, "3b"),
                verapdf(official, "ua1"), verapdf(ours, "ua1"),
                checker(official), checker(ours),
            ))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    lines = [
        "| الملف | PDF/A-3b (الهيئة) | PDF/A-3b (نسختنا) | PDF/UA-1 (الهيئة) | PDF/UA-1 (نسختنا) | الفاحص (الهيئة) | الفاحص (نسختنا) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    text = "\n".join(lines) + "\n"
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
