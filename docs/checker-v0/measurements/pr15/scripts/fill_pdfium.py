#!/usr/bin/env python3
"""Fill the empty form with PDFium's own form filler, as Chrome does.

This is the producer that made A-chrome-filled.pdf: `FORM_SetFocusedAnnot`,
one `FORM_OnChar` per UTF-16 code unit, `FORM_ForceToKillFocus`, save. It is a
measurement producer, not a fix. Run with the repository `.venv`
(pypdfium2 5.15.2 / PDFium 159).
"""
import argparse
import ctypes
import json

import pypdfium2 as pdfium
import pypdfium2.raw as R


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--values", required=True)
    a = ap.parse_args()
    values = json.load(open(a.values, encoding="utf-8"))
    doc = pdfium.PdfDocument(a.src)
    doc.init_forms()
    formenv = doc.formenv
    if formenv is None:
        raise SystemExit("REFUSED — init_forms() returned no form environment")
    env = getattr(formenv, "raw", formenv)
    filled = 0
    for page in doc:
        for i in range(R.FPDFPage_GetAnnotCount(page.raw)):
            annot = R.FPDFPage_GetAnnot(page.raw, i)
            try:
                if R.FPDFAnnot_GetSubtype(annot) != R.FPDF_ANNOT_WIDGET:
                    continue
                length = R.FPDFAnnot_GetFormFieldName(env, annot, None, 0)
                if not length:
                    continue
                buf = (ctypes.c_ushort * (length // 2))()
                R.FPDFAnnot_GetFormFieldName(env, annot, buf, length)
                name = bytes(buf).decode("utf-16-le").rstrip("\x00")
                if name not in values:
                    continue
                assert R.FORM_SetFocusedAnnot(env, annot), name
                units = [int.from_bytes(values[name].encode("utf-16-le")[k:k + 2], "little")
                         for k in range(0, len(values[name].encode("utf-16-le")), 2)]
                for unit in units:
                    R.FORM_OnChar(env, page.raw, unit, 0)
                R.FORM_ForceToKillFocus(env)
                filled += 1
            finally:
                R.FPDFPage_CloseAnnot(annot)
        page.close()
    doc.save(a.dst)
    doc.close()
    print(f"filled {filled} field(s) -> {a.dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
