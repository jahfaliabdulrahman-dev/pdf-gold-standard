"""ZATCA UBL 2.1 invoice XML -> `Invoice`. No drawing here: stage A is the contract and the refusals.

FOUR THINGS THIS MODULE REFUSES TO DO, each because a measurement or a review said so:

1. It does not convert a number. The official samples carry `"00.00"`, `"2000"` beside `"2000.00"`,
   and `"2.000000"`; every numeric round trip destroys one of them, and the printing gate compares the
   extracted text to the XML string. The only normalisation is the `whiteSpace` facet `xsd:decimal`
   defines for itself — applied with an XML-whitespace regex, not `str.split()`, because `str.split()`
   also eats U+00A0 and would silently rewrite `"1\u00a0000.00"`.

2. It does not trust the byte sequence to detect a DTD. Measured: a UTF-16 or UTF-32 document carrying
   `<!DOCTYPE … [<!ENTITY …>]>` parses while an ASCII scan for `b"<!DOCTYPE"` finds nothing. The parser
   is the authority, so the check reads `docinfo` after parsing — with `resolve_entities=False` and
   `load_dtd=False`, so an entity is never expanded into a value and no network is used.

3. It does not read `cac:TaxTotal/cbc:TaxAmount` as "the VAT total". That path matches TWO nodes in ALL
   nineteen official samples; on the USD invoice the first is 1068.75 SAR and the one carrying
   `TaxSubtotal` is 285 USD — the document's TAX total (its tax-inclusive total is 2185 USD).
   BR-KSA-EN16931-08/09 separate them by the presence of `TaxSubtotal`.

4. It does not read a field through a private copy of its path. EVERY value comes from
   `fields.FIELDS[key].xpath`. A second copy is a second truth: correcting the table would otherwise
   change what is validated and not what is read, with every gate green. `test_invoice_parse.py`
   proves this by mutating the table in memory and watching the read move.

REJECTION ORDER is part of the contract: unsafe -> identity -> scope -> cleared -> complete. The two
elements that IDENTIFY the document (InvoiceTypeCode and its @name) are checked for presence and
shape before the scope check, because a document without them cannot be classified at all; a missing
one is `FIELD_MISSING`, never `TYPE_UNSUPPORTED_V1`.
"""
from __future__ import annotations

import re

from lxml import etree

from .errors import InvoiceRejected, RejectionCode
from .fields import (
    BR_KSA_63_GROUP,
    FIELDS,
    LEXICAL_PATTERNS,
    LEXICAL_TYPE,
    LINE_FIELDS,
    SIMPLIFIED,
    STANDARD,
    STANDARD_PROFILES,
    Field,
    profile as profile_of,
)
from .model import Amount, DocumentAllowance, Invoice, Kind, Line, Party, Totals

NS = {
    "ubl": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
}

UBL_INVOICE_ROOT = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"

#: `BT-3` -> what the document IS. The KSA subset is fixed by BR-KSA-05 (UN/CEFACT 1001, D.16B):
#: 388 tax invoice, 381 credit note, 383 debit note, and 386 prepayment invoice (Implementation Standard
#: v1.2 §11.2.1; §9.5: «An invoice representing the prepayment must use the invoice type code as '386'»).
#: `389` (self-billed invoice in the UN list) is NOT in the KSA subset: the authority represents
#: self-billing as 388 with KSA-2 position 7 (`B`) = 1 — the official `Self-billing invoice.xml` sample
#: carries `name="0100001"`. A 386 is an INVOICE for this package: same layout, same field obligations.
KIND_BY_TYPE_CODE: dict[str, Kind] = {"388": "invoice", "386": "invoice", "381": "credit", "383": "debit"}

#: KSA-2 = NNPNESB: NN is the subtype (01 tax / 02 simplified), then five four-valued flags.
TRANSACTION_CODE = re.compile(r"^0[12][01]{5}$")

#: The assignment's literal presence condition (`ext:UBLExtensions//ds:Signature`). The stricter
#: BR-KSA-28/29/30 envelope refused a document that satisfies the specified condition, so the
#: specified one is used and the certificate records that this check is presence-only.
SIGNATURE_XPATH = "ext:UBLExtensions//ds:Signature"
QR_XPATH = "cac:AdditionalDocumentReference[cbc:ID='QR']"

#: Only the four characters XML Schema calls whitespace. `str.split()` is wider than the schema.
XML_WS = re.compile(r"[ \t\r\n]+")

#: xsd:boolean lexical space: true|1 and false|0.
TRUE_LEXICAL = frozenset({"true", "1"})

_FIELDS_BY_KEY = {f.key: f for f in FIELDS}


def _field(key: str) -> Field:
    return _FIELDS_BY_KEY[key]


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

    # ---- identity: what this document IS, before what it is worth ----------------------------
    type_el = _one(root, _field("type_code").xpath)
    type_text = ((type_el.text or "").strip() if type_el is not None else "")
    if not type_text:
        raise InvoiceRejected(
            RejectionCode.FIELD_MISSING,
            "cbc:InvoiceTypeCode is absent or empty, so the document cannot be classified",
            (_field("type_code").xpath,),
        )
    transaction_code = (type_el.get("name") or "").strip() if type_el is not None else ""
    if not transaction_code:
        raise InvoiceRejected(
            RejectionCode.FIELD_MISSING,
            "cbc:InvoiceTypeCode/@name is absent; the transaction code (KSA-2) selects the mode",
            (_field("transaction_code").xpath,),
        )
    if not TRANSACTION_CODE.match(transaction_code):
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL,
            f"the transaction code {transaction_code!r} is not NNPNESB (BR-KSA-06)",
            (_field("transaction_code").xpath,),
        )

    # ---- scope ------------------------------------------------------------------------------
    kind = KIND_BY_TYPE_CODE.get(type_text)
    if kind is None:
        raise InvoiceRejected(
            RejectionCode.TYPE_UNSUPPORTED_V1,
            f"InvoiceTypeCode {type_text!r} is outside this build: 388 (tax invoice), 386 (prepayment"
            " invoice), 381 (credit note) and 383 (debit note) render here. 389 is not in the KSA"
            " subset (BR-KSA-05: 388/383/381/386); a self-billed invoice is 388 with KSA-2 position 7"
            " = 1, and a summary invoice is 388 with position 6 = 1.",
            (_field("type_code").xpath,),
        )

    mode = STANDARD if transaction_code.startswith("01") else SIMPLIFIED
    document_profile = profile_of(kind, mode)

    has_signature = bool(root.xpath(SIGNATURE_XPATH, namespaces=NS))
    has_qr = bool(root.xpath(QR_XPATH, namespaces=NS))
    missing = _clearing_missing(has_signature, has_qr)
    if missing:
        # A simplified invoice needs BOTH as much as a standard one: a printed simplified invoice
        # without a QR is worthless to the buyer, and BR-KSA-60 requires the stamp. Its own code, so
        # that relabelling a standard invoice `01` -> `02` cannot walk past the clearing check.
        code = (
            RejectionCode.STANDARD_NOT_CLEARED if mode == STANDARD else RejectionCode.SIMPLIFIED_NOT_SIGNED
        )
        raise InvoiceRejected(
            code,
            f"a {mode} {kind} must carry the clearing structure: the UBL signature and the QR reference."
            " This checks that the structure EXISTS; whether the stamp is cryptographically valid is the"
            " authority SDK's test (F-G10), not ours.",
            tuple(missing),
        )

    missing = _missing(root, document_profile)
    if missing:
        raise InvoiceRejected(
            RejectionCode.FIELD_MISSING,
            f"{len(missing)} field(s) that the {mode} {kind} template needs are absent, empty, or ambiguous",
            tuple(missing),
        )

    # LAST, because it accuses a VALUE rather than a missing field: every value this template prints
    # is checked against its UBL type before anything is drawn. The full schema is NOT validated —
    # that is the authority SDK's job (F-G10) — so `PayableAmount="abc"` stops here instead of
    # reaching the paper.
    bad = _lexical_problems(root, document_profile)
    if bad:
        raise InvoiceRejected(
            RejectionCode.XML_NOT_UBL,
            f"{len(bad)} printed value(s) are not lexically valid for their UBL type",
            tuple(xpath for xpath, _value, _type in bad),
        )

    # NO LINE-COUNT REFUSAL. F3b lifted the one-page cap: the paper no longer decides what the model may
    # carry. `TOO_LONG_V1` stays in the enum because the code set is a closed contract — a caller still
    # switches on it — but no path raises it. A ceiling of any number would be an unmeasured limit; the
    # runaway guards are the renderer's own timeout and the process's memory, both already in the path.

    return _build(root, kind, mode, transaction_code, has_signature)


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


def _has_value(node: etree._Element, xpath: str) -> bool:
    """An element that exists but carries no text is MISSING, not empty.

    BR-KSA-F-03 forbids empty elements outright. `_nodes()` alone answers «is it there?» — and
    `<cbc:ID></cbc:ID>` is there, so presence alone accepted a document whose invoice number would
    print as nothing. The BR-KSA-63 group and the QR attachment are checked with this too: the corpus
    control that DELETES a member never exercised the emptied one.
    """
    for el in _nodes(node, xpath):
        if isinstance(el, str):            # an attribute path returns the value, not a node
            if el.strip():
                return True
            continue
        if el.text is not None and el.text.strip():
            return True
    return False


def _has_empty(node: etree._Element, xpath: str) -> bool:
    """True when SOME instance of the path exists with no text.

    `_has_value` answers "is at least one instance populated", which is the right question for a
    repeating path — but not the whole of BR-KSA-F-03: an empty element beside a populated one is still
    an empty element, and `BT-25` is `1..n` precisely so a note can name two invoices. Ignoring a blank
    reference quietly rewrites what the issuer wrote, so a required repeating field with a blank
    instance is refused exactly like an absent one.
    """
    for el in _nodes(node, xpath):
        if isinstance(el, str):
            continue                      # an attribute path is a value, never an empty element
        if el.text is None or not el.text.strip():
            return True
    return False


def _missing(root: etree._Element, document_profile: str) -> list[str]:
    """Every absent required field, in one pass: header fields, then each line by index."""
    out: list[str] = []

    lines = root.findall("cac:InvoiceLine", namespaces=NS)
    if not lines:
        # UBL 2.1 makes cac:InvoiceLine minOccurs=1. Without this line, every required LINE field is
        # vacuous and an empty tax invoice passes the contract.
        out.append("cac:InvoiceLine")

    for f in FIELDS:
        if f.line_level or document_profile not in f.required:
            continue
        if not _has_value(root, f.xpath) or _has_empty(root, f.xpath):
            out.append(f.xpath)
        elif f.currency_attr and not _attr_present(root, f.xpath, f.currency_attr):
            out.append(f"{f.xpath}/@{f.currency_attr}")

    for index, line in enumerate(lines, start=1):
        for f in LINE_FIELDS:
            if document_profile not in f.required:
                continue
            rel = _line_path(f)
            if not _has_value(line, rel):
                out.append(f"cac:InvoiceLine[{index}]/{rel}")
            elif f.currency_attr and not _attr_present(line, rel, f.currency_attr):
                out.append(f"cac:InvoiceLine[{index}]/{rel}/@{f.currency_attr}")

    out.extend(_br_ksa_63(root, document_profile))
    out.extend(_qr_attachment(root))
    return out


def _clearing_missing(has_signature: bool, has_qr: bool) -> list[str]:
    """The clearing structure an invoice must carry, by XPath. A function so a gate can be tested by
    disabling exactly this decision and watching the refusal disappear."""
    missing = []
    if not has_signature:
        missing.append(SIGNATURE_XPATH)
    if not has_qr:
        missing.append(QR_XPATH)
    return missing


def _lexical_problems(root: etree._Element, document_profile: str) -> list[tuple[str, str, str]]:
    """(xpath, value, expected type) for every PRINTED value whose lexical form is not its UBL type.

    Range, not shape only: the pattern for `xsd:date` accepts `2026-13-01`, so the calendar decides.
    """
    out: list[tuple[str, str, str]] = []

    def inspect(node: etree._Element, key: str, path: str) -> None:
        expected = LEXICAL_TYPE.get(key)
        if expected is None:
            return
        el = _one(node, path)
        if el is None or el.text is None:
            return
        value = " ".join(el.text.split())
        if not value:
            return
        if not LEXICAL_PATTERNS[expected].match(value) or not _in_range(expected, value):
            out.append((path, value, expected))

    for f in FIELDS:
        if f.line_level or document_profile not in f.printed:
            continue
        inspect(root, f.key, f.xpath)
    for index, line in enumerate(root.findall("cac:InvoiceLine", namespaces=NS), start=1):
        for f in LINE_FIELDS:
            if document_profile not in f.printed:
                continue
            inspect(line, f.key, _line_path(f))
    return out


def _in_range(kind: str, value: str) -> bool:
    """`xsd:date` and `xsd:time` carry a calendar/clock range the pattern cannot express."""
    if kind == "date":
        try:
            int(value[0:4]), int(value[5:7]), int(value[8:10])
        except (ValueError, IndexError):
            return False
        import datetime

        try:
            datetime.date(int(value[0:4]), int(value[5:7]), int(value[8:10]))
        except ValueError:
            return False
        return True
    if kind == "time":
        text = value.rstrip("Z")
        if "+" in text[2:]:
            text = text[: text.index("+", 2)]
        elif "-" in text[2:]:
            text = text[: text.index("-", 2)]
        hours, minutes, seconds = (text.split(".")[0].split(":") + ["0", "0"])[:3]
        try:
            return int(hours) < 24 and int(minutes) < 60 and float(seconds) < 60
        except ValueError:
            return False
    return True


def _br_ksa_63(root: etree._Element, document_profile: str) -> list[str]:
    """BR-KSA-63: a Saudi buyer address is mandatory as a GROUP, not field by field.

    Demanding these six unconditionally would refuse every export invoice; demanding none of them
    accepts a standard invoice to a Saudi buyer with no district. The condition is the rule.
    """
    if document_profile not in STANDARD_PROFILES:
        return []
    country = _text(root, _field("buyer_country").xpath)
    if (country or "").strip().upper() != "SA":
        return []
    return [f.xpath for key in BR_KSA_63_GROUP if not _has_value(root, (f := _field(key)).xpath)]


def _qr_attachment(root: etree._Element) -> list[str]:
    """The Data Dictionary cell carries a SECOND condition beside `cbc:ID = QR`:
    `@mimeCode = text/plain`. Only the first was implemented while the field note claimed both."""
    el = _one(root, _field("qr").xpath)
    if el is None:
        return []
    if (el.get("mimeCode") or "").strip() != "text/plain":
        return [f"{_field('qr').xpath}/@mimeCode"]
    return []


# ---------------------------------------------------------------------------------------------
# reading


def _line_path(field: Field) -> str:
    """A line field's XPath relative to its own `cac:InvoiceLine`, not to the invoice root.

    The table stores ONE canonical path per field, rooted at the invoice, because that is how a
    reviewer diffs it against the Data Dictionary. Removing the prefix here, once, is what keeps the
    table the only copy.
    """
    prefix = "cac:InvoiceLine/"
    if not field.xpath.startswith(prefix):
        raise AssertionError(f"line field {field.key} is not rooted at cac:InvoiceLine: {field.xpath}")
    return field.xpath[len(prefix):]


def _nodes(node: etree._Element, xpath: str) -> list:
    return node.xpath(xpath, namespaces=NS)


def _one(node: etree._Element, xpath: str) -> etree._Element | None:
    got = _nodes(node, xpath)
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


def _amount(node: etree._Element, key: str, line_relative: bool = False) -> Amount | None:
    """A monetary value, collapsed exactly as `xsd:decimal` defines its own whiteSpace facet."""
    field = _field(key)
    path = _line_path(field) if line_relative else field.xpath
    el = _one(node, path)
    if el is None or el.text is None:
        return None
    value = XML_WS.sub(" ", el.text).strip(" ")
    if not value:
        return None
    currency = None
    if field.currency_attr:
        currency = (el.get(field.currency_attr) or "").strip() or None
    return Amount(value=value, currency=currency)


def _first_text(root: etree._Element, key: str) -> str | None:
    """For a path the table declares singular but the XML may repeat (one reason per breakdown)."""
    for el in _nodes(root, _field(key).xpath):
        if not isinstance(el, str) and el.text and el.text.strip():
            return el.text
    return None


def _texts(root: etree._Element, key: str) -> tuple[str, ...]:
    """EVERY non-empty value of a repeating field, in document order — `BT-25` is `1..n`.

    `_nodes` returns `lxml` elements for an element path and `str` only for an attribute one, so the old
    expression `tuple(el for el in _nodes(...) if isinstance(el, str))` returned `()` on every document:
    `note_reasons` was empty for everybody, including the four official notes that carry a reason. The
    element test is `not isinstance(el, str)` — the same idiom `_first_text` uses, so the two readers of
    a repeating path cannot disagree about what an element is.

    A blank instance never reaches this function on a REQUIRED field: `_has_empty` refuses the document
    first, so `()` here means "no instance at all" and not "some instances were empty". The skip below is
    for the optional fields, where a blank instance is simply no value.
    """
    out: list[str] = []
    for el in _nodes(root, _field(key).xpath):
        if isinstance(el, str):
            if el.strip():
                out.append(el)
            continue
        if el.text is not None and el.text.strip():
            out.append(el.text)
    return tuple(out)


_PARTY_SUFFIX = {
    "registration_name": "name",
    "vat_number": "vat",
    "party_id": "id",
    "street": "street",
    "building_number": "building",
    "district": "district",
    "city": "city",
    "postal_code": "postal",
    "country_code": "country",
}


def _party(root: etree._Element, role: str) -> Party | None:
    keys = {out: f"{role}_{suffix}" for out, suffix in _PARTY_SUFFIX.items()}
    present = any(_nodes(root, _field(k).xpath) for k in keys.values())
    if not present:
        return None
    values = {out: _text(root, _field(k).xpath) for out, k in keys.items()}
    return Party(scheme_id=_scheme_id(root, keys["party_id"]), **values)


def _scheme_id(root: etree._Element, key: str) -> str | None:
    el = _one(root, _field(key).xpath)
    if el is None:
        return None
    return (el.get("schemeID") or "").strip() or None


def _required_party(root: etree._Element, role: str) -> Party:
    party = _party(root, role)
    assert party is not None, f"{role} passed _missing but reads as None"
    return party


def _required_text(root: etree._Element, key: str) -> str:
    """A text value that `_missing` has already proved present. The assert is for the type checker
    and for the next reader: reaching it with None means `_missing` and the reader disagree."""
    value = _text(root, _field(key).xpath)
    assert value is not None, f"{key} passed _missing but reads as None"
    return value


def _build(root: etree._Element, kind: Kind, mode: str, transaction_code: str,
           has_signature: bool) -> Invoice:
    lines = []
    for index, line in enumerate(root.findall("cac:InvoiceLine", namespaces=NS), start=1):
        qty_el = _one(line, _line_path(_field("line_quantity")))
        lines.append(
            Line(
                index=index,
                name=_text(line, _line_path(_field("line_name"))),
                quantity=_text(line, _line_path(_field("line_quantity"))),
                unit_code=(qty_el.get("unitCode") if qty_el is not None else None),
                unit_price=_amount(line, "line_unit_price", line_relative=True),
                line_extension=_amount(line, "line_extension", line_relative=True),
                vat_amount=_amount(line, "line_vat_amount", line_relative=True),
                amount_incl_vat=_amount(line, "line_amount_incl_vat", line_relative=True),
                vat_percent=_text(line, _line_path(_field("line_vat_percent"))),
                vat_category=_text(line, _line_path(_field("line_vat_category"))),
            )
        )

    allowances = []
    for ac in root.findall("cac:AllowanceCharge", namespaces=NS):
        amount_el = _one(ac, "cbc:Amount")
        if amount_el is None or amount_el.text is None:
            continue
        allowances.append(
            DocumentAllowance(
                charge_indicator=ac.findtext("cbc:ChargeIndicator", namespaces=NS),
                amount=Amount(
                    XML_WS.sub(" ", amount_el.text).strip(" "),
                    (amount_el.get("currencyID") or "").strip() or None,
                ),
                reason=ac.findtext("cbc:AllowanceChargeReason", namespaces=NS),
            )
        )

    references = _texts(root, "billing_reference")
    return Invoice(
        invoice_id=_required_text(root, "invoice_id"),
        uuid=_text(root, _field("uuid").xpath),
        issue_date=_required_text(root, "issue_date"),
        issue_time=_required_text(root, "issue_time"),
        type_code=type_text_of(root),
        kind=kind,
        transaction_code=transaction_code,
        mode=mode,
        currency=(_text(root, _field("currency").xpath) or "").strip(),
        tax_currency=(_text(root, _field("tax_currency").xpath) or "").strip(),
        seller=_required_party(root, "seller"),
        buyer=_party(root, "buyer"),
        lines=tuple(lines),
        document_allowances=tuple(allowances),
        totals=Totals(
            tax_exclusive=_amount(root, "tax_exclusive"),
            tax_inclusive=_amount(root, "tax_inclusive"),
            vat_total=_amount(root, "vat_total"),
            vat_total_tax_currency=_amount(root, "vat_total_tax_currency"),
            line_extension_total=_amount(root, "line_extension_total"),
            allowance_total=_amount(root, "allowance_total"),
            charge_total=_amount(root, "charge_total"),
            prepaid=_amount(root, "prepaid"),
            rounding=_amount(root, "rounding"),
            payable=_amount(root, "payable"),
        ),
        qr_base64=_text(root, _field("qr").xpath),
        has_signature=has_signature,
        exemption_reason=_first_text(root, "exemption_reason"),
        supply_date=_text(root, _field("supply_date").xpath),
        supply_end_date=_text(root, _field("supply_end_date").xpath),
        # BR-KSA-56 makes BT-25 `1..n`: EVERY reference is kept, and the single-value field is the first
        # one, because a caller that expects one reference must not be handed a tuple by surprise.
        billing_reference=references[0] if references else None,
        billing_references=references,
        note_reasons=_texts(root, "note_reason"),
    )


def type_text_of(root: etree._Element) -> str:
    el = _one(root, _field("type_code").xpath)
    return ((el.text or "").strip() if el is not None else "")
