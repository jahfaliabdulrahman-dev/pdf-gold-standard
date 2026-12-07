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

import dataclasses
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)
sys.path.insert(0, HERE)

import pdf_gold.invoice.parse as P                                     # noqa: E402

from pdf_gold.invoice import InvoiceRejected, parse_invoice            # noqa: E402
from pdf_gold.invoice.errors import RejectionCode                      # noqa: E402
from pdf_gold.invoice.format import document_title, is_self_billed, xmp_title  # noqa: E402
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
# ---- F3a: 381/383 are in scope, and the two codes outside it stay refused by name ---------------

def note(type_code: str = "381", mode: str = "standard", **kwargs) -> str:
    """A note built by the corpus builder, so the fixture and the corpus cannot disagree."""
    return invoice(type_code=type_code, invoice_id="إشعار-دائن-2026-0009",
                   mode=mode, body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00"),
                   references=("فاتورة-2026-0001",), reasons=("إلغاء التوريد | Supply cancellation",), **kwargs)


for code, expected_kind in (("381", "credit"), ("383", "debit")):
    for mode in ("standard", "simplified"):
        parsed = parse_invoice(note(code, mode).encode())
        check(f"a {code} {mode} note is ACCEPTED, kind={expected_kind}",
              parsed.kind == expected_kind and parsed.mode == mode
              and parsed.profile == f"{expected_kind}-{mode}",
              f"got {parsed.kind}/{parsed.mode}/{parsed.profile}")
check(
    "a 381 note reads BOTH note fields (the `isinstance(el, str)` bug returned ())",
    (lambda inv: inv.billing_reference == "فاتورة-2026-0001"
     and inv.billing_references == ("فاتورة-2026-0001",)
     and inv.note_reasons == ("إلغاء التوريد | Supply cancellation",))(parse_invoice(note().encode())),
    "note_reasons or billing_references came back empty",
)
for outside in ("389", "999"):
    exc = rejection(BASE.replace(b'>388<', f'>{outside}<'.encode()))
    check(f"a {outside} document -> TYPE_UNSUPPORTED_V1 and the message names what is supported",
          exc.code is RejectionCode.TYPE_UNSUPPORTED_V1 and "381" in exc.message and "383" in exc.message,
          f"{exc.code} {exc.message[:60]}")
check("the 389 refusal names BR-KSA-05, not a later phase: self-billing is 388 + KSA-2 position 7",
      "BR-KSA-05" in rejection(BASE.replace(b'>388<', b'>389<')).message
      and "position 7" in rejection(BASE.replace(b'>388<', b'>389<')).message)

# ---- F3c: 386 is inside the KSA subset; the title carries the type; self-billing is the flag ---------
SERVICE = line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00")
for mode, title in (("standard", "فاتورة الدفعة المقدمة"),
                    ("simplified", "فاتورة الدفعة المقدمة المبسطة")):
    parsed = parse_invoice(invoice(type_code="386", mode=mode, body=SERVICE).encode())
    check(f"a 386 {mode} prepayment invoice is ACCEPTED, invoice profile, title {title!r}",
          parsed.kind == "invoice" and parsed.type_code == "386"
          and parsed.profile == f"invoice-{mode}" and document_title(parsed) == title,
          f"got {parsed.kind}/{parsed.type_code}/{parsed.profile}/{document_title(parsed)!r}")
    check(f"a 386 {mode} XMP title is the literal {title!r} + mode + id, not the 388 string",
          xmp_title(parsed) == f"{title} {mode} {parsed.invoice_id}",
          repr(xmp_title(parsed)))

self_billed = parse_invoice(invoice(transaction_code="0100001", body=SERVICE).encode())
check("a 388 with KSA-2 position 7 = 1 is self-billed and its title says so (DD row 10)",
      is_self_billed(self_billed.kind, self_billed.mode, self_billed.transaction_code)
      and document_title(self_billed) == "فاتورة ذاتية ضريبية",
      f"{self_billed.transaction_code} {document_title(self_billed)!r}")
check("a self-billed 388's XMP title is the same literal string, not the 388 one",
      xmp_title(self_billed) == f"فاتورة ذاتية ضريبية standard {self_billed.invoice_id}",
      repr(xmp_title(self_billed)))
_composed = parse_invoice(invoice(type_code="386", transaction_code="0100001", body=SERVICE).encode())
check("a 386 with KSA-2 position 7 = 1 gets the composed self-billed prepayment title",
      document_title(_composed) == "فاتورة ذاتية ضريبية للدفعة المقدمة")
check("the composed 386 self-billed XMP title is the literal composition, not either half",
      xmp_title(_composed) == f"فاتورة ذاتية ضريبية للدفعة المقدمة standard {_composed.invoice_id}",
      repr(xmp_title(_composed)))
plain = parse_invoice(BASE)
check("a plain 388 keeps the exact title and XMP title main wrote (B=0)",
      document_title(plain) == "فاتورة ضريبية"
      and xmp_title(plain) == f"فاتورة ضريبية standard {plain.invoice_id}",
      f"{document_title(plain)!r} / {xmp_title(plain)!r}")
plain_simplified = parse_invoice(invoice(mode="simplified", body=SERVICE).encode())
check("a plain simplified 388 keeps the page title مبسطة and main's XMP title WITHOUT it",
      document_title(plain_simplified) == "فاتورة ضريبية مبسطة"
      and xmp_title(plain_simplified) == f"فاتورة ضريبية simplified {plain_simplified.invoice_id}",
      f"{document_title(plain_simplified)!r} / {xmp_title(plain_simplified)!r}")
check("a simplified invoice with KSA-2 position 7 = 1 is NOT marked self-billed (BR-KSA-31)",
      not is_self_billed("invoice", "simplified", "0200001")
      and document_title(parse_invoice(invoice(mode="simplified", transaction_code="0200001", body=SERVICE).encode()))
      == "فاتورة ضريبية مبسطة")
check("KSA-2 position 6 (S) is the SUMMARY flag: a 388 with 0100010 is NOT self-billed",
      not is_self_billed("invoice", "standard", "0100010"))

# ---- the two required note fields, by absence AND by emptiness, with the literal XPath ---------
BT25 = "cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID"
KSA10 = "cac:PaymentMeans/cbc:InstructionNote"
no_reference = note().replace(
    "<cac:BillingReference><cac:InvoiceDocumentReference><cbc:ID>فاتورة-2026-0001</cbc:ID>"
    "</cac:InvoiceDocumentReference></cac:BillingReference>", "")
exc = rejection(no_reference.encode())
check("a note with NO BT-25 is FIELD_MISSING naming the literal XPath",
      exc.code is RejectionCode.FIELD_MISSING and BT25 in exc.xpaths, f"{exc.code} {exc.xpaths}")
empty_reference = note().replace("<cbc:ID>فاتورة-2026-0001</cbc:ID>", "<cbc:ID></cbc:ID>")
exc = rejection(empty_reference.encode())
check("a note with an EMPTY BT-25 is FIELD_MISSING too (BR-KSA-F-03)",
      exc.code is RejectionCode.FIELD_MISSING and BT25 in exc.xpaths, f"{exc.code} {exc.xpaths}")
no_reason = note().replace(
    "<cbc:InstructionNote>إلغاء التوريد | Supply cancellation</cbc:InstructionNote>", "")
exc = rejection(no_reason.encode())
check("a note with NO KSA-10 is FIELD_MISSING naming the literal XPath",
      exc.code is RejectionCode.FIELD_MISSING and KSA10 in exc.xpaths, f"{exc.code} {exc.xpaths}")
empty_reason = note().replace(
    "<cbc:InstructionNote>إلغاء التوريد | Supply cancellation</cbc:InstructionNote>",
    "<cbc:InstructionNote></cbc:InstructionNote>")
exc = rejection(empty_reason.encode())
check("a note with an EMPTY KSA-10 is FIELD_MISSING too",
      exc.code is RejectionCode.FIELD_MISSING and KSA10 in exc.xpaths, f"{exc.code} {exc.xpaths}")

# the same absence on a 388 is NOT a refusal: the row's `O`/`R` cells say NA
check("a 388 invoice without BT-25 or KSA-10 is still ACCEPTED", code_of(BASE) == "ACCEPTED")

# ---- 1..n and 0..*: every instance is read, the single-value field is the first ----------------
two_refs = note().replace(
    "</cac:InvoiceDocumentReference></cac:BillingReference>",
    "</cac:InvoiceDocumentReference></cac:BillingReference>"
    "<cac:BillingReference><cac:InvoiceDocumentReference><cbc:ID>فاتورة-2026-0002</cbc:ID>"
    "</cac:InvoiceDocumentReference></cac:BillingReference>")
parsed = parse_invoice(two_refs.encode())
check("two BT-25 references are BOTH read, and `billing_reference` is the FIRST",
      parsed.billing_references == ("فاتورة-2026-0001", "فاتورة-2026-0002")
      and parsed.billing_reference == "فاتورة-2026-0001",
      f"got {parsed.billing_references!r} / {parsed.billing_reference!r}")
two_reasons = note().replace(
    "</cac:PaymentMeans>",
    "<cbc:InstructionNote>سبب ثانٍ | Second reason</cbc:InstructionNote></cac:PaymentMeans>")
parsed = parse_invoice(two_reasons.encode())
check("two KSA-10 reasons are BOTH read, in document order",
      parsed.note_reasons == ("إلغاء التوريد | Supply cancellation", "سبب ثانٍ | Second reason"),
      f"got {parsed.note_reasons!r}")

# ---- a blank instance beside a populated one is still a blank (BR-KSA-F-03) --------------------
mixed_blank = two_refs.replace("<cbc:ID>فاتورة-2026-0002</cbc:ID>", "<cbc:ID> </cbc:ID>")
exc = rejection(mixed_blank.encode())
check("a note whose SECOND BT-25 is blank is refused, not silently printed without it",
      exc.code is RejectionCode.FIELD_MISSING and BT25 in exc.xpaths, f"{exc.code} {exc.xpaths}")
mixed_reason = note().replace(
    "</cac:PaymentMeans>",
    "<cbc:InstructionNote></cbc:InstructionNote></cac:PaymentMeans>")
exc = rejection(mixed_reason.encode())
check("a note whose SECOND KSA-10 is blank is refused too",
      exc.code is RejectionCode.FIELD_MISSING and KSA10 in exc.xpaths, f"{exc.code} {exc.xpaths}")

# ---- the table IS what demands them (mutating it moves the refusal) ----------------------------
original_reference = P._FIELDS_BY_KEY["billing_reference"]
original_tuple = P.FIELDS
try:
    relaxed = dataclasses.replace(original_reference, required=frozenset())
    P._FIELDS_BY_KEY["billing_reference"] = relaxed
    P.FIELDS = tuple(relaxed if f.key == "billing_reference" else f for f in P.FIELDS)
    check("relaxing the TABLE's `billing_reference.required` accepts a note without BT-25",
          code_of(no_reference.encode()) == "ACCEPTED",
          "the demand lives in the code, not in the table")
finally:
    P._FIELDS_BY_KEY["billing_reference"] = original_reference
    P.FIELDS = original_tuple
check("the table is restored and the note without BT-25 is refused again",
      rejection(no_reference.encode()).code is RejectionCode.FIELD_MISSING)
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

exc = rejection(re.sub(rb"<cbc:ID>[^<]*</cbc:ID>", b"<cbc:ID></cbc:ID>", BASE, count=1))
check(
    "an EMPTY required element is a missing field, not a value",
    exc.code is RejectionCode.FIELD_MISSING and "cbc:ID" in exc.xpaths,
    f"{exc.code} {exc.xpaths}",
)
exc = rejection(re.sub(rb"<cbc:ID>[^<]*</cbc:ID>", b"", BASE, count=1).replace(b"<cbc:IssueDate>2026-12-03</cbc:IssueDate>", b""))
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

# ---- a body is not optional ---------------------------------------------------------------
no_lines = invoice(body="").encode()
exc = rejection(no_lines)
check(
    "an invoice with ZERO lines is refused, not accepted vacuously",
    exc.code is RejectionCode.FIELD_MISSING and any(x == "cac:InvoiceLine" for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)

# ---- the other half of STANDARD_NOT_CLEARED ------------------------------------------------
no_qr = BASE.replace(b"<cac:AdditionalDocumentReference><cbc:ID>QR</cbc:ID>", b"<cac:AdditionalDocumentReference><cbc:ID>NOQR</cbc:ID>")
exc = rejection(no_qr)
check(
    "a standard invoice with a signature but NO QR is refused",
    exc.code is RejectionCode.STANDARD_NOT_CLEARED and any("QR" in x for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)

# ---- order: identity before scope ---------------------------------------------------------
check(
    "381 AND a malformed @name reports XML_NOT_UBL, the earlier defect",
    code_of(BASE.replace(b'name="0100000">388<', b'name="010000X">381<'))
    == RejectionCode.XML_NOT_UBL.value,
)

# ---- BR-KSA-63 fires on an EMPTY member, not only on a deleted one -------------------------
empty_member = invoice(body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00"))
empty_member = empty_member.replace(
    "<cbc:BuildingNumber>4321</cbc:BuildingNumber>", "<cbc:BuildingNumber></cbc:BuildingNumber>"
)
exc = rejection(empty_member.encode())
check(
    "BR-KSA-63: an EMPTY buyer building number is refused, not just a missing one",
    exc.code is RejectionCode.FIELD_MISSING and any("BuildingNumber" in x for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)

# ---- xsd:boolean: `1` is a charge, not a discount -----------------------------------------
charged = invoice(body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00"))
charged = charged.replace(
    '<cac:TaxTotal>\n    <cbc:TaxAmount currencyID="SAR">150.00</cbc:TaxAmount>',
    '<cac:AllowanceCharge><cbc:ChargeIndicator>1</cbc:ChargeIndicator>'
    '<cbc:Amount currencyID="SAR">10.00</cbc:Amount></cac:AllowanceCharge>'
    '<cac:TaxTotal>\n    <cbc:TaxAmount currencyID="SAR">150.00</cbc:TaxAmount>',
)
inv = parse_invoice(charged.encode())
check(
    'ChargeIndicator "1" is read as a charge (xsd:boolean), and the lexical value is kept',
    inv.document_allowances and inv.document_allowances[0].is_charge is True
    and inv.document_allowances[0].charge_indicator == "1",
    f"got {inv.document_allowances}",
)

# ---- a non-XSD whitespace character is NOT collapsed --------------------------------------
nbsp = BASE.replace(b'currencyID="SAR">1000.00</cbc:PriceAmount>',
                    'currencyID="SAR">1\u00a0000.00</cbc:PriceAmount>'.encode())
exc = rejection(nbsp)
check(
    "U+00A0 inside an amount is REFUSED, not silently collapsed: it is not xsd:decimal whitespace",
    exc.code is RejectionCode.XML_NOT_UBL and any("PriceAmount" in x for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)

# ---- the table IS the read path -----------------------------------------------------------

original = P._FIELDS_BY_KEY["seller_vat"]
original_tuple = P.FIELDS
try:
    replaced = dataclasses.replace(
        original, xpath="cac:AccountingSupplierParty/cac:Party/cbc:NoSuchElement"
    )
    P._FIELDS_BY_KEY["seller_vat"] = replaced
    P.FIELDS = tuple(replaced if f.key == "seller_vat" else f for f in P.FIELDS)
    moved = rejection(BASE)
    check(
        "mutating ONE table xpath changes what the parser reads (no private copy of the path)",
        moved.code is RejectionCode.FIELD_MISSING
        and any("NoSuchElement" in x for x in moved.xpaths),
        f"{moved.code} {moved.xpaths[:3]}",
    )
finally:
    P._FIELDS_BY_KEY["seller_vat"] = original
    P.FIELDS = original_tuple
check("the table is restored and the invoice parses again", code_of(BASE) == "ACCEPTED")

# ---- lexical shape of every PRINTED value, before anything is drawn -------------------------
bad_amount = BASE.replace(b'currencyID="SAR">1150.00</cbc:PayableAmount>', b'currencyID="SAR">abc</cbc:PayableAmount>')
exc = rejection(bad_amount)
check(
    "PayableAmount=\"abc\" is refused before the render, with the field XPath",
    exc.code is RejectionCode.XML_NOT_UBL and any("PayableAmount" in x for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)
comma = BASE.replace(b'currencyID="SAR">1150.00</cbc:PayableAmount>', b'currencyID="SAR">1,150.00</cbc:PayableAmount>')
check(
    "a thousands comma INSIDE the XML is refused (it is ours to add, never the document's)",
    rejection(comma).code is RejectionCode.XML_NOT_UBL,
)
bad_date = BASE.replace(b"<cbc:IssueDate>2026-12-03</cbc:IssueDate>", b"<cbc:IssueDate>2026-13-01</cbc:IssueDate>")
exc = rejection(bad_date)
check(
    "IssueDate=2026-13-01 is refused: the pattern alone would pass, the calendar does not",
    exc.code is RejectionCode.XML_NOT_UBL and any("IssueDate" in x for x in exc.xpaths),
    f"{exc.code} {exc.xpaths}",
)
check(
    "a valid date and time still pass",
    code_of(BASE.replace(b"<cbc:IssueDate>2026-12-03</cbc:IssueDate>", b"<cbc:IssueDate>2026-02-28</cbc:IssueDate>")
            .replace(b"<cbc:IssueTime>09:30:00</cbc:IssueTime>", b"<cbc:IssueTime>23:59:59</cbc:IssueTime>")) == "ACCEPTED",
)
# the declared scope: only PRINTED values are checked. A simplified invoice does not print BT-110,
# so a malformed one there is out of scope of this pass — recorded, not silently assumed.
simplified_bad_vat = invoice(mode="simplified", body=line(1, "خدمة | Service", "1.00", "1000.00", "1000.00", "150.00", "1150.00"))
simplified_bad_vat = simplified_bad_vat.replace('currencyID="SAR">150.00</cbc:TaxAmount>', 'currencyID="SAR">abc</cbc:TaxAmount>', 1)
check(
    "the lexical pass covers what the mode PRINTS: a malformed BT-110 on a simplified invoice is not our refusal",
    code_of(simplified_bad_vat.encode()) == "ACCEPTED",
)

# ---- NO LINE-COUNT CAP (F3b): the one-page limit is retired, the CODE stays in the contract ----------
# The old numbers (9 for an invoice, 7 for a note) were paper measurements. F3b lifted the refusal: a
# document longer than the paper continues on another page, and the parser — which never draws — must
# accept it. What remains is the code itself: `RejectionCode` is a closed set a caller switches on.
one_line = BASE[BASE.index(b"<cac:InvoiceLine>"):BASE.index(b"</cac:InvoiceLine>") + len(b"</cac:InvoiceLine>")]
many = BASE.replace(one_line, b"\n    ".join([one_line] * 60))
inv_many = parse_invoice(many)
check("60 lines parse: the one-page cap is retired", len(inv_many.lines) == 60, str(len(inv_many.lines)))

import os as _os                                                            # noqa: E402

_note_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "conformance", "corpus",
                           "invoices", "standard-credit-note.xml")
NOTE_BASE = open(_note_path, "rb").read()
_note_lines = NOTE_BASE[NOTE_BASE.index(b"<cac:InvoiceLine>"):NOTE_BASE.index(b"</cac:InvoiceLine>")
                        + len(b"</cac:InvoiceLine>")]
note_over = NOTE_BASE.replace(_note_lines, b"\n    ".join([_note_lines] * 8))
check("a note of 8 lines parses: its old 7-row cap is retired too",
      len(parse_invoice(note_over).lines) == 8)

check("TOO_LONG_V1 is still IN the enum — a closed contract is not narrowed by a retirement",
      RejectionCode.TOO_LONG_V1.value == "TOO_LONG_V1")
# A retirement is only real if NO PATH RAISES IT. Walk the ASTs of the package (a comment or a docstring
# that NAMES the code is documentation, not a raise): the enum member may be referenced only in
# `errors.py`, where it is declared.
import ast as _ast                                                          # noqa: E402
import pathlib as _pathlib                                                  # noqa: E402

_pkg = _pathlib.Path(_os.path.dirname(_os.path.abspath(__file__))).parent / "pdf_gold" / "invoice"


def _mentions(path) -> bool:
    tree = _ast.parse(path.read_text(encoding="utf-8"))
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Attribute) and node.attr == "TOO_LONG_V1":
            return True
        if isinstance(node, _ast.Name) and node.id == "TOO_LONG_V1":
            return True
    return False


_raising = sorted(p.name for p in _pkg.glob("*.py") if _mentions(p))
check("no package module except errors.py references TOO_LONG_V1: nothing can raise a retired code",
      _raising == ["errors.py"], str(_raising))

# ---- a blank instance of a REQUIRED field is BR-KSA-F-03 in every profile, 388 included ----------
# Uniform on purpose: `_has_empty` is not a note-only rule. Before F3a a duplicated element whose second
# instance was empty fell through to `_one()`'s duplicate guard and was reported as `XML_NOT_UBL` — a
# misleading code for a field that is present-but-blank. The XPath must name the field either way.
_currency = b"<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>"
assert _currency in BASE
blank_twin = BASE.replace(_currency, _currency + b"<cbc:DocumentCurrencyCode></cbc:DocumentCurrencyCode>")
blank_exc = rejection(blank_twin)
check("a 388 with a blank second currency element is FIELD_MISSING, naming the field",
      blank_exc.code is RejectionCode.FIELD_MISSING
      and any("DocumentCurrencyCode" in p for p in blank_exc.xpaths), blank_exc.message[:160])

print()
if FAILS:
    print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
    return_code = 1
else:
    print("OK — order, per-line, BT-110/111, literals, emptiness, identity")
    return_code = 0
raise SystemExit(return_code)
