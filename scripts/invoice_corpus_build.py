#!/usr/bin/env python3
"""Write the invoice corpus: the authored fixtures, none of them taken from the SDK.

WHY A BUILDER AND NOT HAND-WRITTEN FILES: the fixtures differ by one or two elements, and a
difference that lives in a keyword argument is reviewable, while the same difference spread over
many copies is where a fixture quietly stops testing what its name says. The emitted files are
committed, and `scripts/test_invoice_corpus.py` regenerates them and diffs — so the builder and the
corpus cannot become two truths.

THE FOUR NOTES ARE FIXTURES, NOT SAMPLES: `381`/`383` in both modes, each carrying `BT-25` (BR-KSA-56)
and `KSA-10` (BR-KSA-17) — the two rows the Data Dictionary marks `NA` for an invoice and `M` for a
note. They are ours; the authority's four note samples live outside the repository and are measured by
`scripts/invoice_samples.py` and `scripts/invoice_text_measure.py --samples`.

THE SELLER IS DECLARED FAKE in every file: `شركة اختبار`, VAT number in the BR-KSA-40 shape
(15 digits, first and last `3`) that belongs to nobody, and `TEST — NOT A TAX INVOICE` in `cbc:Note`.

Case 3 is split in two because the measured XML does not carry a negative discount: a discount is a
POSITIVE amount with ChargeIndicator=false (BR-KSA-F-04 forbids negative amounts), and the only
negative value in the nineteen official samples is PayableRoundingAmount="-0.01". The sign rule is
tested on the value that actually carries a sign.
"""
from __future__ import annotations

import base64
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


def billing_reference(references: tuple[str, ...]) -> str:
    """`BT-25`, `1..n` (row 15 column I): one `cac:BillingReference` per original document.

    Placed where the authority's own note samples place it — after `cbc:TaxCurrencyCode` and before the
    additional document references — so the fixture is the shape the SDK's samples have.
    """
    return "".join(
        "\n  <cac:BillingReference><cac:InvoiceDocumentReference>"
        f"<cbc:ID>{reference}</cbc:ID>"
        "</cac:InvoiceDocumentReference></cac:BillingReference>"
        for reference in references
    )


def payment_means(reasons: tuple[str, ...]) -> str:
    """`KSA-10`, `0..*` (row 48), written the way the official notes write it: `PaymentMeansCode` 10.

    BR-KSA-17 makes at least one instance mandatory for 381/383; the row's own cardinality allows more,
    which is why the builder takes a tuple.
    """
    if not reasons:
        return ""
    notes = "".join(f"<cbc:InstructionNote>{reason}</cbc:InstructionNote>" for reason in reasons)
    return f"\n  <cac:PaymentMeans><cbc:PaymentMeansCode>10</cbc:PaymentMeansCode>{notes}</cac:PaymentMeans>"


def qr_ref_for(stem: str) -> str:
    """A QR payload that names THIS document.

    The corpus used one literal for every fixture, so `gate_5` could compare a multi-page document's
    decoded barcode with another document's string and still pass — all of them shared the constant.
    Each multi-page fixture now carries its own, so mixing two documents' codes is a visible failure.
    """
    return (
        "<cac:AdditionalDocumentReference><cbc:ID>QR</cbc:ID><cac:Attachment>"
        '<cbc:EmbeddedDocumentBinaryObject mimeCode="text/plain">'
        + base64.b64encode(f"TEST — NOT A TAX INVOICE · {stem}".encode("utf-8")).decode("ascii")
        + "</cbc:EmbeddedDocumentBinaryObject></cac:Attachment></cac:AdditionalDocumentReference>"
    )


def invoice(
    *,
    mode: str = "standard",
    invoice_id: str = "فاتورة-2026-0001",
    type_code: str = "388",
    transaction_code: str | None = None,
    signature: bool = True,
    qr: bool = True,
    qr_ref: str = QR_REF,
    seller: str = SELLER,
    buyer: str = BUYER,
    body: str = "",
    extra_totals: str = "",
    totals_text: str | None = None,
    references: tuple[str, ...] = (),
    reasons: tuple[str, ...] = (),
) -> str:
    # `transaction_code` is explicit only where the KSA-2 flags are the point of the fixture (the
    # self-billed case, position 7 = 1); every other fixture takes the mode's zero-flags code, exactly
    # as before, so the existing files stay byte-identical.
    code = transaction_code if transaction_code is not None else (
        "0100000" if mode == "standard" else "0200000")
    return (
        HEAD
        + (SIGNATURE if signature else "")
        + f"<cbc:ProfileID>reporting:1.0</cbc:ProfileID>"
        + f"<cbc:ID>{invoice_id}</cbc:ID>"
        + "<cbc:UUID>8d487816-70b8-4ade-a618-9d620b73814a</cbc:UUID>"
        + "<cbc:IssueDate>2026-12-03</cbc:IssueDate>"
        + "<cbc:IssueTime>09:30:00</cbc:IssueTime>"
        + f'<cbc:InvoiceTypeCode name="{code}">{type_code}</cbc:InvoiceTypeCode>'
        + "<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>"
        + "<cbc:TaxCurrencyCode>SAR</cbc:TaxCurrencyCode>"
        + f"<cbc:Note>{NOTE}</cbc:Note>"
        + billing_reference(references)
        + (qr_ref if qr else "")
        + seller
        + buyer
        + payment_means(reasons)
        + body
        + (totals_text if totals_text is not None else totals("1000.00", "150.00", "1150.00", "1150.00",
                                                               extra_totals))
        + "</Invoice>\n"
    )


ONE_LINE = line(1, "خدمة استشارية | Consulting service", "1.00", "1000.00", "1000.00", "150.00", "1150.00")


def many_rows(count: int, name: str = "خدمة استشارية | Consulting service") -> str:
    """`count` rows, each with its OWN number, placed INSIDE THE ARABIC HALF.

    Two requirements meet here. The row must be identifiable per page (a unique description), or a
    split row could be satisfied from a neighbour's identical cells. And the number must not travel
    after the pipe: measured — `… | Consulting service 2` comes back `… | 2 Consulting service`, a
    `mangled` row in PDFKit, while `… 2 | Consulting service` copies exactly on both readers. The
    fixture must not smuggle in a copy defect while it is measuring pagination.
    """
    head, separator, tail = name.partition(" | ")
    return "".join(line(index, f"{head} {index}{separator}{tail}", "1.00", "1000.00", "1000.00",
                        "150.00", "1150.00")
                   for index in range(1, count + 1))


def totals_for(count: int) -> str:
    """The totals CONSISTENT with `count` rows of 1000.00 at 15%: the SDK gate validates the arithmetic,
    so a fixture whose totals do not add up would be refused by the authority's own validator for a
    reason that has nothing to do with pagination."""
    net, vat, gross = 1000 * count, 150 * count, 1150 * count
    return totals(f"{net}.00", f"{vat}.00", f"{gross}.00", f"{gross}.00")


#: The description the wrapped case exists for: long enough to wrap onto three lines in the items table.
LONG_NAME = ("خدمة استشارية متخصصة في أنظمة الطاقة المتجددة والربط الكهربائي وإدارة الأحمال "
             "وتحليل الاستهلاك وتقارير الكفاءة السنوية للمنشآت الصناعية والتجارية "
             "| Specialised consulting service")

#: The two note fixtures' own identity: an IRN of the same shape as the invoice's (mixed identifier), a
#: different number, and the reference the note corrects. Deliberately NOT the same string as
#: `invoice_id`: a measurement that cannot tell the note's number from the invoice it references proves
#: nothing about either.
REFERENCE = "فاتورة-2026-0001"
CREDIT_ID = "إشعار-دائن-2026-0001"
DEBIT_ID = "إشعار-مدين-2026-0001"
CREDIT_REASON = "إلغاء التوريد | Supply cancellation"
DEBIT_REASON = "تعديل قيمة التوريد | Value amendment"
#: F3a review, finding 3: the Latin-led shape is the one PDFKit hands back with its halves swapped, and
#: it was only ever measured on the authority's own files — a footnote under `scope: samples`. A corpus
#: case with a Latin-led reason AND a Latin-led line name puts that shape inside the gate's live set, so
#: the declared limit is re-measured on every run instead of trusted.
LATIN_REASON = "Amendment of the supply value | تعديل قيمة التوريد"
LATIN_LINE = line(1, "Pencil | قلم", "1.00", "1000.00", "1000.00", "150.00", "1150.00")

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
    # ---- F3a: the four notes. 381/383 x standard/simplified, each carrying the two fields the Data
    # Dictionary marks `NA` for an invoice and `M` for a note: BT-25 (BR-KSA-56) and KSA-10 (BR-KSA-17).
    "standard-credit-note.xml": invoice(
        type_code="381", invoice_id=CREDIT_ID, body=ONE_LINE,
        references=(REFERENCE,), reasons=(CREDIT_REASON,),
    ),
    "standard-debit-note.xml": invoice(
        type_code="383", invoice_id=DEBIT_ID, body=ONE_LINE,
        references=(REFERENCE,), reasons=(DEBIT_REASON,),
    ),
    "simplified-credit-note.xml": invoice(
        type_code="381", mode="simplified", invoice_id=CREDIT_ID, body=ONE_LINE,
        references=(REFERENCE,), reasons=(CREDIT_REASON,),
    ),
    "simplified-debit-note.xml": invoice(
        type_code="383", mode="simplified", invoice_id=DEBIT_ID, body=ONE_LINE,
        references=(REFERENCE,), reasons=(DEBIT_REASON,),
    ),
    # the Latin-led shape, measured by the gate: a reason and a line name that both start with a Latin run
    "standard-credit-note-latin.xml": invoice(
        type_code="381", invoice_id=CREDIT_ID, body=LATIN_LINE,
        references=(REFERENCE,), reasons=(LATIN_REASON,),
    ),
    # ---- F3b: the multi-page corpus. FIVE fixtures, because each answers a question the others cannot:
    # a standard invoice past the old 9-row cap, a simplified one, a NOTE past its 7-row cap, a document
    # whose ROW COUNT is under the old nominal cap but whose wrapped descriptions overflow the page, and
    # a 60-row document — the only one that exercises a MIDDLE page (2 of 3) and a two-digit row index.
    # Their page counts are declared in `scripts/invoice_text_measure.EXPECTED_PAGES`.
    "standard-multipage.xml": invoice(
        invoice_id="فاتورة-2026-0012", body=many_rows(12), totals_text=totals_for(12), qr_ref=qr_ref_for("standard-multipage"),
    ),
    "simplified-multipage.xml": invoice(
        mode="simplified", invoice_id="فاتورة-2026-0013", body=many_rows(12), totals_text=totals_for(12), qr_ref=qr_ref_for("simplified-multipage"),
    ),
    "standard-credit-note-multipage.xml": invoice(
        type_code="381", invoice_id="إشعار-دائن-2026-0010", body=many_rows(10), totals_text=totals_for(10), qr_ref=qr_ref_for("standard-credit-note-multipage"),
        references=(REFERENCE,), reasons=(CREDIT_REASON,),
    ),
    "standard-wrapped-multipage.xml": invoice(
        invoice_id="فاتورة-2026-0014", body=many_rows(6, name=LONG_NAME), totals_text=totals_for(6), qr_ref=qr_ref_for("standard-wrapped-multipage"),
    ),
    "standard-multipage-60.xml": invoice(
        invoice_id="فاتورة-2026-0060", body=many_rows(60), totals_text=totals_for(60), qr_ref=qr_ref_for("standard-multipage-60"),
    ),
    # ---- F3c: the two accepted BT-3 additions from the authority's subset.
    # A `386` is the prepayment invoice (Implementation Standard §9.5); its two modes are the two
    # subtypes the same standard names. It carries the invoice layout and obligations unchanged — the
    # fixtures exist to prove the TYPE reaches the title and the metadata, not a different body.
    "standard-prepayment.xml": invoice(
        type_code="386", invoice_id="فاتورة-2026-0021", body=ONE_LINE,
        qr_ref=qr_ref_for("standard-prepayment"),
    ),
    "simplified-prepayment.xml": invoice(
        type_code="386", mode="simplified", invoice_id="فاتورة-2026-0022", body=ONE_LINE,
        qr_ref=qr_ref_for("simplified-prepayment"),
    ),
    # Self-billing is NOT a BT-3: the authority carries it in KSA-2 position 7 (`B`) on a 388, and DD
    # row 10 requires the human-readable title to say so. This fixture makes that title a page fact.
    "standard-self-billed.xml": invoice(
        invoice_id="فاتورة-2026-0023", transaction_code="0100001", body=ONE_LINE,
        qr_ref=qr_ref_for("standard-self-billed"),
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
