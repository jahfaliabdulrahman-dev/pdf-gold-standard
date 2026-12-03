#!/usr/bin/env python3
"""Pin the Data Dictionary cells this project depends on, so the check runs on every machine.

WHY A PIN AND NOT THE WORKBOOK: the authority's workbook is not ours to ship, and it is not on the CI
runner. Without a pin, the provenance test would silently "pass" everywhere it could not read the
source — the exact shape of a dead check. The pin carries, per field, the workbook row, the `H` cell,
and the four cells the requirement rule is derived from; `docs/invoice/fields.md` cites the same
sha256.

The pin is refreshed deliberately (`--write`) on the machine that has the workbook, and the test then
proves BOTH directions: the table matches the pin everywhere, and the pin matches the workbook where
the workbook exists.

Run: python3 scripts/invoice_dd_pin.py [--write]
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

from pdf_gold.invoice import fields as F                                    # noqa: E402

PIN = os.path.join(PROJ, "docs", "invoice", "dd_pin.json")
CANDIDATES = [
    os.environ.get("ZATCA_DD", ""),
    os.path.expanduser("~/Projects/.f1-invoice-notes/src/20230519_EInvoice_Data_Dictionary_vF.xlsx"),
]

#: A=name, F=term, H=tag cell, O=tax-invoice status, R=simplified status, V/W=visibility
COLS = {"term": 6, "h": 8, "O": 15, "R": 18, "V": 22, "W": 23}


def find_workbook() -> str | None:
    return next((p for p in CANDIDATES if p and os.path.isfile(p)), None)


def main() -> int:
    path = find_workbook()
    if path is None:
        print("no workbook on this machine — nothing to pin")
        return 1
    if "--write" not in sys.argv:
        print(f"workbook: {path}")
        print("pass --write to refresh the pin")
        return 0

    import openpyxl

    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    if digest != F.SOURCE_SHA256:
        print(f"REFUSED — workbook sha256 {digest} is not the pinned {F.SOURCE_SHA256}")
        return 1

    ws = openpyxl.load_workbook(path, data_only=True, read_only=True)["Data dictionary"]
    rows = {i: r for i, r in enumerate(ws.iter_rows(values_only=True), start=1)}

    def cell(row: int, col: int) -> str:
        r = rows.get(row, ())
        v = r[col - 1] if col - 1 < len(r) else None
        return "" if v is None else str(v).replace("\r\n", "\n")

    pin = {"source_sha256": digest, "source_name": F.SOURCE_NAME, "rows": {}}
    for f in F.FIELDS:
        pin["rows"][f.key] = {
            "dd_row": f.dd_row,
            "term": cell(f.dd_row, COLS["term"]),
            "h": cell(f.dd_row, COLS["h"]),
            **{k: cell(f.dd_row, COLS[k]) for k in ("O", "R", "V", "W")},
        }

    os.makedirs(os.path.dirname(PIN), exist_ok=True)
    with open(PIN, "w", encoding="utf-8", newline="\n") as out:
        json.dump(pin, out, ensure_ascii=False, indent=1, sort_keys=True)
        out.write("\n")
    print(f"wrote {PIN} ({len(pin['rows'])} rows, source {digest[:16]}…)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
