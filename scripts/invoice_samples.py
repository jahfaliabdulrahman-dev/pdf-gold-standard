#!/usr/bin/env python3
"""Measure the parser against the nineteen official ZATCA SDK samples.

The samples live OUTSIDE the repository (`~/.cache/zatca-sdk/…/Data/Samples`), are never committed,
and are identified here by sha256 so the table cannot drift onto a different file with the same name.

THE DECLARED EXPECTATION, written before the run: of the nineteen, fifteen are type 388 and must be
ACCEPTED; four are 381/383 and must be refused with `TYPE_UNSUPPORTED_V1`. Any other refusal of an
official sample is a defect on our side, not a finding about the sample.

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
EXPECTED_REJECTED = {"381", "383"}   # F2 by name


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
    type_rejected = [r for r in rejected if r["code"] == "TYPE_UNSUPPORTED_V1"]
    other_rejected = [r for r in rejected if r["code"] != "TYPE_UNSUPPORTED_V1"]

    # the SET of refused type codes, not only the count: a run that swapped which note is refused
    # would still report four.
    refused_codes = {r["type_code"] for r in type_rejected}
    check_codes = refused_codes == EXPECTED_REJECTED

    for r in other_rejected:
        defects.append(f"{r['sample']}: {r['code']} — {r['message']}")

    print()
    print(f"samples={len(rows)}  accepted={accepted}  rejected={len(rejected)}"
          f"  (TYPE_UNSUPPORTED_V1={len(type_rejected)}) "
          f"refused codes {{{', '.join(str(code) for code in sorted(refused_codes))}}}")
    print(f"DEFECTS of an official sample by any other code: {len(other_rejected)}")

    out = os.environ.get("INVOICE_SAMPLES_JSON")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(dict(sdk=sdk, rows=rows), f, ensure_ascii=False, indent=1)
        print(f"wrote {out}")

    if other_rejected:
        print("FAIL — an official sample was refused for a reason other than the declared F1 scope:")
        for d in defects:
            print("  " + d)
        return 1
    if accepted != 15 or len(type_rejected) != 4:
        print("FAIL — the declared expectation was 15 accepted and 4 TYPE_UNSUPPORTED_V1")
        return 1
    if not check_codes:
        print(f"FAIL — the refused type codes are {sorted(refused_codes)}, not {sorted(EXPECTED_REJECTED)}")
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
    print("PASS — 15 accepted, 4 refused by the declared scope, 0 unexplained")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
