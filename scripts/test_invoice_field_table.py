#!/usr/bin/env python3
"""The field table's provenance: it must still BE the Data Dictionary's table.

Three checks, in increasing strength:

  1. INTERNAL — unique keys, a Data Dictionary row number on every field, a verbatim cell on every
     field, and every line field rooted at `cac:InvoiceLine`.

  2. DOCUMENT — `docs/invoice/fields.md` equals what the generator emits, so a row cannot exist in
     the code and be missing from the document a reviewer reads.

  3. SOURCE — when the workbook is on this machine, every `dd_h_verbatim` is compared to the real
     `H` cell, the workbook's sha256 is compared to the pin, and the `required` flags are RE-DERIVED
     from the two columns (visibility AND per-document-type status). A hand-set flag that the source
     does not support fails here.

In CI the workbook is absent (it is the authority's file, not ours to ship): check 3 prints a
declared NOT RUN. It is not a pass, and the pin is still asserted.

Run: python3 scripts/test_invoice_field_table.py
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

from pdf_gold.invoice import fields as F                                    # noqa: E402

FAILS: list[str] = []

#: Hand-set flags the source does NOT derive, each with the reason it is allowed to differ.
#: Everything not listed here must be reproducible from the workbook.
OVERRIDES = {
    # The visibility column describes the PAPER. These three are needed to render at all: the title
    # needs the type, the mode needs the transaction code, and every amount needs the currency. Their
    # cells say "Not Required" because the CODE is not printed — not because the value is optional.
    "type_code": "BT-3's cell forbids printing the code and requires the TYPE in the title; a document"
                 " without it has no title to print",
    "transaction_code": "KSA-2 decides standard vs simplified; without it there is no template",
    "currency": "BT-5 denominates every amount the template prints",
    "issue_time": "the template prints the issue time (assignment §أ-1 lists it), so absence is a refusal"
                  " even though the visibility column does not put it on the paper",
    "payable": "owner decision 3 Dec: printed in both modes; cardinality 1..1 and status M make it"
               " present in every valid invoice",
}


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    # ---- 1. internal --------------------------------------------------------------------------
    keys = [f.key for f in F.FIELDS]
    check("keys are unique", len(keys) == len(set(keys)), f"{len(keys)} keys")
    check("every field names its Data Dictionary row", all(f.dd_row > 0 for f in F.FIELDS))
    check("every field keeps the source cell verbatim", all(f.dd_h_verbatim.strip() for f in F.FIELDS))
    check(
        "every line field is rooted at cac:InvoiceLine",
        all(f.xpath.startswith("cac:InvoiceLine/") for f in F.FIELDS if f.line_level),
    )
    check(
        "no line field is marked at document level",
        all(not f.xpath.startswith("cac:InvoiceLine/") for f in F.FIELDS if not f.line_level),
    )
    check(
        "an amount field names the attribute it reads its currency from",
        all(f.currency_attr == "currencyID" for f in F.FIELDS if f.key.endswith(("_total", "payable", "rounding", "prepaid"))
            and f.key not in ("line_extension_total", "note_reason")),
        str([f.key for f in F.FIELDS if f.currency_attr]),
    )
    check(
        "the visibility classifier refuses an unknown value",
        _refuses_unknown(),
    )

    # ---- 2. the document ----------------------------------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "invoice_fields_doc.py")],
            capture_output=True, text=True, cwd=PROJ,
        )
        check("the fields.md generator runs", proc.returncode == 0, proc.stderr[-300:])
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "invoice_fields_doc.py"), "--check"],
            capture_output=True, text=True, cwd=PROJ,
        )
        check("docs/invoice/fields.md equals the generator's output", proc.returncode == 0, proc.stdout[-300:])

    # ---- 3. the source: the PIN always, the workbook where it exists ---------------------------
    import json

    pin_path = os.path.join(PROJ, "docs", "invoice", "dd_pin.json")
    check("the Data Dictionary pin is present", os.path.isfile(pin_path))
    if not os.path.isfile(pin_path):
        return _verdict()
    with open(pin_path, encoding="utf-8") as f:
        pin = json.load(f)

    check("the pin names the pinned workbook", pin.get("source_sha256") == F.SOURCE_SHA256)
    check("the pin covers every field", set(pin["rows"]) == set(keys),
          str(sorted(set(keys) ^ set(pin["rows"]))[:6]))

    verbatim_bad = [
        f.key for f in F.FIELDS
        if pin["rows"].get(f.key, {}).get("h", "").strip() != f.dd_h_verbatim.strip()
    ]
    check("every verbatim cell equals the pinned column H", not verbatim_bad, str(verbatim_bad[:6]))

    row_bad = [f.key for f in F.FIELDS if pin["rows"].get(f.key, {}).get("dd_row") != f.dd_row]
    check("every field points at its pinned row", not row_bad, str(row_bad[:6]))

    derived_bad = []
    for f in F.FIELDS:
        if f.key in OVERRIDES:
            continue
        row = pin["rows"][f.key]
        want = set()
        if F.classify_visibility(row["V"], f"V:{f.key}") == "required" and row["O"].strip() == "M":
            want.add("standard")
        if F.classify_visibility(row["W"], f"W:{f.key}") == "required" and row["R"].strip() == "M":
            want.add("simplified")
        if want != set(f.required):
            derived_bad.append((f.key, sorted(want), sorted(f.required)))
    check(
        "every `required` flag is reproduced by (visibility AND status) from the PIN",
        not derived_bad,
        str(derived_bad[:6]),
    )

    # the workbook half: only where the authority's file is on this machine
    source = _find_workbook()
    if source is None:
        print("NOT RUN — the workbook itself is not on this machine, so the PIN was not re-derived.")
        print("          The pin is still checked against the table above; refreshing it is deliberate")
        print("          (`scripts/invoice_dd_pin.py --write`).")
        return _verdict()

    with open(source, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    check("the workbook on this machine matches the pin's sha256", digest == F.SOURCE_SHA256, digest)
    try:
        import openpyxl
    except ModuleNotFoundError:
        print("NOT RUN — openpyxl is absent, so the pin was not compared cell-by-cell to the workbook.")
        return _verdict()

    ws = openpyxl.load_workbook(source, data_only=True, read_only=True)["Data dictionary"]
    rows = {i: r for i, r in enumerate(ws.iter_rows(values_only=True), start=1)}

    def cell(row: int, col: int) -> str:
        r = rows.get(row, ())
        v = r[col - 1] if col - 1 < len(r) else None
        return "" if v is None else str(v).replace("\r\n", "\n")

    drift = []
    for f in F.FIELDS:
        pinned = pin["rows"][f.key]
        for col, key in ((8, "h"), (15, "O"), (18, "R"), (22, "V"), (23, "W"), (6, "term")):
            if cell(f.dd_row, col).strip() != pinned[key].strip():
                drift.append((f.key, key))
    check("the pin equals the workbook cell by cell", not drift, str(drift[:6]))

    return _verdict()


def _find_workbook() -> str | None:
    for p in (
        os.environ.get("ZATCA_DD", ""),
        os.path.expanduser("~/Projects/.f1-invoice-notes/src/20230519_EInvoice_Data_Dictionary_vF.xlsx"),
    ):
        if p and os.path.isfile(p):
            return p
    return None


def _refuses_unknown() -> bool:
    try:
        F.classify_visibility("Something new", "probe")
    except AssertionError:
        return True
    return False


def _verdict() -> int:
    print()
    if FAILS:
        print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
        return 1
    print("OK — provenance, document parity, and the derivation (where the workbook is present)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
