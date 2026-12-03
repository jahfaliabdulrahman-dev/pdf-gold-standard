#!/usr/bin/env python3
"""Producer 2 of the owner's new sample: pypdf with an embedded Arabic font in /DR.

The form is the second form (the owner's list). The Arabic font is the stage-A
IBMPlexSansArabic (`/F4`); it is copied into the AcroForm `/DR` and both fields'
`/DA` point at it. pypdf then fills the fields and writes the appearance with
`auto_regenerate=False` (the same path as the stage-A pypdf-false fixture, but
the DA font is Arabic). Nothing here decides the verdict: `fs.evaluate` and the
saved-AP eye measure the artifact.
"""
import os
import sys

import pikepdf
from pypdf import PdfWriter

HERE = os.path.dirname(os.path.abspath(__file__))
PR15B = os.path.dirname(HERE)
PR15 = os.path.join(os.path.dirname(PR15B), "pr15")
BASE = os.path.join(PR15B, "fixtures", "second-form-empty.pdf")
STAGE_A = os.path.join(PR15, "fixtures", "form-empty.pdf")
OUT_BASE = os.path.join(PR15B, "fixtures", "new-pypdf-dr-base.pdf")
OUT = os.path.join(PR15B, "fixtures", "new-pypdf-dr-filled.pdf")

VALUES = {
    "name": "عبدالله بن محمد الأحمد",
    "note": "يرجى تسليم الفاتورة قبل نهاية الشهر",
}
SIZES = {"name": 14, "note": 9}


def main() -> int:
    pdf = pikepdf.open(BASE, allow_overwriting_input=True)
    stage_a = pikepdf.open(STAGE_A)
    f4 = stage_a.pages[0]["/Resources"]["/Font"]["/F4"]
    af = pdf.Root["/AcroForm"]
    af["/DR"] = pikepdf.Dictionary({
        "/Font": pikepdf.Dictionary({"/F4": pdf.copy_foreign(f4)}),
    })
    for field in af["/Fields"]:
        name = str(field["/T"])
        field["/DA"] = pikepdf.String(f"0 0 0 rg /F4 {SIZES[name]} Tf")
    pdf.save(OUT_BASE)
    pdf.close()
    stage_a.close()

    writer = PdfWriter(clone_from=OUT_BASE)
    writer.update_page_form_field_values(writer.pages[0], VALUES, auto_regenerate=False)
    with open(OUT, "wb") as fh:
        writer.write(fh)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
