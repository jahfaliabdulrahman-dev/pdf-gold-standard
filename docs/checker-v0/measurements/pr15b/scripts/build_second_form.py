#!/usr/bin/env python3
"""The second, differently-shaped form: one single-line field and one multiline
field with a different /DA font size. The engine is PDFium (the same filler as
A-chrome); only the shape is new, and it did not enter stage A."""
import os
import sys

import pikepdf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures", "second-form-empty.pdf")


def main() -> int:
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(595, 842))
    # Same page font as the stage-A empty form: only the FIELD SHAPE is new.
    stage_a = pikepdf.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "..", "pr15", "fixtures", "form-empty.pdf"))
    f4 = stage_a.pages[0]["/Resources"]["/Font"]["/F4"]
    page["/Resources"] = pikepdf.Dictionary({
        "/Font": pikepdf.Dictionary({"/F4": pdf.copy_foreign(f4)}),
    })
    stage_a.close()
    # No /DR, and the /DA names /Helv the way the stage-A form did: the PDFium
    # then substitutes its default font exactly as it did for A-chrome-filled.
    af = pdf.make_indirect(pikepdf.Dictionary({"/Fields": pikepdf.Array([])}))
    pdf.Root["/AcroForm"] = af
    annots = []
    for name, ff, size, rect in (("name", 0, 14, [50, 700, 545, 730]),
                                 ("note", 1 << 12, 9, [50, 560, 545, 690])):
        widget = pdf.make_indirect(pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Annot"), "/Subtype": pikepdf.Name("/Widget"),
            "/Rect": pikepdf.Array(rect), "/F": 4, "/P": page.obj,
        }))
        field = pdf.make_indirect(pikepdf.Dictionary({
            "/FT": pikepdf.Name("/Tx"), "/T": pikepdf.String(name),
            "/Ff": ff, "/DA": pikepdf.String(f"0 0 0 rg /Helv {size} Tf"),
            "/Kids": pikepdf.Array([widget]),
        }))
        widget["/Parent"] = field
        af["/Fields"].append(field)
        annots.append(widget)
    page["/Annots"] = pikepdf.Array(annots)
    pdf.save(OUT)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
