"""The invoice's document spec — what `postprocess.apply` reads, built the way `case_spec.make` is.

`postprocess` was written against a module object, and `feature_pdfua`/`feature_xmp` fall back to
`spec_loader.load()` when no override is given. An invoice build passes THIS module instead, so the
guide's spec can never be read while an invoice is being built; `tests/test_invoice_render.py` proves
that by making `spec_loader.load` raise for the duration of a build.

FURNITURE_BANDS is empty: an invoice has no running header or footer band, and an artifact outside every
band is what postprocess's band rule requires.
"""
from __future__ import annotations

import os
import types

from .model import Invoice

PDFUA = True
FURNITURE_BANDS: list = []

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
#: The invoice's own feature list. `attachments` is deliberately absent: the manifest model describes a
#: document's build data, and an invoice's payload is the issuer's XML, written by `embed.py`.
FEATURES = os.path.join(PROJ, "templates", "invoice", "features.toml")


def make(inv: Invoice, *, producer: str = "pdf_gold.invoice") -> types.ModuleType:
    """A module object, not a dict: `postprocess` checks `isinstance(..., ModuleType)` by design."""
    spec = types.ModuleType("pdf_gold_invoice_spec")
    kind = "standard" if inv.mode == "standard" else "simplified"
    if inv.kind == "invoice":
        # Byte-identical to `main` for a 388: the XMP of an invoice must not move because the notes
        # arrived, and the rendering gate compares this module's output.
        title = f"فاتورة ضريبية {kind} {inv.invoice_id}"
        description = f"ZATCA {kind} tax invoice rendered from the UBL 2.1 XML supplied by the issuer"
    else:
        note = "credit note" if inv.kind == "credit" else "debit note"
        title = f"إشعار {'دائن' if inv.kind == 'credit' else 'مدين'} {kind} {inv.invoice_id}"
        description = f"ZATCA {kind} {note} rendered from the UBL 2.1 XML supplied by the issuer"
    constants = {
        "PDFUA": PDFUA,
        "FURNITURE_BANDS": FURNITURE_BANDS,
        "XMP_TITLE": title,
        "XMP_DESCRIPTION": description,
        "XMP_CREATOR": producer,
        # The file DECLARES the two claims it is certified against; a file that does not identify itself is
        # failed by veraPDF clause 5-1 before any content rule is reached.
        "CONFORMANCE": {"pdfaid:part": 3, "pdfaid:conformance": "B", "pdfuaid:part": 1},
    }
    for key, value in constants.items():
        setattr(spec, key, value)
    return spec
