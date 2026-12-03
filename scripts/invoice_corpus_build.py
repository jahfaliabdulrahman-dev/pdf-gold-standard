#!/usr/bin/env python3
"""Write the F1 invoice corpus: eight fixtures we authored, none of them taken from the SDK.

WHY A BUILDER AND NOT EIGHT HAND-WRITTEN FILES: the eight differ by one or two elements, and a
difference that lives in a keyword argument is reviewable, while the same difference spread over
eight copies is where a fixture quietly stops testing what its name says. The emitted files are
committed, and `scripts/test_invoice_corpus.py` regenerates them and diffs — so the builder and the
corpus cannot become two truths.

THE SELLER IS DECLARED FAKE in every file: `شركة اختبار`, VAT number in the BR-KSA-40 shape
(15 digits, first and last `3`) that belongs to nobody, and `TEST — NOT A TAX INVOICE` in `cbc:Note`.

Case 3 is split in two because the measured XML does not carry a negative discount: a discount is a
POSITIVE amount with ChargeIndicator=false (BR-KSA-F-04 forbids negative amounts), and the only
negative value in the nineteen official samples is PayableRoundingAmount="-0.01". The sign rule is
tested on the value that actually carries a sign.
"""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "conformance", "corpus", "invoices")

FAKE_VAT = "399999999900003"
FAKE_CRN = "1010010000"
NOTE = "TEST — NOT A TAX INVOICE"

HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
    ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"'
    ' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"'
    ' xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2">'
)

SIGNATURE = (
    "<ext:UBLExtensions><ext:UBLExtension><ext:ExtensionURI>"
    "urn:oasis:names:specification:ubl:dsig:enveloped:xades</ext:ExtensionURI>"
    "<ext:ExtensionContent>"
    '<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#" Id="placeholder-signature">'
    "<ds:SignedInfo/></ds:Signature>"
    "</ext:ExtensionContent></ext:UBLExtension></ext:UBLExtensions>"
)

QR_REF = (
    "<cac:AdditionalDocumentReference><cbc:ID>QR</cbc:ID><cac:Attachment>"
    '<cbc:EmbeddedDocumentBinaryObject mimeCode="text/plain">'
    "VEVTVCBOT1QgQSBUQVggSU5WT0lDRQ=="
    "</cbc:EmbeddedDocumentBinaryObject></cac:Attachment></cac:AdditionalDocumentReference>"
)

SELLER = f"""
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyIdentification><cbc:ID schemeID="CRN">{FAKE_CRN}</cbc:ID></cac:PartyIdentification>
    <cac:PostalAddress>
      <cbc:StreetName>شارع الاختبار | Test Street</cbc:StreetName>
      <cbc:BuildingNumber>1234</cbc:BuildingNumber>
      <cbc:CitySubdivisionName>حي الاختبار | Test District</cbc:CitySubdivisionName>
      <cbc:CityName>الرياض | Riyadh</cbc:CityName>
      <cbc:PostalZone>12345</cbc:PostalZone>
      <cac:Country><cbc:IdentificationCode>SA</cbc:IdentificationCode></cac:Country>
    </cac:PostalAddress>
    <cac:PartyTaxScheme><cbc:CompanyID>{FAKE_VAT}</cbc:CompanyID>
      <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>
    <cac:PartyLegalEntity><cbc:RegistrationName>شركة اختبار | Test Company</cbc:RegistrationName></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>"""

BUYER = """
  <cac:AccountingCustomerParty><cac:Party>
    <cac:PartyIdentification><cbc:ID schemeID="CRN">1010020000</cbc:ID></cac:PartyIdentification>
    <cac:PostalAddress>
      <cbc:StreetName>شارع المشتري | Buyer Street</cbc:StreetName>
      <cbc:BuildingNumber>4321</cbc:BuildingNumber>
      <cbc:CitySubdivisionName>حي المشتري | Buyer District</cbc:CitySubdivisionName>
      <cbc:CityName>جدة | Jeddah</cbc:CityName>
      <cbc:PostalZone>54321</cbc:PostalZone>
      <cac:Country><cbc:IdentificationCode>SA</cbc:IdentificationCode></cac:Country>
    </cac:PostalAddress>
    <cac:PartyTaxScheme><cbc:CompanyID>311111111100003</cbc:CompanyID>
      <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>
    <cac:PartyLegalEntity><cbc:RegistrationName>مؤسسة المشتري | Buyer Est.</cbc:RegistrationName></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingCustomerParty>"""


def line(index: int, name: str, qty: str, price: str, net: str, vat: str, incl: str, percent: str = "15.00") -> str:
    return f"""
  <cac:InvoiceLine>
    <cbc:ID>{index}</cbc:ID>
    <cbc:InvoicedQuantity unitCode="PCE">{qty}</cbc:InvoicedQuantity>
    <cbc:LineExtensionAmount currencyID="SAR">{net}</cbc:LineExtensionAmount>
    <cac:TaxTotal>
      <cbc:TaxAmount currencyID="SAR">{vat}</cbc:TaxAmount>
      <cbc:RoundingAmount currencyID="SAR">{incl}</cbc:RoundingAmount>
    </cac:TaxTotal>
    <cac:Item>
      <cbc:Name>{name}</cbc:Name>
      <cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>{percent}</cbc:Percent>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory>
    </cac:Item>
    <cac:Price><cbc:PriceAmount currencyID="SAR">{price}</cbc:PriceAmount></cac:Price>
  </cac:InvoiceLine>"""


def totals(exclusive: str, vat: str, inclusive: str, payable: str, extra: str = "") -> str:
    return f"""
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="SAR">{vat}</cbc:TaxAmount>
    <cac:TaxSubtotal><cbc:TaxableAmount currencyID="SAR">{exclusive}</cbc:TaxableAmount>
      <cbc:TaxAmount currencyID="SAR">{vat}</cbc:TaxAmount>
      <cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>15.00</cbc:Percent>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:TaxCategory>
    </cac:TaxSubtotal>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:LineExtensionAmount currencyID="SAR">{exclusive}</cbc:LineExtensionAmount>
    <cbc:TaxExclusiveAmount currencyID="SAR">{exclusive}</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="SAR">{inclusive}</cbc:TaxInclusiveAmount>{extra}
    <cbc:PayableAmount currencyID="SAR">{payable}</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>"""


def invoice(
    *,
    mode: str = "standard",
    invoice_id: str = "فاتورة-2026-0001",
    signature: bool = True,
    qr: bool = True,
    seller: str = SELLER,
    buyer: str = BUYER,
    body: str = "",
    extra_totals: str = "",
) -> str:
    code = "0100000" if mode == "standard" else "0200000"
    return (
        HEAD
        + (SIGNATURE if signature else "")
        + f"<cbc:ProfileID>reporting:1.0</cbc:ProfileID>"
        + f"<cbc:ID>{invoice_id}</cbc:ID>"
        + "<cbc:UUID>8d487816-70b8-4ade-a618-9d620b73814a</cbc:UUID>"
        + "<cbc:IssueDate>2026-12-03</cbc:IssueDate>"
        + "<cbc:IssueTime>09:30:00</cbc:IssueTime>"
        + f'<cbc:InvoiceTypeCode name="{code}">388</cbc:InvoiceTypeCode>'
        + "<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>"
        + "<cbc:TaxCurrencyCode>SAR</cbc:TaxCurrencyCode>"
        + f"<cbc:Note>{NOTE}</cbc:Note>"
        + (QR_REF if qr else "")
        + seller
        + buyer
        + body
        + totals("1000.00", "150.00", "1150.00", "1150.00", extra_totals)
        + "</Invoice>\n"
    )


ONE_LINE = line(1, "خدمة استشارية | Consulting service", "1.00", "1000.00", "1000.00", "150.00", "1150.00")

CASES: dict[str, str] = {
    # 1 — a standard invoice carrying the clearing structure (placeholder signature + QR)
    "standard-clear.xml": invoice(body=ONE_LINE),
    # 2 — a simplified invoice
    "simplified.xml": invoice(mode="simplified", body=ONE_LINE),
    # 3a — a document-level discount: POSITIVE amount, ChargeIndicator=false (BR-KSA-F-04)
    "standard-doc-allowance.xml": invoice(
        body=ONE_LINE
        + """
  <cac:AllowanceCharge>
    <cbc:ChargeIndicator>false</cbc:ChargeIndicator>
    <cbc:AllowanceChargeReason>discount</cbc:AllowanceChargeReason>
    <cbc:Amount currencyID="SAR">100.00</cbc:Amount>
  </cac:AllowanceCharge>""",
        extra_totals='<cbc:AllowanceTotalAmount currencyID="SAR">100.00</cbc:AllowanceTotalAmount>',
    ),
    # 3b — the only negative value the official samples carry
    "standard-rounding.xml": invoice(
        body=ONE_LINE,
        extra_totals='<cbc:PayableRoundingAmount currencyID="SAR">-0.01</cbc:PayableRoundingAmount>',
    ),
    # 4 — a seller identified by a non-CRN scheme (BR-KSA-08 allows six; CRN is only one)
    "standard-no-crn.xml": invoice(
        body=ONE_LINE,
        seller=SELLER.replace('<cbc:ID schemeID="CRN">1010010000</cbc:ID>', '<cbc:ID schemeID="700">7001234567</cbc:ID>'),
    ),
    # 5 — an invoice number starting with a Latin letter: the PDFium value-side limit, measured in B
    "standard-latin-id.xml": invoice(invoice_id="INV-2026-001", body=ONE_LINE),
    # 6 — a standard invoice with no signature: STANDARD_NOT_CLEARED
    "standard-unsigned.xml": invoice(signature=False, body=ONE_LINE),
    # 8 — a simplified invoice with no signature: SIMPLIFIED_NOT_SIGNED. Its own code, because the
    # owner's 3 Dec decision refuses a paper the buyer cannot verify, and because otherwise a standard
    # invoice relabelled `02` would walk past the clearing check.
    "simplified-unsigned.xml": invoice(mode="simplified", signature=False, body=ONE_LINE),
    # 7 — a DTD with an external entity: XML_UNSAFE, and no network request
    "xxe.xml": (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE Invoice [<!ENTITY xxe SYSTEM "http://127.0.0.1:9/never-fetched">]>\n'
        "<!-- TEST — NOT A TAX INVOICE · شركة اختبار · 399999999900003 -->\n"
        '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
        ' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
        "<cbc:ID>&xxe;</cbc:ID></Invoice>\n"
    ),
}


def main() -> int:
    out = os.environ.get("INVOICE_CORPUS_OUT", OUT)
    os.makedirs(out, exist_ok=True)
    for name, text in CASES.items():
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(f"wrote {len(CASES)} files to {os.path.normpath(out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
