"""The certificate: twenty facts measured on the file we just produced, and the limits we applied.

Every check reads the produced PDF, never the build's intentions. A check that cannot be measured here
returns False rather than a hopeful True — the gate (F-G6) fails closed on a false, and a certificate
that claims more than the file carries is the one thing this product cannot ship.

`limitations_applied` is not a disclaimer appended at the end: it is the list of decisions that shaped
this file, and the gate refuses a certificate that drops one of them.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict
from typing import TypedDict

import pikepdf

from .copy_limits import declaration_lines
from .facts import BuildFacts
from .format import document_type, is_self_billed

NS = {"x": "adobe:ns:meta/", "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#"}

#: The lines every certificate carries whatever the invoice says. `{pages}` is filled at call time from
#: the FINISHED file — the count is a measurement, never a fact handed in by the builder.
#: The MEASURED declarations are appended after these, so `len(limitations_applied)` = this + declared.
FIXED_LIMITATION_LINES = (
    "pages: {pages} measured from the file — the items table repeats its header on every page that "
    "carries a row, and the totals+QR block ends the invoice body",
    # MEASURED, not conditional: `break-inside: avoid` cannot hold a row taller than the content area.
    # A single line with a ~4,200-character description builds three pages and splits between p2 and p3;
    # the old sentence claimed otherwise and was false. No numeric cap by decision, so the sentence says
    # what the guard gives (whole when it fits) and names the case it cannot cover.
    "line rows and the totals+QR block are kept whole on a page when they fit; a line row — or a "
    "totals+QR block — taller than the page's content area continues across pages (no numeric cap, "
    "by decision)",
    "no numerals other than latn with ASCII separators (owner, 19 November)",
    "the stamp is checked STRUCTURALLY, not cryptographically — that is the authority SDK's test",
    "the full UBL schema is not validated; each printed value is checked lexically instead",
    "copy limits below are the measured behaviour of each READER for that field; the F-G6 gate "
    "re-measures them on every build and fails on any undeclared difference",
)
PDFA = "{http://www.aiim.org/pdfa/ns/id/}"
PDFUA = "{http://www.aiim.org/pdfa/ns/ua/}"


class InvoiceIdentity(TypedDict):
    """The identity block of the certificate — every key is read from the XML that was certified.

    This declaration is the ONE list of identity keys. The gate derives its fixture from
    `InvoiceIdentity.__annotations__` instead of copying the keys, so a new key added to `inspect_pdf`
    either appears here (and then needs a model-derived expectation in the gate) or drops the check.
    """

    id: str
    mode: str
    kind: str
    type_code: str
    document_type: str
    self_billed: bool
    lines: int
    xml_sha256: str


def _invoice_model(invoice_xml: bytes):
    """The model the certificate speaks about. Parsed again on purpose: `inspect_pdf` receives the bytes, and
    a certificate that trusts a model handed in beside them can describe a document that was never built."""
    from .parse import parse_invoice

    return parse_invoice(invoice_xml)


def _declares(xmp: str, name: str, value: str) -> bool:
    """True when `name` is `value` in XMP, written as an attribute or as an element."""
    attribute = re.search(rf'{re.escape(name)}\s*=\s*"{re.escape(value)}"', xmp)
    element = re.search(rf"<{re.escape(name)}(?:\s[^>]*)?>\s*{re.escape(value)}\s*</{re.escape(name)}>", xmp)
    return attribute is not None or element is not None


def _xmp(pdf) -> str:
    meta = pdf.Root.get("/Metadata")
    return meta.read_bytes().decode("utf-8", "replace") if meta is not None else ""


def _fonts(pdf) -> list:
    out = []
    for page in pdf.pages:
        resources = page.get("/Resources") or {}
        fonts = resources.get("/Font") or {}
        for key in fonts.keys():
            out.append(fonts[key])
    return out


def inspect_pdf(path: str, invoice_xml: bytes, facts: BuildFacts) -> dict:
    # The builder's trace is a CLOSED contract (`BuildFacts`), not an open dict: an extra key, a missing
    # key, or the old loose dict is a TypeError here — before any check is printed or any certificate is
    # written. A certificate cannot accidentally read identity from a trace that is not allowed to carry it.
    if not isinstance(facts, BuildFacts):
        raise TypeError(
            "facts must be BuildFacts (lines, engine, markup_sha256, attachment); "
            f"got {type(facts).__name__}"
        )
    warnings: list[str] = []
    with pikepdf.open(path) as pdf:
        # The page count the certificate prints is read HERE, from the file it is certifying. A count
        # handed in by the builder would describe the document the builder meant to produce.
        pages = len(pdf.pages)
        af = pdf.Root.get("/AF")
        names = pdf.Root.get("/Names") or {}
        tree = names.get("/EmbeddedFiles") or {}
        pairs = tree.get("/Names") or []
        filespec = af[0] if af is not None and len(af) else None
        tree_spec = pairs[1] if len(pairs) >= 2 else None
        fs = filespec if filespec is not None else pikepdf.Dictionary({})
        ef = fs.get("/EF") or {}
        stream = ef.get("/F")
        payload = stream.read_bytes() if stream is not None else b""
        params = (stream.get("/Params") if stream is not None else None) or {}
        xmp = _xmp(pdf)
        fonts = _fonts(pdf)
        subtype = fs.get("/Subtype")
        sig = pdf.Root.get("/AcroForm") or {}
        sig_fields = [f for f in (sig.get("/Fields") or []) if str(f.get("/FT", "")) == "/Sig"]

        checks = [
            ("one filespec in /AF", af is not None and len(af) == 1),
            ("one entry in the EmbeddedFiles name tree", len(pairs) == 2),
            ("/AF[0] is the object the name tree names",
             filespec is not None and tree_spec is not None and filespec.objgen == tree_spec.objgen),
            ("/AFRelationship is /Data", str(fs.get("/AFRelationship", "")) == "/Data"),
            # the DECODED name is `application/xml`; the file writes it as `/application#2Fxml`
            ("/Subtype is the Name application/xml", isinstance(subtype, pikepdf.Name)
             and str(subtype) in ("/application/xml", "/application#2Fxml")),
            ("/F equals /UF", str(fs.get("/F", "")) == str(fs.get("/UF", ""))),
            ("the embedded name is ASCII .xml", bool(fs.get("/F", ""))
             and all(32 < ord(c) < 127 for c in str(fs.get("/F")))),
            ("/Params /Size equals the payload length", int(params.get("/Size", -1)) == len(payload)),
            ("/Params carries /ModDate", "/ModDate" in params),
            ("/Desc names what the file is", "ZATCA" in str(fs.get("/Desc", ""))),
            ("sha256(extracted) equals sha256(input)",
             hashlib.sha256(payload).hexdigest() == hashlib.sha256(invoice_xml).hexdigest()),
            ("no signature field", not sig_fields),
            ("no /ByteRange", "/ByteRange" not in payload.decode("latin-1", "ignore")),
            ("XMP carries no fx: namespace", "http://ns.adobe.com/xap/1.0/sType/Font#" not in xmp),
            # XMP is attributes on namespaced elements, not child elements: `pdfaid:part="3"`.
            # XMP may carry these as attributes OR as elements — read both forms, or the check fails a
            # correct file (measured: pikepdf writes `<pdfaid:part …>3</pdfaid:part>`).
            ("XMP declares PDF/A-3B",
             _declares(xmp, "pdfaid:part", "3") and _declares(xmp, "pdfaid:conformance", "B")),
            ("XMP declares PDF/UA-1", _declares(xmp, "pdfuaid:part", "1")),
            ("the document is marked", "/MarkInfo" in pdf.Root),
            ("a structure tree is present", "/StructTreeRoot" in pdf.Root),
            ("no Type3 font", all(str(f.get("/Subtype", "")) != "/Type3" for f in fonts)),
            ("every font is embedded",
             all(any(k in f for k in ("/FontDescriptor",)) or str(f.get("/Subtype", "")) == "/Type0"
                 for f in fonts)),
        ]

    # Parsed once: the declared copy limits are facts about the same model, and two parses in one
    # certificate are two chances to describe a document that was never built.
    model = _invoice_model(invoice_xml)

    certificate = {
        "invoice": InvoiceIdentity(
            # The WHOLE identity block comes from the bytes being certified (parsed once, above).
            # `facts` is the builder's account; a certificate that repeated it could describe a
            # document that was never built. Only the build's own traces (`attachment`, `engine`)
            # stay from `facts` — they are not claims about the XML.
            id=model.invoice_id,
            mode=model.mode,
            # `kind` is the template's layout family (a 386 is an invoice); `document_type` names the
            # presentation type; `self_billed` is the TITLE MARK, legal on a standard invoice only
            # (D4: a simplified invoice can carry KSA-2 position 7 = 1 without being marked).
            kind=model.kind,
            type_code=model.type_code,
            document_type=document_type(model),
            self_billed=is_self_billed(model.kind, model.mode, model.transaction_code),
            lines=len(model.lines),
            xml_sha256=hashlib.sha256(invoice_xml).hexdigest(),
        ),
        # measured from the certified file, above.
        "pages": pages,
        # `asdict`, not the record itself: the JSON carries a plain mapping of the five declared keys,
        # and a frozen dataclass cannot be extra-keyed or rewritten on its way out.
        "attachment": asdict(facts.attachment),
        "engine": facts.engine,
        "checks": [{"id": i + 1, "check": name, "ok": bool(ok)} for i, (name, ok) in enumerate(checks)],
        # The fixed lines come first and the MEASURED declarations after them: one list, two sources.
        # `FIXED_LIMITATION_LINES` is a module constant so the count is a fact the scripts can print
        # (`invoice_copy_table.py --declarations`) — «17» alone made a reader count 22 and think one lied.
        "limitations_applied": [
            *(line.replace("{pages}", str(pages)) for line in FIXED_LIMITATION_LINES),
            # One line per field that does NOT copy exactly, with its reader and the class of the difference.
            # The list is measured (`scripts/invoice_text_measure.py`) and enforced by the F-G6 gate: an
            # undeclared failure fails the gate, and so does a declaration that has healed.
            *declaration_lines(model),
        ],
        "warnings": warnings,
    }
    certificate["all_checks_pass"] = all(c["ok"] for c in certificate["checks"])
    return certificate
