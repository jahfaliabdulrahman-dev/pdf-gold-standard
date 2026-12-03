"""pdf_gold — the product package (F1: an Arabic invoice rendered from a ZATCA XML).

Deliberately NOT part of the `arabic-pdf-check` wheel: `pyproject.toml` finds only
`arabic_pdf_check*` and `conformance*`, and `scripts/test_packaging.py` stays green because this
package is not in the distribution. The checker is a measuring instrument; this is the artefact.

Stage A carries the parsing half only. `render_invoice` (the public contract) arrives with the
drawing half in stage B; `pdf_gold.invoice.parse_invoice` is what exists today.
"""
