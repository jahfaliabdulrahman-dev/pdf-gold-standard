#!/usr/bin/env python3
"""A line that ends in a marked word copies no direction control inside the word.

Usage: python3 scripts/test_line_end_marks.py            (CHROME_PATH: the pinned Chrome)

The pinned Chrome prints short right-to-left lines — paragraphs and list items — whose last word carries a mark,
with the report's own font; the writer then rebuilds the text layer. PDFium and MuPDF must copy no formatting
character between two Arabic characters (`no-ctrl-in-word` stops the build on one), every word with its marks,
and no pixel may change. The writer's invisible RLM used to stand beside the mark copy, not at it, so PDFium
copied «مر\u200fّ»: a sound page stopped the build, and a sound list item with it.
"""
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

import pymupdf
import pypdfium2 as pdfium

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import fix_text_layer  # noqa: E402
from conformance.adapters.chrome import chrome_bin, launch_args  # noqa: E402

#: every mark at a line's end, each on its own line
LINES = ("ثم مرّ", "هذا كتابٌ", "في الكتابِ", "جاء مساءً", "لم يكتبْ", "قرأتُ الكتابَ", "وفيه شيءٌ", "يكتبُ", "من كتابٍ")
CONTROL = "\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c"
INSIDE = re.compile("[\u0621-\u0652\u0670][%s]+[\u0621-\u0652\u0670]" % CONTROL)
fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def printed(folder):
    chrome, _version = chrome_bin()
    font = os.path.join(PROJ, "fonts", "full", "IBMPlexSansArabic-Regular.ttf")
    if not os.path.exists(font):
        font = os.path.join(PROJ, "fonts", "IBMPlexSansArabic-Regular.ttf")
    body = "".join('<p>%s</p>' % line for line in LINES)
    body += "<ul>%s</ul>" % "".join("<li>%s</li>" % line for line in LINES)
    html = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>'
            "@font-face{font-family:P;src:url('file://%s')}body{font-family:P;font-size:12pt;line-height:2}"
            "</style></head><body>%s</body></html>" % (font, body))
    source, out = os.path.join(folder, "page.html"), os.path.join(folder, "raw.pdf")
    with open(source, "w", encoding="utf-8") as handle:
        handle.write(html)
    subprocess.run([chrome, *launch_args(), "--no-pdf-header-footer", "--print-to-pdf=" + out, "file://" + source],
                   check=True, capture_output=True, timeout=180)
    return out


def copies(path):
    doc = pdfium.PdfDocument(path)
    return {"PDFium": "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))),
            "MuPDF": "\n".join(page.get_text() for page in pymupdf.open(path))}


def pixels(path):
    return [page.get_pixmap(dpi=150).samples for page in pymupdf.open(path)]


def bare(text):
    return unicodedata.normalize("NFC", re.sub("[%s]" % CONTROL, "", text))


with tempfile.TemporaryDirectory(prefix="line-end-marks-") as folder:
    raw = printed(folder)
    fixed = os.path.join(folder, "fixed.pdf")
    stats = fix_text_layer.process(raw, fixed, strict_widths=True)
    check("the page really starts lines with a mark (the case under test)", (stats or {}).get("rlm_line_start", 0) > 0,
          stats)
    for reader, text in copies(fixed).items():
        inside = [match.group(0) for match in INSIDE.finditer(text)]
        check("%s: no direction control inside a word" % reader, not inside,
              "%d, e.g. %s" % (len(inside), ascii(inside[:3])))
    words = bare(copies(fixed)["PDFium"]).split()
    missing = [word for line in LINES for word in bare(line).split() if word not in words]
    check("PDFium: every word comes back with its marks on their letters", not missing, missing)
    check("not one pixel changes", pixels(raw) == pixels(fixed))

if fails:
    print("\nLINE END MARKS FAILED — %s" % fails)
    raise SystemExit(1)
print("\nLINE END MARKS PASSED — the invisible mark of direction stays outside the word")
