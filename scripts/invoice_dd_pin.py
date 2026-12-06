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

#: The six per-document-type status columns, by NAME, because a column letter is an accident of the
#: workbook's layout while the document it governs is the fact:
#:
#:   O = tax invoice (388)              P = debit note (383), tax invoice      Q = credit note (381), tax invoice
#:   R = simplified tax invoice (388)   S = debit note (383), simplified       T = credit note (381), simplified
#:
#: F1 read only O and R because only a 388 invoice was in scope; F3a's notes are the other four, and a
#: second truth for them in the code is exactly the defect the table exists to prevent.
STATUS_COLS = {"O": 15, "P": 16, "Q": 17, "R": 18, "S": 19, "T": 20}
#: A=name, F=term, H=tag cell, V/W=visibility
COLS = {"term": 6, "h": 8, "V": 22, "W": 23, **STATUS_COLS}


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

    # The row number is READ from the workbook, by (term, H cell), not copied from fields.py: copying
    # it made the test's «every field points at its pinned row» a comparison of the pin with itself.
    index: dict[tuple[str, str], list[int]] = {}
    for n in rows:
        if n < 4:
            continue
        term = cell(n, COLS["term"]).split("\n")[0].strip()
        h = " ".join(cell(n, COLS["h"]).split("where")[0].split())
        index.setdefault((term, h), []).append(n)

    pin = {"source_sha256": digest, "source_name": F.SOURCE_NAME, "rows": {}}
    problems = []
    for f in F.FIELDS:
        key = (f.terms[0] if f.terms else "", " ".join(f.dd_h_verbatim.split("where")[0].split()))
        found = index.get(key, [])
        if len(found) != 1:
            problems.append((f.key, key, found))
            continue
        row = found[0]
        pin["rows"][f.key] = {
            "dd_row": row,
            "term": cell(row, COLS["term"]),
            "h": cell(row, COLS["h"]),
            **{k: cell(row, COLS[k]) for k in (*STATUS_COLS, "V", "W")},
        }
    if problems:
        print("REFUSED — a field could not be located in the workbook by (term, H):")
        for p in problems[:10]:
            print("  ", p)
        return 1

    os.makedirs(os.path.dirname(PIN), exist_ok=True)
    with open(PIN, "w", encoding="utf-8", newline="\n") as out:
        json.dump(pin, out, ensure_ascii=False, indent=1, sort_keys=True)
        out.write("\n")
    print(f"wrote {PIN} ({len(pin['rows'])} rows, source {digest[:16]}…)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
