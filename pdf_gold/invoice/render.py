"""XML bytes -> PDF bytes. The only entry point of the product, and the only place Chrome is called.

The stages are the conformance adapter's stages, reused rather than copied: Chrome for Testing at the pin,
`fix_text_layer` for the invisible joiners, `postprocess.apply` for PDF/UA + PDF/A + XMP with an INVOICE
spec (never the guide's), then our own filespec writer. The one thing that differs from a conformance case
is the payload: a case is a document, an invoice carries the issuer's XML inside it.
"""
from __future__ import annotations

import datetime
import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

import pikepdf

from conformance.adapters import chrome as chrome_adapter
from conformance.adapters import fonts

from . import embed, html, spec
from .errors import InvoiceRejected, RejectionCode
from .limits import (
    MAX_LINES_NOTE_WRAPPED_DESCRIPTION,
    MAX_LINES_WRAPPED_DESCRIPTION,
    page_capacity,
)
from .model import Invoice
from .parse import parse_invoice


@dataclass(frozen=True)
class RenderResult:
    pdf: bytes
    certificate: dict
    warnings: list[str] = field(default_factory=list)


def _print(markup: str, work: str) -> tuple[str, str]:
    """Chrome for Testing at the pin prints the page. Returns (raw pdf path, engine version)."""
    chrome, version = chrome_adapter.chrome_bin()
    src = os.path.join(work, "invoice.html")
    raw = os.path.join(work, "raw.pdf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(markup)
    result = subprocess.run(
        [chrome, *chrome_adapter.launch_args(), f"--user-data-dir={os.path.join(work, 'profile')}",
         f"--print-to-pdf={raw}", "file://" + src],
        capture_output=True, text=True, timeout=240,
    )
    if not os.path.exists(raw) or os.path.getsize(raw) == 0:
        raise RuntimeError(f"chrome produced no file: {(result.stderr or result.stdout)[-300:]}")
    return raw, version


def _refuse_if_two_pages(out_pdf: str, lines: int, kind: str) -> None:
    """The paper, not the arithmetic, decides whether the document fits.

    `MAX_LINES` is measured with one-line descriptions. A nine-line invoice whose description wraps to
    three lines prints a second page while the count still says it fits, and a silent second page is the
    failure `TOO_LONG_V1` exists to prevent. So the finished PDF is counted, and twice is refused by name.

    A note is a different paper: it carries two more key/value rows, so its two capacities are its own
    measured numbers (`limits.MAX_LINES_NOTE`), not the invoice's borrowed ones.
    """
    import pikepdf

    with pikepdf.open(out_pdf) as pdf:
        pages = len(pdf.pages)
    if pages > 1:
        nominal, wrapped = (
            (page_capacity(kind), MAX_LINES_WRAPPED_DESCRIPTION)
            if kind == "invoice"
            else (page_capacity(kind), MAX_LINES_NOTE_WRAPPED_DESCRIPTION)
        )
        raise InvoiceRejected(
            RejectionCode.TOO_LONG_V1,
            f"{lines} lines printed {pages} pages: the {kind} template holds {nominal} one-line"
            f" descriptions and {wrapped} three-line ones. Nothing is shrunk or split to force them in.",
            ("cac:InvoiceLine",),
        )


def build(invoice_xml: bytes, out_pdf: str, *, seller_display: html.SellerDisplay | None = None) -> dict:
    """Build to a path, returning the facts the certificate and the demo need."""
    inv: Invoice = parse_invoice(invoice_xml)
    markup = html.render(inv, seller_display)
    markup_sha = hashlib.sha256(markup.encode("utf-8")).hexdigest()

    work = tempfile.mkdtemp(prefix="pdf-gold-invoice-")
    try:
        raw, version = _print(markup, work)
        fixed = os.path.join(work, "fixed.pdf")
        import fix_text_layer                                    # scripts/ is on sys.path via the CLI
        fix_text_layer.process(raw, fixed, strict_widths=True)

        stamped = os.path.join(work, "stamped.pdf")
        with pikepdf.open(fixed) as pdf:
            pdf.docinfo["/SourceFile"] = "invoice.html"
            pdf.docinfo["/SourceSHA256"] = markup_sha
            pdf.save(stamped)

        import postprocess
        postprocess.apply(stamped, out_pdf, profile="web", features_path=spec.FEATURES,
                          rendered_sha=markup_sha, chrome_version=version,
                          doc_spec=spec.make(inv))

        _refuse_if_two_pages(out_pdf, len(inv.lines), inv.kind)

        when = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3)))
        attached = embed.attach(out_pdf, invoice_xml, embed.invoice_filename(inv), mode=inv.mode,
                                when=when, kind=inv.kind)

        return {
            "invoice_id": inv.invoice_id,
            "mode": inv.mode,
            "kind": inv.kind,
            "type_code": inv.type_code,
            "lines": len(inv.lines),
            "engine": version,
            "markup_sha256": markup_sha,
            "attachment": attached,
            "xml_sha256": hashlib.sha256(invoice_xml).hexdigest(),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render_invoice(invoice_xml: bytes, *, seller_display: html.SellerDisplay | None = None) -> RenderResult:
    """The contract of §١: the XML's bytes in, the PDF's bytes out, with a certificate and warnings."""
    work = tempfile.mkdtemp(prefix="pdf-gold-invoice-out-")
    try:
        out = os.path.join(work, "invoice.pdf")
        facts = build(invoice_xml, out, seller_display=seller_display)
        with open(out, "rb") as fh:
            data = fh.read()
        from .certificate import inspect_pdf
        certificate = inspect_pdf(out, invoice_xml, facts)
        warnings = list(certificate.pop("warnings", []))
        return RenderResult(pdf=data, certificate=certificate, warnings=warnings)
    finally:
        shutil.rmtree(work, ignore_errors=True)
