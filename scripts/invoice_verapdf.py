"""veraPDF 3b and ua1 on the corpus documents and, with `--samples`, on the authority's own samples.

    python3 scripts/invoice_verapdf.py                     # the nineteen corpus documents
    python3 scripts/invoice_verapdf.py --samples <sdk>/Data/Samples

The gate already runs this on the corpus (`F-G1`), but the SDK samples are NOT in `ACCEPTED` — they live
outside the repository — so the number quoted for them in `docs/invoice/README.md` and in the F3a review
page needs a command of its own. Builds each document and reports the failing rules BY CLAUSE when a file
is not compliant, so a red line says what broke instead of only that something did.

Exit code 1 when any document fails either flavour: this is a gate, not a report.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

from pdf_gold.invoice.render import build  # noqa: E402

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")

#: The nineteen accepted cases the corpus holds, in the order the README lists them.
CORPUS_CASES = (
    "standard-clear", "simplified", "standard-doc-allowance", "standard-rounding",
    "standard-latin-id", "standard-no-crn",
    "standard-credit-note", "standard-debit-note", "simplified-credit-note", "simplified-debit-note",
    "standard-credit-note-latin",
    # F3b — the multi-page corpus, every one of them through both flavours.
    "standard-multipage", "simplified-multipage", "standard-credit-note-multipage",
    "standard-wrapped-multipage", "standard-multipage-60",
    # F3c — 386 (both subtypes) and the self-billed 388.
    "standard-prepayment", "simplified-prepayment", "standard-self-billed",
)

#: The authority's six samples F3a covers: the two invoices and the four notes.
SAMPLE_CASES = (
    "Standard_Invoice", "Simplified_Invoice",
    "Standard_Credit_Note", "Standard_Debit_Note",
    "Simplified_Credit_Note", "Simplified_Debit_Note",
)


def _sample_path(samples_dir: str, stem: str) -> str:
    """The sample's path, wherever the SDK unpacked it.

    The SDK ships its samples in nested folders (`Simplexml/Standard/…`), so the stem is searched for
    rather than assumed: a wrong guess here would silently measure a different document.
    """
    for root, _dirs, files in os.walk(samples_dir):
        if stem + ".xml" in files:
            return os.path.join(root, stem + ".xml")
    raise SystemExit(f"no sample named {stem}.xml under {samples_dir}")


def _verapdf(pdf_path: str, flavour: str) -> tuple[bool, list[str]]:
    proc = subprocess.run(["verapdf", "--format", "xml", "-f", flavour, pdf_path],
                          capture_output=True, text=True)
    ok = 'isCompliant="true"' in proc.stdout
    rules = sorted({f"{clause}-{test}" for clause, test in
                    re.findall(r'clause="([^"]*)" testNumber="([^"]*)" status="failed"', proc.stdout)})
    return ok, rules


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", metavar="DIR", help="also gate the authority's samples in this folder")
    parser.add_argument("--out", metavar="DIR", default=None, help="where to put the built PDFs")
    args = parser.parse_args(argv)

    documents = [(os.path.join(CORPUS, name + ".xml"), name) for name in CORPUS_CASES]
    if args.samples:
        documents += [(_sample_path(args.samples, stem), stem) for stem in SAMPLE_CASES]

    import tempfile

    out = args.out or tempfile.mkdtemp(prefix="invoice-verapdf-")
    os.makedirs(out, exist_ok=True)

    totals = {"3b": [0, 0], "ua1": [0, 0]}
    failures = 0
    for path, name in documents:
        with open(path, "rb") as fh:
            data = fh.read()
        pdf = os.path.join(out, name + ".pdf")
        build(data, pdf)
        for flavour in ("3b", "ua1"):
            ok, rules = _verapdf(pdf, flavour)
            totals[flavour][0] += ok
            totals[flavour][1] += 1
            failures += not ok
            print(f"{name:26} {flavour:4} {'PASS' if ok else 'FAIL'} {' '.join(rules[:6])}".rstrip())
    print()
    for flavour in ("3b", "ua1"):
        good, total = totals[flavour]
        print(f"{flavour}: {good}/{total}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
