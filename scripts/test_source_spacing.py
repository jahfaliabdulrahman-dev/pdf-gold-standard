#!/usr/bin/env python3
"""A drawing inside a sentence cannot silently break what a reader copies.

Usage: python3 scripts/test_source_spacing.py

Two guards, no Chrome: the source check that refuses before printing (`text_contract.svg_spacing_problems`), with
the cases measured on the pinned Chrome, and the check on the printed file (`postprocess.spaces_between_tags`),
which names a space painted outside every tag between two tagged words — inside the furniture band as well.
"""
import os
import sys

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import postprocess  # noqa: E402
import text_contract  # noqa: E402

fails = []
SVG = '<svg viewBox="0 0 20 10" aria-hidden="true"><path d="M19 5H2"/></svg>'
IMG = '<svg role="img" aria-label="←"><path d="M19 5H2"/></svg>'


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def problems(inner):
    return text_contract.svg_spacing_problems('<div class="page"></div><div class="page"><p>%s</p></div>' % inner)


for name, inner in (("a space between </bdi> and <svg>", "المسار: <bdi>Chrome</bdi> %s&nbsp;<bdi>veraPDF</bdi>" % SVG),
                    ("a space between </svg> and <bdi>", "المسار: <bdi>Chrome</bdi>&nbsp;%s <bdi>veraPDF</bdi>" % SVG),
                    ("a space written as <span> </span>", "المسار: <bdi>Chrome</bdi><span> </span>%s" % SVG),
                    ("a line break between the two", "المسار: <bdi>Chrome</bdi>\n  %s" % SVG)):
    got = problems(inner)
    check("refused: %s, naming the page and the words" % name,
          len(got) == 1 and "الصفحة 2" in got[0] and "&nbsp;" in got[0] and "Chrome" in got[0], got)
got = problems("يمر <bdi>Chrome</bdi>&nbsp;%s&nbsp;<bdi>veraPDF</bdi> ولا يخرج." % IMG)
check('refused: <svg role="img"> in the middle of a sentence', len(got) == 1 and 'aria-hidden="true"' in got[0], got)
for name, inner in (("&nbsp; on both sides", "المسار: <bdi>Chrome</bdi>&nbsp;%s&nbsp;<bdi>veraPDF</bdi>" % SVG),
                    ("a drawing between words of one text", "من هنا %s إلى هناك" % SVG),
                    ("a space between two elements with no drawing", "المسار: <bdi>Chrome</bdi> <bdi>veraPDF</bdi>"),
                    ('<svg role="img"> that ends its sentence', "هذا هو الشعار %s" % IMG),
                    ('a hidden <svg role="img">', "من <svg role=\"img\" aria-hidden=\"true\"></svg> إلى")):
    check("accepted: %s" % name, problems(inner) == [], problems(inner))
layout = '<div class="page"><div class="nav">\n  <i>%s</i>\n  <i>%s</i>\n</div><div class="card">\n  %s\n</div></div>' % (
    SVG, SVG, SVG)
check("accepted: the line breaks of a layout container are not spaces on the page",
      text_contract.svg_spacing_problems(layout) == [], text_contract.svg_spacing_problems(layout))


def printed(space_tagged: bool, words_around: bool = True):
    """One page: two words in tags and, between them, a space that is tagged or bare."""
    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page(page_size=(595, 842))
    cmap = (b"begincmap 1 begincodespacerange <0000> <FFFF> endcodespacerange 2 beginbfchar\n<0001> <0020>\n"
            b"<0002> <0041>\nendbfchar endcmap")
    font = pikepdf.Dictionary(Type=pikepdf.Name("/Font"), Subtype=pikepdf.Name("/Type0"),
                              ToUnicode=pdf.make_stream(cmap))

    def word(x, mcid):
        show = b"BT /F1 12 Tf 1 0 0 1 %d 30 Tm <0002> Tj ET" % x
        return b"/P <</MCID %d>> BDC %s EMC\n" % (mcid, show) if words_around else show + b"\n"

    space = b"BT /F1 12 Tf 1 0 0 1 110 30 Tm <0001> Tj ET"
    space = b"/P <</MCID 2>> BDC " + space + b" EMC" if space_tagged else space
    page = pdf.pages[0]
    page.Contents = pdf.make_stream(word(100, 0) + space + b"\n" + word(120, 1))
    page.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    return pdf


def refused(pdf):
    try:
        postprocess.refuse_untagged_spaces(pdf)
    except SystemExit as exc:
        return str(exc)
    return ""


message = refused(printed(space_tagged=False))
check("a bare space between two tagged words stops the build, inside the footer band too",
      "الصفحة 1: مسافة غير موسومة بجانب <svg>، اكتب &nbsp;" in message, message)
check("a tagged space is not named", refused(printed(space_tagged=True)) == "")
check("the untagged running foot, with no tagged word around its spaces, is not named",
      refused(printed(space_tagged=False, words_around=False)) == "")

if fails:
    print("\nSOURCE SPACING FAILED — %s" % fails)
    raise SystemExit(1)
print("\nSOURCE SPACING PASSED — a space beside a drawing is kept, or the build says where it was lost")
