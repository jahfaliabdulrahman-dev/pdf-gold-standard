"""Field-by-field text measurement: what the XML says, and what each reader copies.

Two readers, because they disagree and the difference is the product:
  · PDFium  — what the CI gate can see, and what most viewers use;
  · PDFKit  — what Preview uses on macOS, i.e. the owner's own eye.

For each printed field the script finds the page LINE that carries it (anchored by the field's most
distinctive token, never by the label, because a label can be reversed too), then compares strictly:

    normalize(expected) == normalize(extracted)

`normalize` drops format controls (Cf: U+2060, U+200B, LRM/RLM/ALM) and collapses whitespace — nothing else.
No reversal, no per-run acceptance: a reversed line IS a failure, and its class is reported.

    python3 scripts/invoice_text_measure.py                 # the six accepted cases
    python3 scripts/invoice_text_measure.py --samples DIR   # also the authority's two samples
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import unicodedata

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

from pdf_gold.invoice.parse import parse_invoice  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402

CASES = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding", "standard-latin-id",
         "standard-no-crn"]


# ---------------------------------------------------------------- normalisation and classification
def normalize(text: str) -> str:
    """Drop invisible format controls and collapse whitespace. Nothing else — no reordering."""
    kept = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    # whitespace is dropped ENTIRELY, not just collapsed: the template puts the currency sign against the
    # amount in one place and after a space in another, and a cell's text arrives with or without the gap
    # depending on the reader. Spaces are layout, not content; the characters and their ORDER are compared.
    return "".join(kept.split())


def classify(expected: str, got: str) -> str:
    """The honest name of the difference, or `exact`."""
    want, have = normalize(expected), normalize(got)
    if want == have:
        return "exact"
    if " ".join(want.split()[::-1]) == have:
        return "reversed-words"
    if "".join(want.split())[::-1] == "".join(have.split()):
        return "reversed-chars"
    groups = [g for g in __import__("re").split(r"[^0-9]+", want) if g]
    if groups and " ".join(groups[::-1]) in have.replace(" ", ""):
        return "reversed-groups"
    if sorted(want.replace(" ", "")) == sorted(have.replace(" ", "")):
        return "reordered"
    return "mangled"


# ---------------------------------------------------------------- the fields, from the model only
def fields(inv):
    """One definition of the asserted fields lives in the package, so the gate and the measurement cannot
    drift apart."""
    from pdf_gold.invoice.copy_limits import printed_fields

    return printed_fields(inv)


# ---------------------------------------------------------------- readers
def pdfium_lines(pdf: str) -> list[str]:
    import pypdfium2 as pdfium

    return pdfium.PdfDocument(pdf)[0].get_textpage().get_text_range().splitlines()


def pdfkit_lines(pdf: str) -> list[str] | None:
    try:
        import Quartz
        from Foundation import NSURL
    except Exception:                                          # noqa: BLE001
        return None
    document = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(pdf))
    if document is None:
        return None
    return [str(x) for x in document.string().splitlines()]


def anchor(value: str) -> str:
    """The field's most distinctive token — digits first, then the longest Latin word, then the longest
    Arabic word, in EITHER orientation. Anchoring only: it locates the line, it never judges it."""
    import re

    digits = re.findall(r"\d{3,}", value)
    if digits:
        return max(digits, key=len)
    words = re.findall(r"[A-Za-z]{4,}", value)
    if words:
        return max(words, key=len)
    arabic = re.findall(r"[\u0600-\u06FF]{3,}", value)
    return max(arabic, key=len) if arabic else value[:4]


def locate(lines: list[str], value: str) -> str | None:
    key = anchor(value)
    norm = normalize(key)
    for line in lines:
        if norm in normalize(line) or norm[::-1] in normalize(line):
            return line
    return None


def find_window(lines: list[str], expected: str, span: int = 3) -> str | None:
    """The contiguous run of page lines that IS this field, or None.

    A field is not always one line: the totals table puts the label and the amount on separate lines, and an
    address wraps. So the unit of comparison is the smallest contiguous run (1..span lines) whose normalized
    text equals the expected text exactly. Nothing looser is accepted — no reversal, no subset, no `in`.
    """
    target = normalize(expected)
    for size in range(1, span + 1):
        for start in range(len(lines) - size + 1):
            if normalize(" ".join(lines[start:start + size])) == target:
                return " ".join(lines[start:start + size])
    # not an exact run: report the run that carries the anchor, so the failure can be classified
    for size in range(1, span + 1):
        for start in range(len(lines) - size + 1):
            chunk = " ".join(lines[start:start + size])
            if normalize(anchor(expected)) in normalize(chunk) or normalize(anchor(expected))[::-1] in normalize(chunk):
                return chunk
    return None


def measure(pdf: str, inv, readers: dict) -> list[dict]:
    rows = []
    for field, expected in fields(inv):
        for reader, lines in readers.items():
            if lines is None:
                rows.append({"field": field, "reader": reader, "status": "not-run", "expected": expected,
                             "got": ""})
                continue
            line = find_window(lines, expected)
            if line is None:
                rows.append({"field": field, "reader": reader, "status": "missing", "expected": expected,
                             "got": ""})
                continue
            rows.append({"field": field, "reader": reader, "status": classify(expected, line),
                         "expected": expected, "got": line})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", help="the SDK's Data/Samples directory, to add the two official samples")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    work = tempfile.mkdtemp(prefix="invoice-measure-")
    sources = [(name, os.path.join(PROJ, "conformance", "corpus", "invoices", name + ".xml")) for name in CASES]
    if args.samples:
        for stem in ("Standard_Invoice", "Simplified_Invoice"):
            for root, _dirs, files in os.walk(args.samples):
                if stem + ".xml" in files:
                    sources.append((stem, os.path.join(root, stem + ".xml")))
                    break
    all_rows = []
    for name, path in sources:
        with open(path, "rb") as fh:
            data = fh.read()
        pdf = os.path.join(work, name + ".pdf")
        build(data, pdf)
        inv = parse_invoice(data)
        rows = measure(pdf, inv, {"pdfium": pdfium_lines(pdf), "pdfkit": pdfkit_lines(pdf)})
        for row in rows:
            row["case"] = name
        all_rows.extend(rows)

    if args.json:
        print(json.dumps(all_rows, ensure_ascii=False, indent=1))
    else:
        print(f"{'case':22} {'field':24} {'reader':8} {'status'}")
        for row in all_rows:
            print(f"{row['case']:22} {row['field']:24} {row['reader']:8} {row['status']}")
        print()
        for reader in ("pdfium", "pdfkit"):
            counts: dict[str, int] = {}
            for row in all_rows:
                if row["reader"] == reader:
                    counts[row["status"]] = counts.get(row["status"], 0) + 1
            print(f"{reader}: {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
