"""The six ways an invoice is refused, and the one exception that carries them.

The codes are the contract: a caller switches on the code, never on the message. The message names
the field and its XPath because the alternative — «something is missing» — costs the caller a second
round trip to find out WHAT.
"""
from __future__ import annotations

from enum import Enum


class RejectionCode(str, Enum):
    """Closed set. A new code is a contract change, not an implementation detail."""

    #: The document declares a DTD (or an internal entity set). Refused before anything is read.
    XML_UNSAFE = "XML_UNSAFE"
    #: Not well-formed, root is not {Invoice-2}Invoice, or the ZATCA transaction code is malformed.
    XML_NOT_UBL = "XML_NOT_UBL"
    #: InvoiceTypeCode is not one of 388/381/383/386. The KSA subset is BR-KSA-05's four; 389 is a UN
    #: code the authority does not use (self-billing is 388 + KSA-2 position 7 = 1), so it stays refused
    #: BY NAME with this code.
    TYPE_UNSUPPORTED_V1 = "TYPE_UNSUPPORTED_V1"
    #: A standard invoice (`@name` starting `01`) without the clearing structure: signature or QR.
    STANDARD_NOT_CLEARED = "STANDARD_NOT_CLEARED"
    #: A simplified invoice (`@name` starting `02`) without the signature or the QR. Its own code, not
    #: a widening of STANDARD_NOT_CLEARED: the owner's decision of 3 Dec made the reason explicit,
    #: because otherwise relabelling `01` as `02` would pass the clearing check.
    SIMPLIFIED_NOT_SIGNED = "SIMPLIFIED_NOT_SIGNED"
    #: A field the template prints for this mode is absent. The message carries every XPath.
    FIELD_MISSING = "FIELD_MISSING"
    #: RETIRED in F3b, never raised: the one-page cap is gone and a long invoice continues onto another
    #: page. The code stays because `RejectionCode` is a closed contract a caller switches on; removing
    #: it would break every consumer of the set.
    TOO_LONG_V1 = "TOO_LONG_V1"


class InvoiceRejected(Exception):
    """One rejection, one code, every offending XPath.

    `xpaths` is a tuple, not a string: a document missing five fields needs one round trip, not five.
    Measured on the nineteen official samples, a single-XPath message would have produced three
    correction rounds for the same document.
    """

    def __init__(self, code: RejectionCode, message: str, xpaths: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.xpaths = tuple(xpaths)

    def as_dict(self) -> dict:
        return {"code": self.code.value, "message": self.message, "xpaths": list(self.xpaths)}

    def __str__(self) -> str:  # pragma: no cover - exercised through the CLI in stage B
        if not self.xpaths:
            return f"{self.code.value}: {self.message}"
        joined = "\n  ".join(self.xpaths)
        return f"{self.code.value}: {self.message}\n  {joined}"
