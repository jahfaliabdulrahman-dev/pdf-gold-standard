"""The XML goes INTO the PDF: one filespec, one object, both indexes pointing at it.

The rules here are the assignment's §ب-3, and each is a gate:
  · ONE filespec, and `/AF[0]` is the same object the `/Names /EmbeddedFiles` tree names (F-G2);
  · `/AFRelationship /Data`, `/EF << /F /UF >>`, `/Subtype` a NAME `/application#2Fxml` — a string
    `/Subtype` is the classic failure (F-G2);
  · `/F == /UF ==` the §14 name, ASCII only (F-G2);
  · `/Desc` says what the file is: cleared (standard) or signed (simplified);
  · `/Params` carries `/ModDate` and `/Size`, and `/Size` equals `len(data)` (F-G2);
  · the payload is the CALLER'S BYTES, untouched — no pretty-print, no BOM, no newline normalisation
    (F-G3 compares sha256(extracted) with sha256(input)).

The §14 name is measured from the authority's own XML Implementation Standard v1.2, §14 (sha256
5aa15ff9…685e, cached beside this repo): «Seller Identification + "_" + Date + "T" + Time + "_" + IRN.xml»,
date without dashes, time without colons, invoice number with every non-alphanumeric replaced by '-'.
The example in the same section is `3xxxxxxxxx1xxx3_20210526T132400_2021-05-26-23555.xml`. Only ASCII
`[A-Za-z0-9_.-]` survives, because the name has to be readable by the same consumers on every platform.
"""
from __future__ import annotations

import datetime
import os
import re

import pikepdf

from .facts import AttachmentFacts
from .model import Invoice

_DESC = {
    ("invoice", "standard"): "ZATCA cleared e-invoice (UBL 2.1)",
    ("invoice", "simplified"): "ZATCA signed e-invoice (UBL 2.1)",
    # A note says what it is: the buyer extracting the payload must be able to tell a credit note from
    # the invoice it corrects without parsing the UBL. `ZATCA` stays in every line — the certificate's
    # tenth check reads it, and it is the only thing that check can see.
    ("credit", "standard"): "ZATCA cleared e-credit note (UBL 2.1)",
    ("credit", "simplified"): "ZATCA signed e-credit note (UBL 2.1)",
    ("debit", "standard"): "ZATCA cleared e-debit note (UBL 2.1)",
    ("debit", "simplified"): "ZATCA signed e-debit note (UBL 2.1)",
}


def invoice_filename(inv: Invoice) -> str:
    """The §14 name: seller VAT, date, time, invoice number. ASCII `[A-Za-z0-9_.-]` only."""
    def ascii_alnum(text: str, *, keep_dash: bool = False) -> str:
        allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
        out = []
        for ch in text:
            if ch in allowed:
                out.append(ch)
            elif keep_dash and ch in "-_.":
                out.append(ch)
            elif keep_dash:
                out.append("-")
        return "".join(out)

    seller = ascii_alnum(inv.seller.vat_number or "") or "unknown"
    date = ascii_alnum(inv.issue_date)                      # 2026-12-03 -> 20261203
    clock = ascii_alnum(inv.issue_time or "") or "000000"   # 09:30:00  -> 093000
    irn = ascii_alnum(inv.invoice_id, keep_dash=True) or "invoice"
    return f"{seller}_{date}T{clock}_{irn}.xml"


def attach(pdf_path: str, data: bytes, name: str, *, kind: str, mode: str,
           when: datetime.datetime) -> AttachmentFacts:
    """Attach `data` and return the facts the certificate prints (no paths, no timestamps of our own).

    `kind` is REQUIRED, not defaulted to `invoice`: a default would let a note be described as an invoice
    by omission, and the description is the string the embedded file is found under. The key is the pair,
    not the mode — a simplified note and a simplified invoice are two different documents.
    """
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.xml", name):
        raise ValueError(f"the embedded name {name!r} is not ASCII [A-Za-z0-9_.-]")
    desc = _DESC[(kind, mode)]
    with pikepdf.open(pdf_path) as pdf:
        stream = pdf.make_stream(data)
        stream["/Type"] = pikepdf.Name("/EmbeddedFile")
        # Clause 6.8-1 names the FILE SPECIFICATION, and veraPDF 1.30 reports the failing object as the
        # stream when the stream carries none — so the MIME type is declared in both places. It is the same
        # Name value, so no reader can see a disagreement.
        # `pikepdf.Name("/application#2Fxml")` ESCAPES the '#', so the name decodes to the literal
        # "application#2Fxml" and veraPDF 6.8-1 rejects it (measured: the raw file carried
        # `/application#232Fxml`). Give pikepdf the decoded name; it writes the `#2F` itself.
        stream["/Subtype"] = pikepdf.Name("/application/xml")
        params = pikepdf.Dictionary({
            "/ModDate": pikepdf.String(when.strftime("D:%Y%m%d%H%M%S+03'00'")),
            "/Size": len(data),
        })
        stream["/Params"] = params

        filespec = pdf.make_indirect(pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Filespec"),
            "/F": pikepdf.String(name),
            "/UF": pikepdf.String(name),
            "/Desc": pikepdf.String(desc),
            "/AFRelationship": pikepdf.Name("/Data"),
            # ISO 19005-3 clause 6.8-1 puts the MIME type on the FILE SPECIFICATION, not the stream
            # (measured: veraPDF 3b failed exactly this on the first build).
            "/Subtype": pikepdf.Name("/application/xml"),
            "/EF": pikepdf.Dictionary({"/F": stream, "/UF": stream}),
        }))

        # ONE object: the same indirect filespec is what /AF names and what the name tree lists.
        pdf.Root["/AF"] = pikepdf.Array([filespec])
        names = pdf.Root.get("/Names")
        if names is None or not isinstance(names, pikepdf.Dictionary):
            names = pikepdf.Dictionary()
        names["/EmbeddedFiles"] = pikepdf.Dictionary({
            "/Names": pikepdf.Array([pikepdf.String(name), filespec]),
        })
        pdf.Root["/Names"] = names
        # pikepdf refuses to write over the file it read; write beside it and swap, so the caller's path
        # is the only one that ever exists.
        tmp = pdf_path + ".attached"
        pdf.save(tmp, linearize=False, fix_metadata_version=False)
    os.replace(tmp, pdf_path)

    return {
        "name": name,
        "size": len(data),
        "sha256": __import__("hashlib").sha256(data).hexdigest(),
        "afrelationship": "/Data",
        "desc": desc,
    }
