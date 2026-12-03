"""Invoice stage A: parse a ZATCA UBL 2.1 invoice and refuse what F1 cannot print.

`render_invoice` — the public contract — arrives with the drawing half (stage B). Exporting it now
with no implementation would be a promise the package cannot keep, so it is absent on purpose.
"""
from .errors import InvoiceRejected, RejectionCode
from .model import Amount, DocumentAllowance, Invoice, Line, Party, Totals
from .parse import parse_invoice

__all__ = [
    "parse_invoice",
    "Invoice",
    "InvoiceRejected",
    "RejectionCode",
    "Amount",
    "Line",
    "Party",
    "Totals",
    "DocumentAllowance",
]
