"""The field table: what the paper invoice must carry, and where each value lives in the XML.

THE SOURCE IS THE AUTHORITY'S OWN TABLE, not this file's taste. Every row below carries the Data
Dictionary row number it came from and the `H` cell VERBATIM, so a reviewer can open the workbook and
diff the two without trusting me.

Two independent axes, and both are needed:

  * `required` — PROFILES where the field's ABSENCE is a rejection (`FIELD_MISSING`). Derived by
    intersecting two Data Dictionary columns: the human-readable visibility (`V` for a standard
    document, `W` for a simplified one) AND the per-document-type XML status (`O`/`P`/`Q`/`R`/`S`/`T`,
    one column per profile). One column is not enough: `BT-25` is `V = Required` but `O = NA` for an
    invoice (it belongs to credit/debit notes) — the single-column reading would have demanded a
    billing reference on every invoice and refused all nineteen official samples.

  * `printed` — PROFILES where the field appears on the paper. Same `V`/`W` column, but a conditional
    value (`Required, if populated`) means "print it when it is there", never "refuse without it".

A PROFILE is one `(kind, mode)` pair — `invoice`/`credit`/`debit` × `standard`/`simplified` — and the
six exist because the workbook has six status columns, not because the template has six layouts. The
notes differ from the invoice in exactly two rows (`BT-25` and `KSA-10`), and that difference is READ
from column `P/Q/S/T` rather than written as a condition in the parser.

THE VISIBILITY COLUMN HAS SEVEN DISTINCT VALUES, measured — `Required`, `Required with a statement
saying “inclusive of VAT”`, `Required, if populated`, `Required, if advanced payment (BT-113) or
rounding amount (BT-114) is populated`, `Not Required`, `Not required`, and two title instructions.
Matching the literal string `Required` therefore drops `KSA-12` from the simplified set while keeping
its currency attribute — a requirement with no element. The classifier below is an explicit closed
enum over those seven, and an unknown value stops the build rather than being guessed.

SCHEMA VERSION: the Data Dictionary is `20230519` (19 May 2023). The ZATCA specifications page was
last updated 2026-01-12 and still links only this file, so it is PROBABLY the current one — recorded
as probable, not established, with the check date.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

STANDARD = "standard"
SIMPLIFIED = "simplified"

#: The document's KIND: what it IS, as opposed to how it is laid out. `BT-3` selects it.
INVOICE = "invoice"
CREDIT = "credit"
DEBIT = "debit"
#: The workbook's own column order (O, P, Q, R, S, T): invoice, debit note, credit note. `PROFILES`
#: inherits it, so a printed table reads in the order a reviewer finds in the source.
KINDS = (INVOICE, DEBIT, CREDIT)
MODES = (STANDARD, SIMPLIFIED)

#: A PROFILE is one `(kind, mode)` pair — the unit the Data Dictionary's status columns describe.
#: Six of them, and every one is a column in the workbook (see `STATUS_COLUMN`).
#:
#: F1 carried two (`standard`, `simplified`) because `BT-3` was pinned at 388. That was not a different
#: rule, it was the same rule with four columns unread: a note's obligation differs from an invoice's in
#: EXACTLY the two fields `O`/`R` mark `NA` and `P,Q,S,T` mark `M` (`BT-25`, `KSA-10`). Reading the six
#: columns keeps ONE derivation for all six profiles instead of a special case beside the table.
PROFILES = tuple(f"{kind}-{mode}" for mode in MODES for kind in KINDS)

#: The workbook column that governs each profile. The pin is keyed by these letters, so this map is the
#: only place the two names meet — a fifth profile, or a column renamed, fails here instead of in silence.
STATUS_COLUMN = {
    f"{INVOICE}-{STANDARD}": "O",
    f"{DEBIT}-{STANDARD}": "P",
    f"{CREDIT}-{STANDARD}": "Q",
    f"{INVOICE}-{SIMPLIFIED}": "R",
    f"{DEBIT}-{SIMPLIFIED}": "S",
    f"{CREDIT}-{SIMPLIFIED}": "T",
}

#: `V` is the visibility column for a standard document and `W` for a simplified one, in every kind.
VISIBILITY_COLUMN = {f"{kind}-{STANDARD}": "V" for kind in KINDS} | {
    f"{kind}-{SIMPLIFIED}": "W" for kind in KINDS
}


def profile(kind: str, mode: str) -> str:
    """The profile a document belongs to. One function, so a typo cannot invent a seventh."""
    value = f"{kind}-{mode}"
    if value not in PROFILES:
        raise ValueError(f"{kind!r}/{mode!r} is not one of the six document profiles")
    return value


#: The kinds that carry a billing reference and a reason. ONE tuple: the presentation (`format.is_note`),
#: the profile sets below and the tests read it, instead of three copies of ("credit", "debit").
NOTE_KINDS = (CREDIT, DEBIT)

ALL = frozenset(PROFILES)
NONE: frozenset[str] = frozenset()
INVOICES = frozenset(p for p in PROFILES if p.startswith(f"{INVOICE}-"))
NOTES = frozenset(p for p in PROFILES if p.split("-")[0] in NOTE_KINDS)
STANDARD_PROFILES = frozenset(p for p in PROFILES if p.endswith(f"-{STANDARD}"))
SIMPLIFIED_PROFILES = frozenset(p for p in PROFILES if p.endswith(f"-{SIMPLIFIED}"))

#: Provenance of the table. `PROBABLY_LATEST` is a claim about a page, so it carries its check date.
SOURCE_NAME = "ZATCA Electronic Invoice Data Dictionary, 19 May 2023"
SOURCE_URL = (
    "https://zatca.gov.sa/ar/E-Invoicing/SystemsDevelopers/Documents/"
    "20230519_EInvoice_Data_Dictionary%20vF.xlsx"
)
SOURCE_SHA256 = "61148ff46d174e5b1f04471418c2c209192de668198b7ae1de781f7032e9f038"
SOURCE_ROWS = 150
SOURCE_CHECKED_ON = "2026-12-06"
SOURCE_PROBABLY_LATEST = True
SPEC_PAGE = "https://zatca.gov.sa/en/E-Invoicing/SystemsDevelopers/Pages/E-Invoice-specifications.aspx"

#: The standards document the business rules are quoted from (the XPaths come from the table above).
RULEBOOK_NAME = "Electronic Invoice XML Implementation Standard, v1.2 (2023-05-19)"
RULEBOOK_URL = (
    "https://zatca.gov.sa/ar/E-Invoicing/SystemsDevelopers/Documents/"
    "20230519_ZATCA_Electronic_Invoice_XML_Implementation_Standard_%20vF.pdf"
)
RULEBOOK_SHA256 = "5aa15ff95efb98d3696083c309470d116d7e93ea7e134cca63f9680bc112685e"


class Visibility(str, Enum):
    """The seven values `V` and `W` actually hold. Closed on purpose."""

    REQUIRED = "Required"
    REQUIRED_WITH_STATEMENT = 'Required with a statement saying “inclusive of VAT”'
    REQUIRED_IF_POPULATED = "Required, if populated"
    REQUIRED_IF_PREPAID_OR_ROUNDING = (
        "Required, if advanced payment (BT-113) or rounding amount (BT-114) is populated"
    )
    NOT_REQUIRED = "Not Required"
    NOT_REQUIRED_LOWER = "Not required"
    TITLE_ONLY = "Not Required\n(The invoice type -not the code- will be printed in the title)"


#: Visibility values that mean "this is on the paper by obligation".
_REQUIRED_VALUES = frozenset({Visibility.REQUIRED, Visibility.REQUIRED_WITH_STATEMENT})
#: Visibility values that mean "on the paper only when the XML carries it".
_CONDITIONAL_VALUES = frozenset(
    {Visibility.REQUIRED_IF_POPULATED, Visibility.REQUIRED_IF_PREPAID_OR_ROUNDING}
)
_ABSENT_VALUES = frozenset(
    {Visibility.NOT_REQUIRED, Visibility.NOT_REQUIRED_LOWER, Visibility.TITLE_ONLY}
)


def classify_visibility(value: str | None, where: str) -> str:
    """`absent` | `conditional` | `required`. An unknown value is a build failure, not a guess.

    The cells are prose, not an enum: measured on the workbook, `Required` appears bare, with a
    required statement («Required with a statement saying “inclusive of VAT”»), with a condition
    («Required, if populated», «Required, if advanced payment…»), and the negative side appears as
    `Not Required`, `Not required`, and twice as `Not Required` plus an instruction in parentheses —
    one of which is where the self-billed title rule lives. So the classification normalises the
    HEAD of the cell and refuses anything outside the closed vocabulary; it never guesses from a
    substring such as "Required, if …" which would silently make a conditional field mandatory.
    """
    if value is None:
        return "absent"
    # Prefix matching on the whole cell, normalised to single spaces: the vocabulary is four heads,
    # and a cell that starts with none of them stops the build. Order matters — «Required, if …»
    # must not be read as the bare «Required».
    low = " ".join(value.split()).lower()
    if low.startswith("required with a statement"):
        return "required"
    if low.startswith("required, if") or low.startswith("required if"):
        return "conditional"
    if low.startswith("required"):
        return "required"
    if low.startswith("not required"):
        return "absent"
    raise AssertionError(f"unknown visibility {value!r} at {where} — extend the classifier, do not guess")


@dataclass(frozen=True)
class Field:
    key: str
    terms: tuple[str, ...]
    dd_row: int
    dd_h_verbatim: str
    xpath: str                    # relative to /ubl:Invoice
    required: frozenset[str]
    printed: frozenset[str]
    currency_attr: str | None = None
    line_level: bool = False
    note: str = ""


#: Corrections applied to the `H` cell before it becomes an XPath. Each one is a measured defect in
#: the source, not a preference: the verbatim text is kept beside it so the correction is visible.
#: Without this list the whole parser refuses every invoice, because `@curencyID` matches nothing.
#:
#: (row, verbatim fragment, corrected, why, the field keys it applies to). An empty key tuple means the
#: row is not used by this table — it is kept so the reader sees the defect without believing a field
#: depends on it. `test_invoice_field_table.py` asserts every named key exists.
ERRATA: tuple[tuple[int, str, str, str, tuple[str, ...]], ...] = (
    (17, "cac:AdditionalDocumentReferene", "cac:AdditionalDocumentReference", "typo in the shipped cell", ()),
    (109, "@ unitCode", "@unitCode", "stray space after @; the field reads r108", ()),
    (131, "@curencyID", "@currencyID", "typo in the shipped cell; the amount field reads its attribute directly",
     ("line_amount_incl_vat",)),
    (141, "@ currencyID", "@currencyID", "stray space after @; the field reads r140", ()),
    (151, "@ currencyID", "@currencyID", "stray space after @", ()),
    (153, "@ currencyID", "@currencyID", "stray space after @", ()),
    (21, "where attribute schemeID is according to the description", "", "descriptive clause, not a path",
     ("seller_id",)),
    (19, "where", "", "the predicate is carried in the XPath instead", ("qr",)),
    (31, "cac:TaxScheme = VAT", "cac:TaxScheme/cbc:ID = VAT", "the cell names the aggregate, the value is cbc:ID",
     ("seller_vat",)),
    (43, "cac:TaxScheme = VAT", "cac:TaxScheme/cbc:ID = VAT", "the cell names the aggregate, the value is cbc:ID",
     ("buyer_vat",)),
)

#: Fields whose XPath is NOT the plain path from column H, with the reason and the sample that proves it.
#: Every entry names a file whose sha256 is frozen in `docs/invoice/dd_pin.json`'s sibling: the SDK
#: sample is the authority here because the `where` clause in the cell says `ID = QR` / `TaxScheme = VAT`
#: and BR-KSA-EN16931-08/09 splits the two `TaxTotal` nodes. Anything not listed here must equal the
#: derived path or the field-table test fails.
DERIVED_XPATHS: dict[str, tuple[str, str]] = {
    "qr": (
        "the cell's own WHERE clause is `cbc:ID = QR`",
        "Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32",
    ),
    "seller_vat": (
        "the cell's WHERE clause is `PartyTaxScheme / TaxScheme = VAT`",
        "Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32",
    ),
    "buyer_vat": (
        "the cell's WHERE clause is `PartyTaxScheme / TaxScheme = VAT`",
        "Standard/Invoice/Standard_Invoice.xml sha256 d5991b80316aa0c4b505311fccb06073980975058cdfc5d4f0af8a6e4d251d32",
    ),
    "vat_total": (
        "the cell is one path for two rows; BR-KSA-EN16931-08 puts the total WITH TaxSubtotal in the"
        " document currency — measured: the naive first match reads 1068.75 SAR where this reads 285 USD",
        "Standard/Invoice/Advance Payment adjustments with foreign currency invoice.xml"
        " sha256 45cb49ce0f4cea4bf41ed54cb96298d6bf8bec26cebc1e7b17a1d5e946d7ec99",
    ),
    "vat_total_tax_currency": (
        "BR-KSA-EN16931-09: the twin WITHOUT TaxSubtotal is the accounting-currency total",
        "Standard/Invoice/Advance Payment adjustments with foreign currency invoice.xml"
        " sha256 45cb49ce0f4cea4bf41ed54cb96298d6bf8bec26cebc1e7b17a1d5e946d7ec99",
    ),
}

_SELLER = "cac:AccountingSupplierParty/cac:Party"
_BUYER = "cac:AccountingCustomerParty/cac:Party"
_LMT = "cac:LegalMonetaryTotal"
_LINE = "cac:InvoiceLine"


def _f(**kw) -> Field:
    kw.setdefault("terms", ())
    kw.setdefault("note", "")
    return Field(**kw)


FIELDS: tuple[Field, ...] = (
    # ---- identity -----------------------------------------------------------------------------
    _f(key="invoice_id", terms=("BT-1",), dd_row=5, dd_h_verbatim="cbc:ID", xpath="cbc:ID",
       required=ALL, printed=ALL),
    _f(key="issue_date", terms=("BT-2",), dd_row=7, dd_h_verbatim="cbc:IssueDate", xpath="cbc:IssueDate",
       required=ALL, printed=ALL),
    _f(key="issue_time", terms=("KSA-25",), dd_row=8, dd_h_verbatim="cbc:IssueTime", xpath="cbc:IssueTime",
       required=ALL, printed=ALL,
       note="BR-KSA-70 makes it mandatory in the XML; the visibility column does not put it on the paper,"
            " but the template prints it (assignment §أ-1 lists وقت الإصدار), so it is both required and"
            " printed. One statement, three places agree: here, the generated table, and the test's override."),
    _f(key="type_code", terms=("BT-3",), dd_row=9, dd_h_verbatim="cbc:InvoiceTypeCode",
       xpath="cbc:InvoiceTypeCode", required=ALL, printed=NONE,
       note="The Data Dictionary forbids printing the code: the TYPE is printed in the title (V and W)."),
    _f(key="transaction_code", terms=("KSA-2",), dd_row=10, dd_h_verbatim="cbc:InvoiceTypeCode / @name",
       xpath="cbc:InvoiceTypeCode/@name", required=ALL, printed=NONE),
    _f(key="currency", terms=("BT-5",), dd_row=12, dd_h_verbatim="cbc:DocumentCurrencyCode",
       xpath="cbc:DocumentCurrencyCode", required=ALL, printed=NONE),
    _f(key="tax_currency", terms=("BT-6",), dd_row=13, dd_h_verbatim="cbc:TaxCurrencyCode",
       xpath="cbc:TaxCurrencyCode", required=ALL, printed=ALL),
    _f(key="uuid", terms=("KSA-1",), dd_row=6, dd_h_verbatim="cbc:UUID", xpath="cbc:UUID",
       required=NONE, printed=NONE,
       note="Its visibility cell is 'Not Required' in both modes; kept because F-G10 reads it."),

    # ---- seller -------------------------------------------------------------------------------
    _f(key="seller_id", terms=("BT-29", "BT-29-1"), dd_row=21,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PartyIdentification / cbc:ID\n\n"
                     "where attribute schemeID is according to the description",
       xpath=f"{_SELLER}/cac:PartyIdentification/cbc:ID", required=STANDARD_PROFILES,
       printed=STANDARD_PROFILES,
       note="BR-KSA-08: one of CRN/MOM/MLS/700/SAG/OTH. Absence is a rejection for a standard invoice only;"
            " a simplified invoice need not name the seller's registration."),
    _f(key="seller_name", terms=("BT-27",), dd_row=32,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PartyLegalEntity / cbc:RegistrationName",
       xpath=f"{_SELLER}/cac:PartyLegalEntity/cbc:RegistrationName", required=ALL, printed=ALL),
    _f(key="seller_vat", terms=("BT-31",), dd_row=31,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PartyTaxScheme / cbc:CompanyID\n\n"
                     "where  cac:AccountingSupplierParty / cac:Party / cac:PartyTaxScheme / cac:TaxScheme = VAT",
       xpath=f"{_SELLER}/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID",
       required=ALL, printed=ALL),
    _f(key="seller_street", terms=("BT-35",), dd_row=22,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cbc:StreetName",
       xpath=f"{_SELLER}/cac:PostalAddress/cbc:StreetName", required=ALL, printed=ALL),
    _f(key="seller_building", terms=("KSA-17",), dd_row=24,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cbc:BuildingNumber",
       xpath=f"{_SELLER}/cac:PostalAddress/cbc:BuildingNumber", required=ALL, printed=ALL),
    _f(key="seller_district", terms=("KSA-3",), dd_row=29,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cbc:CitySubdivisionName",
       xpath=f"{_SELLER}/cac:PostalAddress/cbc:CitySubdivisionName", required=ALL, printed=ALL),
    _f(key="seller_city", terms=("BT-37",), dd_row=26,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cbc:CityName",
       xpath=f"{_SELLER}/cac:PostalAddress/cbc:CityName", required=ALL, printed=ALL),
    _f(key="seller_postal", terms=("BT-38",), dd_row=27,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cbc:PostalZone",
       xpath=f"{_SELLER}/cac:PostalAddress/cbc:PostalZone", required=ALL, printed=ALL),
    _f(key="seller_country", terms=("BT-40",), dd_row=30,
       dd_h_verbatim="cac:AccountingSupplierParty / cac:Party / cac:PostalAddress / cac:Country / cbc:IdentificationCode",
       xpath=f"{_SELLER}/cac:PostalAddress/cac:Country/cbc:IdentificationCode", required=ALL, printed=ALL),

    # ---- buyer (absent on a simplified invoice by design) ---------------------------------------
    _f(key="buyer_id", terms=("BT-46", "BT-46-1"), dd_row=33,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PartyIdentification / cbc:ID\n\n"
                     "where attribute \"schemeID\" is according to the description",
       xpath=f"{_BUYER}/cac:PartyIdentification/cbc:ID", required=NONE, printed=ALL,
       note="Conditional (BR-KSA-14): required only when the buyer is not VAT registered. Read for the"
            " model; the paper does not carry it in either mode."),
    _f(key="buyer_name", terms=("BT-44",), dd_row=44,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party /  cac:PartyLegalEntity / cbc:RegistrationName",
       xpath=f"{_BUYER}/cac:PartyLegalEntity/cbc:RegistrationName", required=STANDARD_PROFILES,
       printed=ALL),
    _f(key="buyer_vat", terms=("BT-48",), dd_row=43,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PartyTaxScheme / cbc:CompanyID\n\n"
                     "where  cac:AccountingCustomerParty / cac:Party / cac:PartyTaxScheme / cac:TaxScheme = VAT",
       xpath=f"{_BUYER}/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID='VAT']/cbc:CompanyID",
       required=NONE, printed=STANDARD_PROFILES,
       note="Conditional in the table (BR-KSA-44: 15 digits when present) and NA for an export invoice."),
    _f(key="buyer_street", terms=("BT-50",), dd_row=34,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress / cbc:StreetName",
       xpath=f"{_BUYER}/cac:PostalAddress/cbc:StreetName", required=STANDARD_PROFILES, printed=STANDARD_PROFILES),
    _f(key="buyer_building", terms=("KSA-18",), dd_row=36,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress / cbc:BuildingNumber",
       xpath=f"{_BUYER}/cac:PostalAddress/cbc:BuildingNumber", required=NONE, printed=STANDARD_PROFILES),
    _f(key="buyer_district", terms=("KSA-4",), dd_row=41,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress / cbc:CitySubdivisionName",
       xpath=f"{_BUYER}/cac:PostalAddress/cbc:CitySubdivisionName", required=NONE, printed=STANDARD_PROFILES),
    _f(key="buyer_city", terms=("BT-52",), dd_row=38,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress / cbc:CityName",
       xpath=f"{_BUYER}/cac:PostalAddress/cbc:CityName", required=STANDARD_PROFILES, printed=STANDARD_PROFILES),
    _f(key="buyer_postal", terms=("BT-53",), dd_row=39,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress / cbc:PostalZone",
       xpath=f"{_BUYER}/cac:PostalAddress/cbc:PostalZone", required=NONE, printed=STANDARD_PROFILES,
       note="Conditional: BR-KSA-63 makes it mandatory when the buyer's country is SA. That rule is"
            " enforced in parse.py as a conditional group, not in this static set."),
    _f(key="buyer_country", terms=("BT-55",), dd_row=42,
       dd_h_verbatim="cac:AccountingCustomerParty / cac:Party / cac:PostalAddress  / cac:Country / cbc:IdentificationCode",
       xpath=f"{_BUYER}/cac:PostalAddress/cac:Country/cbc:IdentificationCode",
       required=STANDARD_PROFILES, printed=STANDARD_PROFILES),

    # ---- document-level --------------------------------------------------------------------------
    # The two rows that separate a note from an invoice. Their `O`/`R` cells say `NA` and their
    # `P/Q/S/T` cells say `M`: the difference is READ from the workbook, not coded as a condition.
    _f(key="billing_reference", terms=("BT-25",), dd_row=15,
       dd_h_verbatim="cac:BillingReference / cac:InvoiceDocumentReference / cbc:ID",
       xpath="cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID", required=NOTES, printed=NOTES,
       note="V = W = Required, O = R = NA and P/Q/S/T = M. BR-KSA-56 makes it mandatory for 381/383;"
            " cardinality 1..n (row 15 column I), so `parse` reads every reference and keeps the first"
            " in `billing_reference` for the callers that expect one."),
    _f(key="note_reason", terms=("KSA-10",), dd_row=48,
       dd_h_verbatim="cac:PaymentMeans / cbc:InstructionNote",
       xpath="cac:PaymentMeans/cbc:InstructionNote", required=NOTES, printed=NOTES,
       note="BR-KSA-17: a 381/383 must carry the reason it was issued. The row's cardinality is 0..*,"
            " but the rule makes at least one instance mandatory — hence `required`, not `printed`."),
    _f(key="supply_date", terms=("KSA-5",), dd_row=45, dd_h_verbatim="cac:Delivery / cbc:ActualDeliveryDate",
       xpath="cac:Delivery/cbc:ActualDeliveryDate", required=NONE, printed=ALL,
       note="Conditional: BR-KSA-15 requires it for a standard invoice whose transaction code starts 01."),
    _f(key="supply_end_date", terms=("KSA-24",), dd_row=46,
       dd_h_verbatim="cac:Delivery / cbc:LatestDeliveryDate", xpath="cac:Delivery/cbc:LatestDeliveryDate",
       required=NONE, printed=ALL),
    _f(key="qr", terms=("KSA-14",), dd_row=19,
       dd_h_verbatim="cac:AdditionalDocumentReference / cac:Attachment / cbc:EmbeddedDocumentBinaryObject"
                     "\n \n where\n cac:AdditionalDocumentReference / cbc:ID = QR\n"
                     " cac:AdditionalDocumentReference / cac:Attachment / cbc:EmbeddedDocumentBinaryObject /@mimeCode = text/plain",
       xpath="cac:AdditionalDocumentReference[cbc:ID='QR']/cac:Attachment/cbc:EmbeddedDocumentBinaryObject",
       required=ALL, printed=ALL,
       note="The cell is a path plus a WHERE clause; the predicate is the XPath's. The mimeCode is checked in parse.py."),
    _f(key="exemption_reason", terms=("BT-120",), dd_row=100,
       dd_h_verbatim="cac:TaxTotal / cac:TaxSubtotal /cac:TaxCategory / cbc:TaxExemptionReason",
       xpath="cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:TaxExemptionReason", required=NONE, printed=STANDARD_PROFILES),

    # ---- totals -----------------------------------------------------------------------------------
    _f(key="line_extension_total", terms=("BT-106",), dd_row=73,
       dd_h_verbatim="cac:LegalMonetaryTotal / cbc:LineExtensionAmount",
       xpath=f"{_LMT}/cbc:LineExtensionAmount", required=NONE, printed=NONE, currency_attr="currencyID",
       note="'Not Required' on the paper in both modes — the sum of the line net amounts."),
    _f(key="tax_exclusive", terms=("BT-109",), dd_row=79,
       dd_h_verbatim="cac:LegalMonetaryTotal / cbc:TaxExclusiveAmount", xpath=f"{_LMT}/cbc:TaxExclusiveAmount",
       required=ALL, printed=ALL, currency_attr="currencyID"),
    _f(key="tax_inclusive", terms=("BT-112",), dd_row=85,
       dd_h_verbatim="cac:LegalMonetaryTotal / cbc:TaxInclusiveAmount", xpath=f"{_LMT}/cbc:TaxInclusiveAmount",
       required=ALL, printed=ALL, currency_attr="currencyID"),
    _f(key="vat_total", terms=("BT-110",), dd_row=81, dd_h_verbatim="cac:TaxTotal / cbc:TaxAmount",
       xpath="cac:TaxTotal[cac:TaxSubtotal]/cbc:TaxAmount", required=STANDARD_PROFILES,
       printed=STANDARD_PROFILES, currency_attr="currencyID",
       note="The cell matches TWO nodes in all nineteen samples. BR-KSA-EN16931-08/09 separates them:"
            " the total WITH TaxSubtotal is BT-110. Measured: on the USD invoice a naive first-match reads"
            " 1068.75 (SAR) where the invoice's own total is 285 (USD)."),
    _f(key="vat_total_tax_currency", terms=("BT-111",), dd_row=83, dd_h_verbatim="cac:TaxTotal / cbc:TaxAmount",
       xpath="cac:TaxTotal[not(cac:TaxSubtotal)]/cbc:TaxAmount", required=NONE, printed=ALL,
       currency_attr="currencyID",
       note="Same cell as BT-110; separated by the absence of TaxSubtotal (BR-KSA-EN16931-09)."),
    _f(key="allowance_total", terms=("BT-107",), dd_row=75,
       dd_h_verbatim="cac:LegalMonetaryTotal / cbc:AllowanceTotalAmount",
       xpath=f"{_LMT}/cbc:AllowanceTotalAmount", required=NONE, printed=ALL, currency_attr="currencyID"),
    _f(key="charge_total", terms=("BT-108",), dd_row=77,
       dd_h_verbatim="cac:LegalMonetaryTotal / cbc:ChargeTotalAmount", xpath=f"{_LMT}/cbc:ChargeTotalAmount",
       required=NONE, printed=ALL, currency_attr="currencyID"),
    _f(key="prepaid", terms=("BT-113",), dd_row=87, dd_h_verbatim="cac:LegalMonetaryTotal / cbc:PrepaidAmount",
       xpath=f"{_LMT}/cbc:PrepaidAmount", required=NONE, printed=ALL, currency_attr="currencyID"),
    _f(key="rounding", terms=("BT-114",), dd_row=89,
       dd_h_verbatim="cac:LegalMonetaryTotal/cbc:PayableRoundingAmount",
       xpath=f"{_LMT}/cbc:PayableRoundingAmount", required=NONE, printed=ALL, currency_attr="currencyID",
       note="The only negative value in the nineteen samples: '-0.01'."),
    _f(key="payable", terms=("BT-115",), dd_row=91, dd_h_verbatim="cac:LegalMonetaryTotal / cbc:PayableAmount",
       xpath=f"{_LMT}/cbc:PayableAmount", required=ALL, printed=ALL, currency_attr="currencyID",
       note="OWNER DECISION (3 Dec): printed in both modes although the table makes it conditional."
            " Safe because cardinality is 1..1 and O = M: it exists in every valid invoice."),

    # ---- lines (checked per line, not per document) -------------------------------------------------
    _f(key="line_name", terms=("BT-153",), dd_row=136,
       dd_h_verbatim="cac:InvoiceLine / cac:Item / cbc:Name",
       xpath=f"{_LINE}/cac:Item/cbc:Name", required=ALL, printed=ALL, line_level=True),
    _f(key="line_quantity", terms=("BT-129",), dd_row=108,
       dd_h_verbatim="cac:InvoiceLine / cbc:InvoicedQuantity", xpath=f"{_LINE}/cbc:InvoicedQuantity",
       required=ALL, printed=ALL, line_level=True),
    _f(key="line_unit_price", terms=("BT-146",), dd_row=140,
       dd_h_verbatim="cac:InvoiceLine / cac:Price / cbc:PriceAmount", xpath=f"{_LINE}/cac:Price/cbc:PriceAmount",
       required=ALL, printed=ALL, currency_attr="currencyID", line_level=True),
    _f(key="line_extension", terms=("BT-131",), dd_row=110,
       dd_h_verbatim="cac:InvoiceLine  / cbc:LineExtensionAmount", xpath=f"{_LINE}/cbc:LineExtensionAmount",
       required=STANDARD_PROFILES, printed=STANDARD_PROFILES, currency_attr="currencyID",
       line_level=True),
    _f(key="line_vat_amount", terms=("KSA-11",), dd_row=128,
       dd_h_verbatim="cac:InvoiceLine / cac:TaxTotal / cbc:TaxAmount", xpath=f"{_LINE}/cac:TaxTotal/cbc:TaxAmount",
       required=STANDARD_PROFILES, printed=STANDARD_PROFILES, currency_attr="currencyID",
       line_level=True),
    _f(key="line_amount_incl_vat", terms=("KSA-12",), dd_row=130,
       dd_h_verbatim="cac:InvoiceLine / cac:TaxTotal / cbc:RoundingAmount",
       xpath=f"{_LINE}/cac:TaxTotal/cbc:RoundingAmount", required=ALL, printed=ALL, currency_attr="currencyID",
       line_level=True,
       note="The row whose visibility cell reads 'Required with a statement saying “inclusive of VAT”'."
            " Its currency attribute row reads bare 'Required', so a literal-'Required' classifier keeps"
            " the attribute and drops the element."),
    _f(key="line_vat_percent", terms=("BT-152",), dd_row=143,
       dd_h_verbatim="cac:InvoiceLine / cac:Item / cac:ClassifiedTaxCategory / cbc:Percent",
       xpath=f"{_LINE}/cac:Item/cac:ClassifiedTaxCategory/cbc:Percent", required=STANDARD_PROFILES,
       printed=STANDARD_PROFILES, line_level=True),
    _f(key="line_vat_category", terms=("BT-151",), dd_row=142,
       dd_h_verbatim="cac:InvoiceLine / cac:Item / cac:ClassifiedTaxCategory / cbc:ID",
       xpath=f"{_LINE}/cac:Item/cac:ClassifiedTaxCategory/cbc:ID", required=NONE, printed=NONE,
       line_level=True,
       note="'Not Required' on the paper in both modes; kept because a zero-rated or exempt line must"
            " explain itself, and stage B decides whether that explanation is the category or the reason text."),
)

BY_KEY = {f.key: f for f in FIELDS}
LINE_FIELDS = tuple(f for f in FIELDS if f.line_level)
HEADER_FIELDS = tuple(f for f in FIELDS if not f.line_level)


def required_terms(value: str) -> tuple[Field, ...]:
    """Fields whose absence is `FIELD_MISSING` in that PROFILE (`invoice-standard`, `credit-simplified`, …)."""
    return tuple(f for f in FIELDS if value in f.required)


def printed_fields(value: str) -> tuple[Field, ...]:
    """Fields the paper carries in that PROFILE (some of them conditionally)."""
    return tuple(f for f in FIELDS if value in f.printed)


#: BR-KSA-63: when the buyer's country is SA, these become mandatory together. Kept as a named group
#: rather than six static flags because the condition is the whole point of the rule.
BR_KSA_63_GROUP: tuple[str, ...] = (
    "buyer_street",
    "buyer_building",
    "buyer_postal",
    "buyer_city",
    "buyer_district",
    "buyer_country",
)

#: The UBL type of every value this template PRINTS, so its lexical form can be checked before
#: anything is drawn. A value that matches is still carried and printed as written — this is a shape
#: check on the string, never a conversion to a number.
#:
#: It lives here, beside the paths, because a second list elsewhere would be a second truth: a field
#: added without its type would silently skip the check.
LEXICAL_TYPE: dict[str, str] = {
    "issue_date": "date",
    "supply_date": "date",
    "supply_end_date": "date",
    "issue_time": "time",
    "tax_exclusive": "decimal",
    "tax_inclusive": "decimal",
    "vat_total": "decimal",
    "vat_total_tax_currency": "decimal",
    "line_extension_total": "decimal",
    "allowance_total": "decimal",
    "charge_total": "decimal",
    "prepaid": "decimal",
    "rounding": "decimal",
    "payable": "decimal",
    "line_quantity": "decimal",
    "line_unit_price": "decimal",
    "line_extension": "decimal",
    "line_vat_amount": "decimal",
    "line_amount_incl_vat": "decimal",
    "line_vat_percent": "decimal",
}

#: `xsd:date` and `xsd:time` are range-checked as well: the pattern alone accepts 2026-13-01.
LEXICAL_PATTERNS = {
    "decimal": re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$"),
    "date": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    "time": re.compile(r"^\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$"),
}
