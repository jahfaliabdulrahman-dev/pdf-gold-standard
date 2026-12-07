"""XML bytes -> PDF bytes. The only entry point of the product, and the only place Chrome is called.

The stages are the conformance adapter's stages, reused rather than copied: Chrome for Testing at the pin,
`fix_text_layer` for the invisible joiners, `postprocess.apply` for PDF/UA + PDF/A + XMP with an INVOICE
spec (never the guide's), then our own filespec writer. The one thing that differs from a conformance case
is the payload: a case is a document, an invoice carries the issuer's XML inside it.

MULTI-PAGE (F3b). The invoice is printed ONCE when it fits one page, so a single-page document is the
byte-identical build it always was. Only when the finished raw PDF is longer than one page is a second
print made, with the page-number rule (`html.PAGE_NUMBER_CSS`) that the page box adds in its bottom
margin. That rule draws no flow content, so the pagination it numbers is the pagination the first print
measured — and the second count is compared with the first, refusing by name if a rule ever moved the
paper. The band the number sits in is declared to the post-processor ONLY for such a document
(`spec.make(..., page_numbers=True)`), so a single-page file keeps the strict empty-band rule.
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
from .model import Invoice
from .parse import parse_invoice


@dataclass(frozen=True)
class RenderResult:
    pdf: bytes
    certificate: dict
    warnings: list[str] = field(default_factory=list)


def _print(markup: str, work: str, name: str = "invoice") -> tuple[str, str]:
    """Chrome for Testing at the pin prints the page. Returns (raw pdf path, engine version)."""
    chrome, version = chrome_adapter.chrome_bin()
    src = os.path.join(work, name + ".html")
    raw = os.path.join(work, name + ".pdf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(markup)
    result = subprocess.run(
        [chrome, *chrome_adapter.launch_args(), f"--user-data-dir={os.path.join(work, 'profile-' + name)}",
         f"--print-to-pdf={raw}", "file://" + src],
        capture_output=True, text=True, timeout=240,
    )
    if not os.path.exists(raw) or os.path.getsize(raw) == 0:
        raise RuntimeError(f"chrome produced no file: {(result.stderr or result.stdout)[-300:]}")
    return raw, version


def _page_count(pdf_path: str) -> int:
    """The paper's own count, read from the file Chrome just wrote — never from the model."""
    with pikepdf.open(pdf_path) as pdf:
        return len(pdf.pages)


def build(invoice_xml: bytes, out_pdf: str, *, seller_display: html.SellerDisplay | None = None) -> dict:
    """Build to a path, returning the facts the certificate and the demo need."""
    inv: Invoice = parse_invoice(invoice_xml)
    markup = html.render(inv, seller_display)

    work = tempfile.mkdtemp(prefix="pdf-gold-invoice-")
    try:
        raw, version = _print(markup, work)
        pages = _page_count(raw)
        if pages > 1:
            # THE NUMBER IS DRAWN BY THE PAGE BOX, NOT BY THE FLOW. A margin box adds nothing to the
            # content height, so the second print must paginate exactly like the first; a different count
            # means a rule moved the paper, and a document that silently changed shape between the two
            # prints is refused rather than numbered wrongly.
            numbered = html.render(inv, seller_display, page_numbers=True)
            numbered_raw, _version = _print(numbered, work, name="invoice-numbered")
            moved = _page_count(numbered_raw)
            if moved != pages:
                raise RuntimeError(
                    f"the page-number rule changed the pagination: {pages} page(s) without it, {moved} "
                    "with it. The number is a margin box and must not move the flow."
                )
            markup, raw = numbered, numbered_raw

        # The hash is of the markup that was ACTUALLY printed — the numbered one when there is one.
        markup_sha = hashlib.sha256(markup.encode("utf-8")).hexdigest()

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
                          doc_spec=spec.make(inv, page_numbers=pages > 1))

        when = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3)))
        attached = embed.attach(out_pdf, invoice_xml, embed.invoice_filename(inv), kind=inv.kind,
                                mode=inv.mode, when=when)

        return {
            "invoice_id": inv.invoice_id,
            "mode": inv.mode,
            "kind": inv.kind,
            "type_code": inv.type_code,
            "lines": len(inv.lines),
            # the count of the FINISHED file, re-read after the attachment: the certificate prints it and
            # the gate compares it with its own read of the same file.
            "pages": _page_count(out_pdf),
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
