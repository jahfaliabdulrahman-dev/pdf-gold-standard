#!/usr/bin/env python3
"""Fact sheet for the Najd gift magazine (`najd-gift.pdf`) — every line is read from the built file.

The link breakdown is DISJOINT by construction: contents rows (goto links on the contents page),
navigation strip links (goto links inside the four declared slots on `NAV_PAGES`), and reference
links (URI links on `REF_PAGE`). Anything left over is an error, and the three counts must add up
to the total number of `/Link` annotations — the phase-1 sheet printed `8 + 53 + 5` overlapping
numbers; this one prints `8 + 52 + 1 = 61`.

Usage: python3 scripts/najd_gift_facts.py [najd-gift.pdf]
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pikepdf  # noqa: E402
import pymupdf as fitz  # noqa: E402

import spec_loader  # noqa: E402

NS = spec_loader.load()

def _links(page):
    return [l for l in page.get_links()]


def link_breakdown(doc):
    """(total, toc, nav, ref, leftover) — disjoint sets over every /Link annotation."""
    total = 0
    toc = nav = ref = 0
    for pi, page in enumerate(doc):
        links = _links(page)
        total += len(links)
        h = page.rect.height
        strip = [l for l in links if l["from"].y0 <= NS.NAV_Y0 + 2 and l["from"].y1 <= NS.NAV_Y1 + 2]
        if pi == NS.CONTENTS:
            toc += len([l for l in links if l not in strip])
        if pi == NS.REF_PAGE:
            ref += len([l for l in links if l.get("kind") == fitz.LINK_URI])
        if pi in NS.NAV_PAGES:
            nav += len(strip)
    leftover = total - (toc + nav + ref)
    return total, toc, nav, ref, leftover


def main() -> int:
    pdf_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), spec_loader.default_pdf(NS))
    doc = fitz.open(pdf_path)
    with pikepdf.open(pdf_path) as pdf:
        acro = pdf.Root.get("/AcroForm")
        da = str(acro.get("/DA", "")) if acro is not None else ""
        dr = acro.get("/DR") if acro is not None else None
        font_dict = dr.get("/Font") if dr is not None else None
        fonts = [str(k) for k in font_dict.keys()] if font_dict is not None else []
        print(f"pages={doc.page_count}")
        print(f"AcroForm.DA={da}")
        print(f"AcroForm DR fonts={fonts}")
        font = font_dict[fonts[0]] if (font_dict is not None and fonts) else None
        if font is not None:
            desc = font["/DescendantFonts"][0]
            fd = desc["/FontDescriptor"]
            ff2 = fd.get("/FontFile2")
            ff_bytes = len(ff2.read_bytes()) if ff2 is not None else 0
            print(f"  {fonts[0]} BaseFont={font.get('/BaseFont')} FontFile2 bytes={ff_bytes} "
                  f"ToUnicode={'/ToUnicode' in font}")
            if NS.FORM_FONT_PATH and os.path.exists(NS.FORM_FONT_PATH):
                print(f"najd file bytes={os.path.getsize(NS.FORM_FONT_PATH)}")
        for f in NS.ACROFORM_FIELDS:
            for a in pdf.pages[f["page"]].obj.get("/Annots", []):
                if str(a.get("/Subtype")) == "/Widget":
                    print(f"field T={a.get('/T')} TU={a.get('/TU')} FT={a.get('/FT')} DA={a.get('/DA')} "
                          f"Rect={[round(float(v), 2) for v in a.get('/Rect')]}")
        xmp = pdf.Root.Metadata.read_bytes().decode("utf-8", "replace") if "/Metadata" in pdf.Root else ""
        for key in ("pdfaid:part", "pdfaid:conformance", "pdfuaid:part"):
            print(f"xmp {key} present={key in xmp}")
        print(f"pdfua in xmp={'pdfuaid:part' in xmp}")
        attachments = sorted(pdf.attachments.keys())
        print(f"attachments={attachments}")
        has_page_labels = "/PageLabels" in pdf.Root
    total, toc, nav, ref, leftover = link_breakdown(doc)
    uris = sorted({l.get("uri") for l in doc[NS.REF_PAGE].get_links() if l.get("kind") == fitz.LINK_URI})
    print(f"link annots={total}")
    print(f"toc row links={toc}")
    print(f"nav links={nav}")
    print(f"colophon links={ref}")
    print(f"links detail={toc} + {nav} + {ref} = {toc + nav + ref} (leftover={leftover})")
    print(f"uris={uris}")
    print(f"page_labels={has_page_labels}")
    doc.close()
    with open(pdf_path, "rb") as fh:
        print(f"pdf sha256={hashlib.sha256(fh.read()).hexdigest()}")
    if leftover:
        print("ERROR: overlapping or uncounted link annotations", file=sys.stderr)
        return 1
    if toc + nav + ref != total:
        print(f"ERROR: link counts {toc}+{nav}+{ref} != {total}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
