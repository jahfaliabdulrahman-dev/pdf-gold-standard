#!/usr/bin/env python3
"""Unit contract for `parse_invoice`: the rejection ORDER, the two-TaxTotal split, and literal text.

Every case here is one that a plausible simpler implementation gets wrong:

  * reading `cac:TaxTotal/cbc:TaxAmount` returns the ACCOUNTING-currency node on the USD sample
    (1068.75 SAR where the invoice's own total is 285 USD), and the wrong number then prints;
  * matching `InvoiceTypeCode != 388` before checking presence reports a type problem for a document
    with no type code at all;
  * checking required fields per DOCUMENT instead of per LINE lets a second line with no name through;
  * collapsing `"00.00"` to `"0.00"` is invisible until the printing gate compares strings.

Run: python3 scripts/test_invoice_parse.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)
sys.path.insert(0, HERE)

from pdf_gold.invoice import InvoiceRejected, parse_invoice            # noqa: E402
from pdf_gold.invoice.errors import RejectionCode                      # noqa: E402
from invoice_corpus_build import invoice, line, totals                 # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def code_of(data: bytes) -> str:
    try:
        parse_invoice(data)
        return "ACCEPTED"
    except InvoiceRejected as exc:
        return exc.code.value


def rejection(data: bytes) -> InvoiceRejected:
    try:
        parse_invoice(data)
    except InvoiceRejected as exc:
        return exc
    raise AssertionError("expected a rejection, got an invoice")


BASE = invoice(body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00")).encode()

# ---- order: safety before identity before scope before completeness ----------------------------

check(
    "a DTD wins over a missing signature (XML_UNSAFE, not STANDARD_NOT_CLEARED)",
    code_of(
        b'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE x><Invoice'
        b' xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
    )
    == RejectionCode.XML_UNSAFE.value,
)
check("not well-formed -> XML_NOT_UBL", code_of(b"<Invoice") == RejectionCode.XML_NOT_UBL.value)
check(
    "a CreditNote root -> XML_NOT_UBL",
    code_of(b'<CreditNote xmlns="urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"/>')
    == RejectionCode.XML_NOT_UBL.value,
)
check(
    "a 381 note -> TYPE_UNSUPPORTED_V1",
    code_of(BASE.replace(b'<cbc:InvoiceTypeCode name="0100000">388<', b'<cbc:InvoiceTypeCode name="0100000">381<'))
    == RejectionCode.TYPE_UNSUPPORTED_V1.value,
)
check(
    "an absent InvoiceTypeCode -> FIELD_MISSING, NOT TYPE_UNSUPPORTED",
    code_of(BASE.replace(b'<cbc:InvoiceTypeCode name="0100000">388</cbc:InvoiceTypeCode>', b""))
    == RejectionCode.FIELD_MISSING.value,
)
check(
    "a malformed transaction code -> XML_NOT_UBL",
    code_of(BASE.replace(b'name="0100000"', b'name="010000X"')) == RejectionCode.XML_NOT_UBL.value,
)

# ---- FIELD_MISSING reports every offending path in one round trip -----------------------------

exc = rejection(BASE.replace(b"<cbc:ID>INV-2026-0001</cbc:ID>", b"<cbc:ID></cbc:ID>"))
check(
    "an EMPTY required element is a missing field, not a value",
    exc.code is RejectionCode.FIELD_MISSING and "cbc:ID" in exc.xpaths,
    f"{exc.code} {exc.xpaths}",
)
exc = rejection(BASE.replace(b"<cbc:IssueDate>2026-12-03</cbc:IssueDate>", b"").replace(b"<cbc:ID>INV-2026-0001</cbc:ID>", b""))
check(
    "two missing fields arrive together",
    exc.code is RejectionCode.FIELD_MISSING and len(exc.xpaths) >= 2,
    f"{exc.code} {exc.xpaths}",
)

# ---- per line, not per document --------------------------------------------------------------

two_lines = line(1, "أول | first", "1.00", "500.00", "500.00", "75.00", "575.00") + line(
    2, "ثاني | second", "1.00", "500.00", "500.00", "75.00", "575.00"
)
doc = invoice(body=two_lines).encode()
exc = rejection(doc.replace("<cbc:Name>ثاني | second</cbc:Name>".encode(), b""))
check(
    "a missing name on the SECOND line names line 2",
    exc.code is RejectionCode.FIELD_MISSING and any(x.startswith("cac:InvoiceLine[2]") for x in exc.xpaths),
    f"{exc.xpaths}",
)
check("the same two lines without the deletion are accepted", code_of(doc) == "ACCEPTED")

# ---- BT-110 vs BT-111: the same XPath, two nodes, opposite meanings --------------------------

twin = invoice(body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00"))
twin = twin.replace(
    "<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>",
    "<cbc:DocumentCurrencyCode>USD</cbc:DocumentCurrencyCode>",
).replace(
    "<cac:TaxTotal>\n    <cbc:TaxAmount currencyID=\"SAR\">150.00</cbc:TaxAmount>\n    <cac:TaxSubtotal>",
    # the accounting-currency twin comes FIRST, exactly as the official samples order it
    "<cac:TaxTotal>\n    <cbc:TaxAmount currencyID=\"SAR\">999.99</cbc:TaxAmount>\n  </cac:TaxTotal>\n"
    "<cac:TaxTotal>\n    <cbc:TaxAmount currencyID=\"USD\">150.00</cbc:TaxAmount>\n    <cac:TaxSubtotal>",
)
inv = parse_invoice(twin.encode())
check(
    "BT-110 is the total WITH TaxSubtotal, not the first node",
    inv.totals.vat_total.value == "150.00" and inv.totals.vat_total.currency == "USD",
    f"got {inv.totals.vat_total}",
)
check(
    "BT-111 is the accounting-currency twin",
    inv.totals.vat_total_tax_currency.value == "999.99"
    and inv.totals.vat_total_tax_currency.currency == "SAR",
    f"got {inv.totals.vat_total_tax_currency}",
)

# ---- literal text ----------------------------------------------------------------------------

literal = invoice(
    body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "00.00", "1000.00")
).replace('currencyID="SAR">1150.00</cbc:PayableAmount>', 'currencyID="SAR">00.00</cbc:PayableAmount>')
inv = parse_invoice(literal.encode())
check(
    'a leading zero survives: "00.00" is not "0.00"',
    inv.lines[0].vat_amount is not None and inv.lines[0].vat_amount.value == "00.00",
    f"got {inv.lines[0].vat_amount}",
)
check(
    "an amount's surrounding whitespace is collapsed (xsd:decimal whiteSpace), value unchanged",
    parse_invoice(BASE.replace(b'currencyID="SAR">1000.00</cbc:PriceAmount>',
                               b'currencyID="SAR">\n      1000.00   </cbc:PriceAmount>')).lines[0].unit_price.value
    == "1000.00",
)

# ---- identity ---------------------------------------------------------------------------------

try:
    parse_invoice(BASE.decode())
    check("a str argument is refused", False, "accepted a str")
except TypeError:
    check("a str argument is refused", True)

two_tax_totals_with_subtotals = BASE.replace(
    b"<cac:TaxSubtotal>",
    b"<cac:TaxSubtotal></cac:TaxSubtotal><cac:TaxSubtotal>",
    1,
)
# the replaced snippet leaves an extra empty subtotal; the count still one TaxTotal -> accepted
check("a single TaxTotal with two breakdowns is still accepted", code_of(two_tax_totals_with_subtotals) == "ACCEPTED")

print()
if FAILS:
    print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
    return_code = 1
else:
    print("OK — order, per-line, BT-110/111, literals, emptiness, identity")
    return_code = 0
raise SystemExit(return_code)
