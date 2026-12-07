"""The invoice's document spec — what `postprocess.apply` reads, built the way `case_spec.make` is.

`postprocess` was written against a module object, and `feature_pdfua`/`feature_xmp` fall back to
`spec_loader.load()` when no override is given. An invoice build passes THIS module instead, so the
guide's spec can never be read while an invoice is being built; `tests/test_invoice_render.py` proves
that by making `spec_loader.load` raise for the duration of a build.

FURNITURE_BANDS is empty for a one-page invoice: it has no running header or footer band, and an
artifact outside every band is what postprocess's band rule requires — the strictest form. A MULTI-PAGE
invoice is the one document that carries a page-number margin box, so it — and only it — declares the
band that box sits in (`PAGE_NUMBER_BAND`). The switch is `make(..., page_numbers=True)`, set by
`render.build` from the measured page count, never defaulted: a single-page file must not inherit a
band that would let an untagged run at the bottom of the page pass as pagination.
"""
from __future__ import annotations

import os
import types

from .format import xmp_title
from .model import Invoice

PDFUA = True
FURNITURE_BANDS: list = []

#: The bottom margin, in PDF points from the page's bottom edge. The number's glyphs occupy y≈17..25
#: (measured on Chrome 157 with the shipped template: `@bottom-center`, 8pt) and the content area stops
#: at the 14mm bottom margin = 39.7pt, so this band covers the number with ~10pt of clearance from any
#: body text. `SellerDisplay.footer` is FLOW content (it ends above the bottom margin), not a margin box:
#: measured on a two-page build with a footer, its lowest glyph sits above this band.
PAGE_NUMBER_BAND: list = [(0, 30)]

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
#: The invoice's own feature list. `attachments` is deliberately absent: the manifest model describes a
#: document's build data, and an invoice's payload is the issuer's XML, written by `embed.py`.
FEATURES = os.path.join(PROJ, "templates", "invoice", "features.toml")


def make(inv: Invoice, *, producer: str = "pdf_gold.invoice", page_numbers: bool = False) -> types.ModuleType:
    """A module object, not a dict: `postprocess` checks `isinstance(..., ModuleType)` by design."""
    spec = types.ModuleType("pdf_gold_invoice_spec")
    mode = inv.mode
    # The title comes from `format.xmp_title`, the one construction the page title also feeds: for a 388
    # it concatenates to exactly the string `main` wrote, and the rendering gate compares this module's
    # output, so an invoice's XMP cannot move because the notes arrived.
    title = xmp_title(inv.kind, mode, inv.invoice_id)
    if inv.kind == "invoice":
        description = f"ZATCA {mode} tax invoice rendered from the UBL 2.1 XML supplied by the issuer"
    else:
        note = "credit note" if inv.kind == "credit" else "debit note"
        description = f"ZATCA {mode} {note} rendered from the UBL 2.1 XML supplied by the issuer"
    constants = {
        "PDFUA": PDFUA,
        # ONLY a document that really prints a page number declares the band; see the module docstring.
        "FURNITURE_BANDS": PAGE_NUMBER_BAND if page_numbers else FURNITURE_BANDS,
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
