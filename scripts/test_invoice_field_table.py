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

from pdf_gold.invoice import fields as F
from pdf_gold.invoice.fields import BY_KEY                                    # noqa: E402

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


#: Deviations of `printed` from the visibility columns, each with a reason. `required` has its own
#: map above; this one exists because the printing axis was previously unasserted — a typo could
#: omit a DD-required line and no test would notice.
PRINTED_DEVIATIONS: dict[str, str] = {
    "issue_time": "the template prints the issue time (assignment §أ-1 lists وقت الإصدار); the visibility"
                  " column does not, because on the paper it is customary rather than mandated",
}


def derive_path(h: str) -> str:
    """The plain path a Data Dictionary `H` cell names: everything before `where`, spaces collapsed."""
    main = h.split("where")[0]
    return "/".join(part.strip() for part in main.split("/") if part.strip())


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
    # a monetary field is a decimal; the date and time fields are their own types. A new amount added
    # without a lexical type would silently skip the pre-render check.
    untyped = [f.key for f in F.FIELDS if f.currency_attr and F.LEXICAL_TYPE.get(f.key) != "decimal"]
    check("every monetary field is typed decimal", not untyped, str(untyped[:6]))
    wrong = [
        (k, F.LEXICAL_TYPE.get(k)) for k, want in
        (("issue_date", "date"), ("issue_time", "time"), ("line_quantity", "decimal"), ("line_vat_percent", "decimal"))
        if F.LEXICAL_TYPE.get(k) != want
    ]
    check("the date, time, quantity and percentage fields carry their own type", not wrong, str(wrong))
    check("every lexical key is a real field", not [k for k in F.LEXICAL_TYPE if k not in BY_KEY])

    # ---- 2. the document ----------------------------------------------------------------------
    # The generator writes to a TEMPORARY path and the committed file is diffed against it. The
    # earlier version ran the generator in its writing mode and then compared the file it had just
    # rewritten — a gate that cannot fail, and one that mutated a tracked file from a test.
    doc = os.path.join(PROJ, "docs", "invoice", "fields.md")
    with tempfile.TemporaryDirectory() as tmp:
        fresh = os.path.join(tmp, "fields.md")
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "invoice_fields_doc.py"), "--out", fresh],
            capture_output=True, text=True, cwd=PROJ,
        )
        check("the fields.md generator runs", proc.returncode == 0, proc.stderr[-300:])
        same = os.path.isfile(fresh) and os.path.isfile(doc)
        if same:
            with open(fresh, encoding="utf-8") as f:
                a = f.read()
            with open(doc, encoding="utf-8") as f:
                b = f.read()
            same = a == b
        check("docs/invoice/fields.md equals a FRESH generation (the file on disk is not rewritten)",
              same, "the committed document differs from the generator")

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

    term_bad = [
        f.key for f in F.FIELDS
        if pin["rows"].get(f.key, {}).get("term", "").split("\n")[0].strip()
        != (f.terms[0] if f.terms else "")
    ]
    check("every field's first term equals the pinned column F", not term_bad, str(term_bad[:6]))

    # every XPath is either the plain path the H cell names, or a DECLARED deviation with a witness
    path_bad, undeclared = [], []
    for f in F.FIELDS:
        derived = derive_path(f.dd_h_verbatim)
        if f.xpath == derived:
            continue
        if f.key in F.DERIVED_XPATHS:
            continue
        undeclared.append((f.key, derived, f.xpath))
        path_bad.append(f.key)
    check("every XPath equals the path its H cell names, or is a declared derivation",
          not undeclared, str(undeclared[:4]))
    check("every declared derivation names a reason and a sha256 witness",
          all(len(w.split("sha256 ")) == 2 and len(w.split("sha256 ")[1].split()[0]) == 64
              for _, w in F.DERIVED_XPATHS.values()))

    # ERRATA must resolve to fields that exist (no corrections for rows the table does not use)
    errata_bad = [k for _row, _v, _c, _w, keys in F.ERRATA for k in keys if k not in BY_KEY]
    check("every erratum's field key resolves", not errata_bad, str(errata_bad[:6]))
    errata_unreferenced = [row for row, *_rest, keys in F.ERRATA if not keys]
    print(f"  (errata rows kept for readability, not used by a field: {errata_unreferenced})")

    # ---- SIX profiles, not two: the pin carries O, P, Q, R, S, T and each one is derived -------
    check("the pin carries all six status columns for every field",
          all(set(F.STATUS_COLUMN.values()) <= set(pin["rows"][f.key]) for f in F.FIELDS),
          str([f.key for f in F.FIELDS if not set(F.STATUS_COLUMN.values()) <= set(pin["rows"][f.key])][:4]))
    check("the table declares a status column for each of its six profiles",
          tuple(F.STATUS_COLUMN) == F.PROFILES, f"{tuple(F.STATUS_COLUMN)} vs {F.PROFILES}")

    def want_sets(f, row, required_only: bool) -> set[str]:
        """The profile set the workbook's two axes produce for this field — one definition, used twice."""
        want = set()
        for document_profile in F.PROFILES:
            visibility = F.classify_visibility(
                row[F.VISIBILITY_COLUMN[document_profile]], f"{document_profile}:{f.key}")
            status = row[F.STATUS_COLUMN[document_profile]].strip()
            if status == "NA":
                continue                     # the row does not exist on that document at all
            if required_only:
                if visibility == "required" and status == "M":
                    want.add(document_profile)
            elif visibility in {"required", "conditional"}:
                want.add(document_profile)
        return want

    # `printed` is derived from the same two columns, with declared deviations
    printed_bad = []
    for f in F.FIELDS:
        if f.key in PRINTED_DEVIATIONS:
            continue
        want = want_sets(f, pin["rows"][f.key], required_only=False)
        if want != set(f.printed):
            printed_bad.append((f.key, sorted(want), sorted(f.printed)))
    check("every `printed` flag follows from the visibility columns, deviations excepted",
          not printed_bad, str(printed_bad[:8]))

    derived_bad = []
    for f in F.FIELDS:
        if f.key in OVERRIDES:
            continue
        want = want_sets(f, pin["rows"][f.key], required_only=True)
        if want != set(f.required):
            derived_bad.append((f.key, sorted(want), sorted(f.required)))
    check(
        "every `required` flag is reproduced by (visibility AND status) from the PIN, in all six profiles",
        not derived_bad,
        str(derived_bad[:6]),
    )

    # The claim the parser relies on: a note's obligation is an invoice's PLUS exactly BT-25 and KSA-10.
    # Measured on the workbook (P==O and Q==O, S==R and T==R for the other 48 rows); asserted here from
    # the TABLE, so a row that starts to differ by accident is caught by name rather than by a reader.
    notes_difference = set()
    for f in F.FIELDS:
        invoice_standard = "invoice-standard" in f.required
        note_standard = "credit-standard" in f.required or "debit-standard" in f.required
        if invoice_standard != note_standard:
            notes_difference.add(f.key)
    check("the notes' required set differs from the invoice's in exactly BT-25 and KSA-10",
          notes_difference == {"billing_reference", "note_reason"}, str(sorted(notes_difference)))
    check("both note rows are required for a note and for no invoice mode",
          {f.key for f in F.FIELDS if f.required == F.NOTES} == {"billing_reference", "note_reason"},
          str(sorted(f.key for f in F.FIELDS if f.required == F.NOTES)))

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

    from openpyxl.utils import column_index_from_string

    ws = openpyxl.load_workbook(source, data_only=True, read_only=True)["Data dictionary"]
    rows = {i: r for i, r in enumerate(ws.iter_rows(values_only=True), start=1)}

    def cell(row: int, col: int) -> str:
        r = rows.get(row, ())
        v = r[col - 1] if col - 1 < len(r) else None
        return "" if v is None else str(v).replace("\r\n", "\n")

    drift = []
    for f in F.FIELDS:
        pinned = pin["rows"][f.key]
        # The pin is keyed by PROFILE; the workbook by column letter. `STATUS_COLUMN` is the only map
        # between them, so the comparison cannot drift onto the wrong column.
        status = [(letter, letter) for letter in F.STATUS_COLUMN.values()]   # the pin is keyed by letter
        columns = [(8, "h")] + status + [(22, "V"), (23, "W"), (6, "term")]
        for col, key in columns:
            index = column_index_from_string(col) if isinstance(col, str) else col
            if cell(f.dd_row, index).strip() != pinned[key].strip():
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
