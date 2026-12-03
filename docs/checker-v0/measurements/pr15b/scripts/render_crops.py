#!/usr/bin/env python3
"""Render the new-sample fields with PDFium, MuPDF and poppler at 300 dpi."""
import os
import subprocess
import sys

import pypdfium2 as pdfium
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PR15B = os.path.dirname(HERE)
FIX = os.path.join(PR15B, "fixtures", "second-form-filled.pdf")
OUT = os.path.join(PR15B, "eye")
SCALE = 300 / 72
RECTS = {"name": [50, 700, 545, 730], "note": [50, 560, 545, 690]}


def crop(img, rect, page_h):
    x0, y0, x1, y1 = rect
    box = (int(x0 * SCALE), int((page_h - y1) * SCALE),
           int(x1 * SCALE), int((page_h - y0) * SCALE))
    return img.crop(box)


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    doc = pdfium.PdfDocument(FIX)
    doc.init_forms()
    page = doc[0]
    page_w, page_h = page.get_size()
    pdfium_img = page.render(scale=SCALE, may_draw_forms=True).to_pil()
    pdfium_img.save(os.path.join(OUT, "second-form-pdfium.png"))
    for viewer, cmd in (
        ("mupdf", ["mutool", "draw", "-r", "300", "-o", os.path.join(OUT, "second-form-mupdf.png"), FIX]),
        ("poppler", ["pdftoppm", "-r", "300", "-png", "-singlefile", FIX, os.path.join(OUT, "second-form-poppler")]),
    ):
        subprocess.run(cmd, check=True, capture_output=True)
    for viewer, name in (("pdfium", "second-form-pdfium.png"),
                         ("mupdf", "second-form-mupdf.png"),
                         ("poppler", "second-form-poppler.png")):
        img = Image.open(os.path.join(OUT, name))
        for field, rect in RECTS.items():
            crop(img, rect, page_h).save(os.path.join(OUT, f"{field}-{viewer}.png"))
    print("crops written to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
