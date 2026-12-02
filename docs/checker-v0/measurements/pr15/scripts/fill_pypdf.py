#!/usr/bin/env python3
"""PR-15 stage A — fill the empty form with pypdf's form writer.

Run in an ISOLATED venv, because pypdf is not a project dependency:

    python3 -m venv /tmp/pr15-pypdf-venv
    /tmp/pr15-pypdf-venv/bin/pip install "pypdf==7.2.0" arabic-reshaper python-bidi
    /tmp/pr15-pypdf-venv/bin/python fill_pypdf.py --in form-empty.pdf \
        --out pypdf-true.pdf --values values.json --auto-regenerate

`--auto-regenerate` sets /NeedAppearances and leaves the APs absent; without
it pypdf writes the value and removes the AP, with the flag false. Both are
producer measurements, not a fix.
"""
import argparse
import json

from pypdf import PdfReader, PdfWriter


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--values", required=True)
    ap.add_argument("--auto-regenerate", action="store_true")
    a = ap.parse_args()
    values = json.load(open(a.values, encoding="utf-8"))
    reader = PdfReader(a.src)
    writer = PdfWriter()
    writer.append(reader)
    page = writer.pages[0]
    writer.update_page_form_field_values(page, values,
                                         auto_regenerate=a.auto_regenerate)
    with open(a.dst, "wb") as fh:
        writer.write(fh)
    import pypdf
    print(f"pypdf {pypdf.__version__} auto_regenerate={a.auto_regenerate} -> {a.dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
