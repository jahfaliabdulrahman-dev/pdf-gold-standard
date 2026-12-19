#!/usr/bin/env python3
"""Mutation test for the inverse invisible-text guard (check_table_separators.py).

  · a PDF with an invisible Tr 3 show -> guard MUST fail;
  · the same PDF without it          -> guard MUST pass.
"""
import os
import subprocess
import sys
import tempfile

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "check_table_separators.py")


def make(path, hidden):
    pdf = pikepdf.Pdf.new()
    font = pikepdf.Dictionary({"/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type1"),
                               "/BaseFont": pikepdf.Name("/Helvetica")})
    page = pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": pikepdf.Array([0, 0, 600, 800]),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": pdf.make_indirect(font)})}),
    })
    pdf.pages.append(pikepdf.Page(page))
    content = b"BT /F1 12 Tf 100 700 Td (visible) Tj ET"
    if hidden:
        content += b"\nBT /F1 12 Tf 3 Tr 100 650 Td (hidden) Tj ET"
    page.Contents = pdf.make_stream(content)
    pdf.save(path)


def main():
    with tempfile.TemporaryDirectory() as td:
        bad = os.path.join(td, "hidden.pdf")
        clean = os.path.join(td, "clean.pdf")
        make(bad, True)
        make(clean, False)
        r1 = subprocess.run([sys.executable, GUARD, bad], capture_output=True, text=True)
        if r1.returncode == 0 or "invisible-only text object" not in r1.stdout:
            print("FAIL mutation: guard missed invisible Tr 3 text\n" + r1.stdout + r1.stderr)
            return 1
        print("PASS mutation: invisible Tr 3 show -> " + r1.stdout.strip())
        r2 = subprocess.run([sys.executable, GUARD, clean], capture_output=True, text=True)
        if r2.returncode != 0 or "PASS invisible-text-guard" not in r2.stdout:
            print("FAIL restore: guard rejected visible-only PDF\n" + r2.stdout + r2.stderr)
            return 1
        print("PASS restore: visible-only text -> " + r2.stdout.strip())
    print("INVISIBLE-TEXT GUARD MUTATION PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
