"""The invoice, as text. Every value is the XML's own string; nothing is computed.

Why strings and not Decimal: measured on the nineteen official samples, the same document carries
`LineExtensionAmount="2000"` beside `PriceAmount="2000.00"`, `TaxAmount="00.00"` with a leading zero,
and `InvoicedQuantity="2.000000"`. Any numeric round trip normalises those, and the printing gate
(F-G6) requires the extracted text to equal the XML string character for character. So the model
never parses a number, and `render_invoice` never formats one — it adds thousands separators and
stops there.

`None` means ABSENT. It never means zero, and it never means empty: an empty element is a defect
(BR-KSA-F-03 forbids empty elements), not a value, and `parse` refuses it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Mode = Literal["standard", "simplified"]
#: What the document IS, selected by `BT-3`: 388 invoice, 381 credit note, 383 debit note, 386
#: prepayment invoice. A 386 carries `kind="invoice"` on purpose: it is the same layout and the same
#: Data Dictionary obligations; its different TYPE lives in `format.document_title`/`document_type`,
#: keyed on `type_code`, not in a seventh profile the workbook has no column for.
Kind = Literal["invoice", "credit", "debit"]


@dataclass(frozen=True)
class Amount:
    """A monetary value as written, with the currency the document attaches to it."""

    value: str
    currency: str | None


@dataclass(frozen=True)
class Party:
    registration_name: str | None
    vat_number: str | None          # BT-31 / BT-48
    party_id: str | None            # BT-29 / BT-46
    scheme_id: str | None           # BT-29-1
    street: str | None
    building_number: str | None
    district: str | None
    city: str | None
    postal_code: str | None
    country_code: str | None


@dataclass(frozen=True)
class Line:
    index: int                      # 1-based, as printed
    name: str | None
    quantity: str | None
    unit_code: str | None
    unit_price: Amount | None
    line_extension: Amount | None   # BT-131, net of line allowance
    vat_amount: Amount | None       # KSA-11
    amount_incl_vat: Amount | None  # KSA-12
    vat_percent: str | None         # BT-152
    vat_category: str | None        # BT-151, printed only when the total must explain itself


@dataclass(frozen=True)
class DocumentAllowance:
    """A document-level allowance or charge.

    The lexical value of `ChargeIndicator` is kept as written: `xsd:boolean` allows `true|1` and
    `false|0`, and a model that stored a bool computed from `== "true"` silently turned a charge
    written as `1` into a discount.
    """

    charge_indicator: str | None
    amount: Amount
    reason: str | None

    @property
    def is_charge(self) -> bool:
        value = (self.charge_indicator or "").strip().lower()
        if value in {"true", "1"}:
            return True
        if value in {"false", "0"}:
            return False
        raise ValueError(f"ChargeIndicator {self.charge_indicator!r} is not an xsd:boolean")


@dataclass(frozen=True)
class Totals:
    tax_exclusive: Amount | None    # BT-109
    tax_inclusive: Amount | None    # BT-112
    vat_total: Amount | None        # BT-110, in the document currency
    vat_total_tax_currency: Amount | None  # BT-111, the accounting-currency twin
    line_extension_total: Amount | None    # BT-106
    allowance_total: Amount | None  # BT-107
    charge_total: Amount | None     # BT-108
    prepaid: Amount | None          # BT-113
    rounding: Amount | None         # BT-114, the only field the samples carry negative ("-0.01")
    payable: Amount | None          # BT-115


@dataclass(frozen=True)
class Invoice:
    # identity
    invoice_id: str
    uuid: str | None
    issue_date: str
    issue_time: str | None
    type_code: str
    kind: Kind                      # BT-3: 388 invoice / 381 credit / 383 debit
    transaction_code: str           # KSA-2, e.g. "0100000"
    mode: Mode
    currency: str
    tax_currency: str
    # parties
    seller: Party
    buyer: Party | None
    # body
    lines: tuple[Line, ...]
    document_allowances: tuple[DocumentAllowance, ...]
    totals: Totals
    # compliance artefacts we DRAW but never produce
    qr_base64: str | None
    has_signature: bool
    exemption_reason: str | None
    supply_date: str | None
    supply_end_date: str | None
    billing_reference: str | None
    note_reasons: tuple[str, ...] = field(default_factory=tuple)
    #: BR-KSA-56 makes BT-25 `1..n`: every reference, in document order. `billing_reference` above is the
    #: FIRST one, kept because the callers that read a single reference must not change shape.
    billing_references: tuple[str, ...] = field(default_factory=tuple)

    @property
    def profile(self) -> str:
        """The `(kind, mode)` profile the field table is keyed by.

        Delegates: `fields.profile` is the one place that knows the six profiles and refuses a seventh,
        so a model that spelled `f"{kind}-{mode}"` itself could name a profile the table has never heard of.
        """
        from .fields import profile as _profile

        return _profile(self.kind, self.mode)
