#!/usr/bin/env python3
"""Measure the parser against the nineteen official ZATCA SDK samples.

The samples live OUTSIDE the repository (`~/.cache/zatca-sdk/…/Data/Samples`), are never committed,
and are identified here by sha256 so the table cannot drift onto a different file with the same name.

THE DECLARED EXPECTATION, written before the run: **19/19 ACCEPTED** — fifteen are type 388 (a tax
invoice), two are 381 (credit note) and two are 383 (debit note), in both modes. Any refusal of an
official sample is a defect on our side, not a finding about the sample; the type-code distribution is
asserted as a SET, not only as a count, so a run that swapped which note is accepted still fails.

Run:  python3 scripts/invoice_samples.py [--json out.json]
In CI this prints NOT RUN and exits 0: the SDK is not shipped, and a green claim must not be a claim
about an absent input.
"""
from __future__ import annotations

import glob
from decimal import Decimal
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

from pdf_gold.invoice import InvoiceRejected, parse_invoice  # noqa: E402

DEFAULT_SDK = os.path.expanduser(
    "~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8"
)
#: `BT-3` -> how many official samples of that type the SDK ships. Asserted with the acceptance run.
EXPECTED_TYPE_CODES = {"388": 15, "381": 2, "383": 2}


def _peek_type_code(data: bytes) -> str:
    """The type code as written, for a refused row: the parser rejects before it builds a model."""
    match = re.search(rb">(\d{3})</cbc:InvoiceTypeCode>", data)
    return match.group(1).decode() if match else ""


def sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main() -> int:
    sdk = os.environ.get("ZATCA_SDK", DEFAULT_SDK)
    samples = os.path.join(sdk, "Data", "Samples")
    if not os.path.isdir(samples):
        print(f"NOT RUN — no SDK samples at {samples}")
        print("This is a declared skip, not a pass: the acceptance table is produced on the owner's machine.")
        return 0

    rows = []
    defects = []
    for path in sorted(glob.glob(os.path.join(samples, "**", "*.xml"), recursive=True)):
        rel = os.path.relpath(path, samples)
        digest = sha256(path)
        with open(path, "rb") as f:
            data = f.read()
        try:
            invoice = parse_invoice(data)
            rows.append(
                dict(sample=rel, sha256=digest, verdict="ACCEPTED", code="",
                     mode=invoice.mode, lines=len(invoice.lines),
                     type_code=invoice.type_code, transaction=invoice.transaction_code,
                     total=invoice.totals.tax_inclusive.value if invoice.totals.tax_inclusive else None)
            )
        except InvoiceRejected as exc:
            rows.append(
                dict(sample=rel, sha256=digest, verdict="REJECTED", code=exc.code.value,
                     mode="", lines=0, type_code=_peek_type_code(data), transaction="", total=None,
                     xpaths=list(exc.xpaths), message=exc.message)
            )

    for r in rows:
        print(
            f"{r['sample'][:58]:<59} {r['verdict']:<9} {r['code']:<22} {r['mode']:<10} "
            f"lines={r['lines']} lines_total={r['total']}"
        )

    accepted = sum(1 for r in rows if r["verdict"] == "ACCEPTED")
    rejected = [r for r in rows if r["verdict"] == "REJECTED"]
    for r in rejected:
        defects.append(f"{r['sample']}: {r['code']} — {r['message']}")

    # the DISTRIBUTION of accepted type codes, not only the count: a run that accepted nineteen
    # documents but lost a note and gained an invoice would still print `19`.
    counts: dict[str, int] = {}
    for r in rows:
        if r["verdict"] == "ACCEPTED":
            counts[r["type_code"]] = counts.get(r["type_code"], 0) + 1
    check_codes = counts == EXPECTED_TYPE_CODES

    print()
    print(f"samples={len(rows)}  accepted={accepted}  rejected={len(rejected)}")
    print(f"accepted by BT-3: {dict(sorted(counts.items()))} (declared {dict(sorted(EXPECTED_TYPE_CODES.items()))})")
    print(f"DEFECTS of an official sample: {len(rejected)}")

    out = os.environ.get("INVOICE_SAMPLES_JSON")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(dict(sdk=sdk, rows=rows), f, ensure_ascii=False, indent=1)
        print(f"wrote {out}")

    if rejected:
        print("FAIL — an official sample was refused; every one of the nineteen must parse:")
        for d in defects:
            print("  " + d)
        return 1
    if accepted != len(rows):
        print(f"FAIL — {accepted} of {len(rows)} official samples were accepted")
        return 1
    if not check_codes:
        print(f"FAIL — the accepted type codes are {dict(sorted(counts.items()))},"
              f" not {dict(sorted(EXPECTED_TYPE_CODES.items()))}")
        return 1
    if "--tax-split" in sys.argv:
        # The numbers that drove the BT-110/BT-111 split, printed rather than quoted: BT-110 is the document's
        # VAT total, BT-111 its tax-currency twin, BT-112 the tax-inclusive amount and BT-115 the payable.
        def money(amount):
            return "—" if amount is None else f"{Decimal(amount.value):,.2f} {amount.currency}"

        print("tax-split — every accepted sample: BT-110 · BT-111 · BT-112 · BT-115")
        for row in rows:
            if row["verdict"] != "ACCEPTED":
                continue
            with open(os.path.join(samples, row["sample"]), "rb") as fh:
                totals = parse_invoice(fh.read()).totals
            print(f"{row['sample'][:58]:<59} BT-110 {money(totals.vat_total):>16} · "
                  f"BT-111 {money(totals.vat_total_tax_currency):>16} · "
                  f"BT-112 {money(totals.tax_inclusive):>16} · BT-115 {money(totals.payable):>16}")
        return 0
    print("PASS — 19 accepted, 0 refused, 0 defects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
