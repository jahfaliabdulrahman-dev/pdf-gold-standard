"""ZATCA UBL 2.1 invoice XML -> `Invoice`. No drawing here: stage A is the contract and the refusals.

THREE THINGS THIS MODULE REFUSES TO DO, each because a measurement said so:

1. It does not convert a number. The official samples carry `"00.00"`, `"2000"` beside `"2000.00"`,
   and `"2.000000"`; every numeric round trip destroys one of them, and the printing gate compares the
   extracted text to the XML string.

2. It does not trust the byte sequence to detect a DTD. Measured on this machine: a UTF-16 or UTF-32
   document carrying `<!DOCTYPE … [<!ENTITY …>]>` parses fine while an ASCII scan for `b"<!DOCTYPE"`
   finds nothing. The parser is the authority, so the check reads `docinfo` AFTER parsing — with
   `resolve_entities=False` and `load_dtd=False` the entity is never expanded and no network is used,
   so parsing first is safe and the detection is encoding-independent.

3. It does not read `cac:TaxTotal/cbc:TaxAmount` as "the VAT total". That path matches TWO nodes in
   ALL nineteen official samples; on the USD invoice the first is 1068.75 SAR and the invoice's own
   total is 285 USD. BR-KSA-EN16931-08/09 separate them by the presence of `TaxSubtotal`, which is
   the rule implemented below.

REJECTION ORDER is part of the contract and is asserted by the corpus: unsafe -> not-UBL -> type ->
cleared -> missing. A document with two defects reports the earlier one.
"""
from __future__ import annotations

import re

from lxml import etree

from .errors import InvoiceRejected, RejectionCode
from .fields import (
    BR_KSA_63_GROUP,
    FIELDS,
    HEADER_FIELDS,
    LINE_FIELDS,
    Field,
    STANDARD,
    SIMPLIFIED,
)
from .model import Amount, DocumentAllowance, Invoice, Line, Party, Totals

NS = {
    "ubl": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
}

UBL_INVOICE_ROOT = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"

#: KSA-2 = NNPNESB: NN is the subtype (01 tax / 02 simplified), then five four-valued flags.
TRANSACTION_CODE = re.compile(r"^0[12][01]{5}$")

#: BR-KSA-28/29/30 fix the signature structure; presence is what this module checks, and it says so
#: in the README and in the certificate: cryptographic validity is the authority's SDK's job (F-G10).
SIGNATURE_XPATH = "ext:UBLExtensions/ext:UBLExtension/ext:ExtensionContent//ds:Signature"


def parse_invoice(invoice_xml: bytes) -> Invoice:
    """Parse the bytes an issuer handed us. Every refusal carries a code and, where relevant, XPaths."""
    if not isinstance(invoice_xml, (bytes, bytearray)):
        raise TypeError("parse_invoice takes the bytes as they arrived, not a str")

    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, recover=False
    )
    try:
        root = etree.fromstring(bytes(invoice_xml), parser)
    except etree.XMLSyntaxError as exc:
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL, f"the document is not well-formed XML: {exc}"
        ) from exc

    _refuse_unsafe(root)

    if root.tag != UBL_INVOICE_ROOT:
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL,
            f"the root element is {root.tag!r}, not the UBL 2.1 Invoice root",
            (UBL_INVOICE_ROOT,),
        )

    tree = root.getroottree()
    type_code = _one(root, "cbc:InvoiceTypeCode")
    _require_present(type_code, "cbc:InvoiceTypeCode")
    if (type_code.text or "").strip() != "388":
        raise InvoiceRejected(
            RejectionCode.TYPE_UNSUPPORTED_V1,
            f"InvoiceTypeCode {type_code.text!r} is outside F1: only 388 (a tax invoice) renders here."
            " Credit (381) and debit (383) notes are F2 by name.",
            ("cbc:InvoiceTypeCode",),
        )

    transaction_code = type_code.get("name")
    _require_present(transaction_code, "cbc:InvoiceTypeCode/@name")
    if not TRANSACTION_CODE.match(transaction_code or ""):
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL,
            f"the transaction code {transaction_code!r} is not NNPNESB (BR-KSA-06)",
            ("cbc:InvoiceTypeCode/@name",),
        )

    mode = STANDARD if transaction_code.startswith("01") else SIMPLIFIED

    has_signature = bool(root.xpath(SIGNATURE_XPATH, namespaces=NS))
    has_qr = bool(root.xpath("cac:AdditionalDocumentReference[cbc:ID='QR']", namespaces=NS))
    if mode == STANDARD and not (has_signature and has_qr):
        missing = []
        if not has_signature:
            missing.append(SIGNATURE_XPATH)
        if not has_qr:
            missing.append("cac:AdditionalDocumentReference[cbc:ID='QR']")
        raise InvoiceRejected(
            RejectionCode.STANDARD_NOT_CLEARED,
            "a standard invoice must carry the clearing structure: the UBL signature and the QR reference."
            " This checks that the structure EXISTS; whether the stamp is cryptographically valid is the"
            " authority SDK's test (F-G10), not ours.",
            tuple(missing),
        )

    missing = _missing(root, mode)
    if missing:
        raise InvoiceRejected(
            RejectionCode.FIELD_MISSING,
            f"{len(missing)} field(s) that the {mode} template prints are absent or empty",
            tuple(missing),
        )

    return _build(root, mode, transaction_code, has_signature)


# ---------------------------------------------------------------------------------------------
# refusals


def _refuse_unsafe(root: etree._Element) -> None:
    """A declared DTD — internal or external — is refused. Encoding-independent, by construction."""
    info = root.getroottree().docinfo
    doctype = (info.doctype or "").strip()
    if doctype or info.internalDTD is not None:
        raise InvoiceRejected(
            RejectionCode.XML_UNSAFE,
            "the document declares a DTD (or an internal entity set); F1 refuses any document that can"
            " define an entity, before a single field is read",
            ("<!DOCTYPE",),
        )


def _require_present(value, xpath: str) -> None:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise InvoiceRejected(RejectionCode.FIELD_MISSING, f"{xpath} is absent or empty", (xpath,))


def _has_value(node: etree._Element, xpath: str) -> bool:
    """An element that exists but carries no text is MISSING, not empty.

    BR-KSA-F-03 forbids empty elements outright. The point of testing here rather than only in the
    reader is that `_nodes()` alone answers «is it there?» — and `<cbc:ID></cbc:ID>` is there, so the
    first version of this file accepted a document whose invoice number would print as nothing.
    """
    for el in _nodes(node, xpath):
        if isinstance(el, str):            # an attribute path returns the value, not a node
            if el.strip():
                return True
            continue
        if el.text is not None and el.text.strip():
            return True
    return False


def _missing(root: etree._Element, mode: str) -> list[str]:
    """Every absent required field, in one pass: header fields, then each line by index."""
    out: list[str] = []
    for f in FIELDS:
        if f.line_level or mode not in f.required:
            continue
        if not _has_value(root, f.xpath):
            out.append(f.xpath)
        elif f.currency_attr and not _attr_present(root, f.xpath, f.currency_attr):
            out.append(f"{f.xpath}/@{f.currency_attr}")

    lines = root.findall("cac:InvoiceLine", namespaces=NS)
    for index, line in enumerate(lines, start=1):
        for f in LINE_FIELDS:
            if mode not in f.required:
                continue
            rel = _line_path(f)
            if not _has_value(line, rel):
                out.append(f"cac:InvoiceLine[{index}]/{rel}")
            elif f.currency_attr and not _attr_present(line, rel, f.currency_attr):
                out.append(f"cac:InvoiceLine[{index}]/{rel}/@{f.currency_attr}")

    out.extend(_br_ksa_63(root, mode))
    return out


def _br_ksa_63(root: etree._Element, mode: str) -> list[str]:
    """BR-KSA-63: a Saudi buyer address is mandatory as a GROUP, not field by field.

    Demanding these six unconditionally would refuse every export invoice; demanding none of them
    accepts a standard invoice to a Saudi buyer with no district. The condition is the rule.
    """
    if mode != STANDARD:
        return []
    country = _text(root, "cac:AccountingCustomerParty/cac:Party/cac:PostalAddress/cac:Country/cbc:IdentificationCode")
    if (country or "").strip().upper() != "SA":
        return []
    out = []
    for key in BR_KSA_63_GROUP:
        f = next(x for x in FIELDS if x.key == key)
        if not _nodes(root, f.xpath):
            out.append(f.xpath)
    return out


# ---------------------------------------------------------------------------------------------
# reading


def _line_path(field: Field) -> str:
    """A line field's XPath relative to its own `cac:InvoiceLine`, not to the invoice root.

    The table stores ONE canonical path per field, rooted at the invoice, because that is how a
    reviewer diffs it against the Data Dictionary. Reading a line field hands the reader the line
    element instead of the document, so the leading segment is removed HERE, once — passing the
    canonical path to `line.xpath()` looks for a line inside a line and finds nothing.
    """
    prefix = "cac:InvoiceLine/"
    if not field.xpath.startswith(prefix):
        raise AssertionError(f"line field {field.key} is not rooted at cac:InvoiceLine: {field.xpath}")
    return field.xpath[len(prefix):]


def _nodes(node: etree._Element, xpath: str) -> list[etree._Element]:
    return node.xpath(xpath, namespaces=NS)


def _one(root: etree._Element, xpath: str) -> etree._Element | None:
    got = _nodes(root, xpath)
    if len(got) > 1:
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL,
            f"{xpath} matches {len(got)} elements where the field table allows one; the document is"
            " ambiguous and F1 will not guess which one to print",
            (xpath,),
        )
    return got[0] if got else None


def _attr_present(node: etree._Element, xpath: str, attr: str) -> bool:
    el = _one(node, xpath)
    return el is not None and (el.get(attr) or "").strip() != ""


def _text(root: etree._Element, xpath: str) -> str | None:
    """Text fields keep the document's own characters. Only emptiness is normalised (BR-KSA-F-03)."""
    el = _one(root, xpath)
    if el is None or el.text is None or not el.text.strip():
        return None
    return el.text


def _amount(node: etree._Element, field: Field, line_relative: bool = False) -> Amount | None:
    """A monetary value, collapsed exactly as `xsd:decimal` defines its own whiteSpace facet.

    Collapse is the SCHEMA's rule for this type, not a formatting choice: it removes surrounding
    whitespace and runs of it, and changes nothing else — `"00.00"` stays `"00.00"`.
    """
    path = _line_path(field) if line_relative else field.xpath
    el = _one(node, path)
    if el is None or el.text is None:
        return None
    value = " ".join(el.text.split())
    if not value:
        return None
    currency = None
    if field.currency_attr:
        currency = (el.get(field.currency_attr) or "").strip() or None
    return Amount(value=value, currency=currency)


def _first_text(root: etree._Element, xpath: str) -> str | None:
    """For the two genuinely repeatable paths (one exemption reason per VAT breakdown).

    `_one` is right for a field that the table declares singular; a breakdown may carry several, and
    the paper prints the first non-empty one in stage A. Stage B decides whether all are printed.
    """
    for el in _nodes(root, xpath):
        if el.text and el.text.strip():
            return el.text
    return None


def _party(root: etree._Element, seller: bool) -> Party | None:
    base = "cac:AccountingSupplierParty/cac:Party" if seller else "cac:AccountingCustomerParty/cac:Party"
    if not _nodes(root, base):
        return None
    return Party(
        registration_name=_text(root, f"{base}/cac:PartyLegalEntity/cbc:RegistrationName"),
        vat_number=_text(root, f"{base}/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID"),
        party_id=_text(root, f"{base}/cac:PartyIdentification/cbc:ID"),
        scheme_id=_scheme_id(root, base),
        street=_text(root, f"{base}/cac:PostalAddress/cbc:StreetName"),
        building_number=_text(root, f"{base}/cac:PostalAddress/cbc:BuildingNumber"),
        district=_text(root, f"{base}/cac:PostalAddress/cbc:CitySubdivisionName"),
        city=_text(root, f"{base}/cac:PostalAddress/cbc:CityName"),
        postal_code=_text(root, f"{base}/cac:PostalAddress/cbc:PostalZone"),
        country_code=_text(root, f"{base}/cac:PostalAddress/cac:Country/cbc:IdentificationCode"),
    )


def _scheme_id(root: etree._Element, base: str) -> str | None:
    el = _one(root, f"{base}/cac:PartyIdentification/cbc:ID")
    if el is None:
        return None
    return (el.get("schemeID") or "").strip() or None


def _build(root: etree._Element, mode: str, transaction_code: str, has_signature: bool) -> Invoice:
    lines = []
    for index, line in enumerate(root.findall("cac:InvoiceLine", namespaces=NS), start=1):
        qty_el = _one(line, "cbc:InvoicedQuantity")
        lines.append(
            Line(
                index=index,
                name=_text(line, "cac:Item/cbc:Name"),
                quantity=_text(line, "cbc:InvoicedQuantity"),
                unit_code=(qty_el.get("unitCode") if qty_el is not None else None),
                unit_price=_amount(line, _field("line_unit_price"), line_relative=True),
                line_extension=_amount(line, _field("line_extension"), line_relative=True),
                vat_amount=_amount(line, _field("line_vat_amount"), line_relative=True),
                amount_incl_vat=_amount(line, _field("line_amount_incl_vat"), line_relative=True),
                vat_percent=_text(line, "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent"),
                vat_category=_text(line, "cac:Item/cac:ClassifiedTaxCategory/cbc:ID"),
            )
        )

    allowances = []
    for ac in root.findall("cac:AllowanceCharge", namespaces=NS):
        amount_el = _one(ac, "cbc:Amount")
        if amount_el is None or amount_el.text is None:
            continue
        allowances.append(
            DocumentAllowance(
                is_charge=(ac.findtext("cbc:ChargeIndicator", namespaces=NS) or "").strip().lower() == "true",
                amount=Amount(" ".join(amount_el.text.split()), (amount_el.get("currencyID") or "").strip() or None),
                reason=ac.findtext("cbc:AllowanceChargeReason", namespaces=NS),
            )
        )

    return Invoice(
        invoice_id=_text(root, "cbc:ID"),
        uuid=_text(root, "cbc:UUID"),
        issue_date=_text(root, "cbc:IssueDate"),
        issue_time=_text(root, "cbc:IssueTime"),
        type_code=(_one(root, "cbc:InvoiceTypeCode").text or "").strip(),
        transaction_code=transaction_code,
        mode=mode,
        currency=(_text(root, "cbc:DocumentCurrencyCode") or "").strip(),
        tax_currency=(_text(root, "cbc:TaxCurrencyCode") or "").strip(),
        seller=_party(root, seller=True),
        buyer=_party(root, seller=False),
        lines=tuple(lines),
        document_allowances=tuple(allowances),
        totals=Totals(
            tax_exclusive=_amount(root, _field("tax_exclusive")),
            tax_inclusive=_amount(root, _field("tax_inclusive")),
            vat_total=_amount(root, _field("vat_total")),
            vat_total_tax_currency=_amount(root, _field("vat_total_tax_currency")),
            line_extension_total=_amount(root, _field("line_extension_total")),
            allowance_total=_amount(root, _field("allowance_total")),
            charge_total=_amount(root, _field("charge_total")),
            prepaid=_amount(root, _field("prepaid")),
            rounding=_amount(root, _field("rounding")),
            payable=_amount(root, _field("payable")),
        ),
        qr_base64=_text(root, "cac:AdditionalDocumentReference[cbc:ID='QR']/cac:Attachment/cbc:EmbeddedDocumentBinaryObject"),
        has_signature=has_signature,
        exemption_reason=_first_text(root, "cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReason"),
        supply_date=_text(root, "cac:Delivery/cbc:ActualDeliveryDate"),
        supply_end_date=_text(root, "cac:Delivery/cbc:LatestDeliveryDate"),
        billing_reference=_text(root, "cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID"),
        note_reasons=tuple(root.xpath("cac:PaymentMeans/cbc:InstructionNote/text()", namespaces=NS)),
    )


_FIELDS_BY_KEY = {f.key: f for f in FIELDS}


def _field(key: str) -> Field:
    return _FIELDS_BY_KEY[key]
