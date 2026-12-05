#!/usr/bin/env python3
"""The lam-alef copy is decided by the PEN, not by the line origin.

`Td` is measured from the start of the current line (ISO 32000-1 Table 108); a text-showing operator moves
only the pen (Table 109). Chrome writes a `Td` per glyph only where the glyph is not already at the pen, so a
lam-alef span that follows its neighbour with no `Td` is drawn AHEAD of the line origin by that neighbour's
width. The rewriter writes `Td` too, so it must add the pen to every offset it computes for the cluster —
otherwise the invisible lam lands inside the previous letter's cell and PDFium, which orders a line's shows by
`GetPos().x`, puts the lam in the buffer before the alef and the RTL reversal swaps them.

Three checks, and the third is the mutation: with the pen map removed, the same page copies `ال` instead of
`لا`, so the first check bites. No Chrome, no corpus: the font is built in memory.
"""
from __future__ import annotations

import io
import os
import re
import sys
import tempfile

import pikepdf
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
sys.path.insert(0, HERE)

import fix_text_layer  # noqa: E402

FAILS: list[str] = []

#: The two widths that make the defect visible: the neighbour advances further than `lig - DUP_W - MARK_W`,
#: so a copy placed from the line origin lands to the LEFT of the ligature's own origin. Measured on
#: `standard-clear` as `خ` 634 and the lam-alef glyph 518 (thousandths of an em).
NEIGHBOUR, LIGATURE = 634, 518


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def tiny_font() -> bytes:
    """Five glyphs: .notdef, an empty space, a letter, a two-letter ligature, and a three-letter one."""
    def box() -> object:
        pen = TTGlyphPen(None)
        for x, y in ((0, 0), (500, 0), (500, 700), (0, 700)):
            pen.lineTo((x, y)) if (x, y) != (0, 0) else pen.moveTo((x, y))
        pen.closePath()
        return pen.glyph()          # a pen answers `glyph()` once: a second call returns an EMPTY outline,
                                    # and an empty drawn glyph is dropped by every reader (measured)
    empty = TTGlyphPen(None).glyph()
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "space", "letter", "ligature", "lilam"])
    fb.setupCharacterMap({0x20: "space", 0x41: "letter"})
    fb.setupGlyf({".notdef": empty, "space": empty, "letter": box(), "ligature": box(), "lilam": box()})
    fb.setupHorizontalMetrics({".notdef": (600, 0), "space": (250, 0), "letter": (NEIGHBOUR, 0),
                               "ligature": (LIGATURE, 0), "lilam": (900, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "PenGuard", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    out = io.BytesIO()
    fb.save(out)
    return out.getvalue()


def cmap(mapping: dict[int, str]) -> bytes:
    body = "".join(f"<{cid:04X}> <{ord(ch):04X}>\n" for cid, ch in mapping.items())
    return ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CMapName /T def 1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            f"{len(mapping)} beginbfchar\n{body}endbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end\n").encode("latin-1")


def build(path: str, three_letter: bool = False) -> None:
    """One page. `three_letter` puts a glyph that stands for «الله» after the neighbour instead of the
    two-letter ligature: two of its four letters are the same, so the plan needs two DIFFERENT glyph ids for
    them — the shape where a reader's duplicate filter (same code, near-same position) could drop one."""
    pdf = pikepdf.Pdf.new()
    desc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/PenGuard"), "/Flags": 4,
        "/FontBBox": [0, 0, 1000, 1000], "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200,
        "/CapHeight": 700, "/StemV": 80, "/FontFile2": pdf.make_stream(tiny_font()),
    }))
    font = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type0"), "/BaseFont": pikepdf.Name("/PenGuard"),
        "/Encoding": pikepdf.Name("/Identity-H"),
        "/DescendantFonts": pdf.make_indirect(pikepdf.Array([pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/CIDFontType2"),
            "/BaseFont": pikepdf.Name("/PenGuard"),
            "/CIDSystemInfo": pikepdf.Dictionary({"/Registry": pikepdf.String("Adobe"),
                                                  "/Ordering": pikepdf.String("Identity"), "/Supplement": 0}),
            "/FontDescriptor": desc, "/DW": 600,
            "/W": pikepdf.Array([1, pikepdf.Array([250.0]), 2, pikepdf.Array([float(NEIGHBOUR)]),
                                 3, pikepdf.Array([float(LIGATURE)]), 4, pikepdf.Array([900.0])]),
        })])),
        "/ToUnicode": pdf.make_stream(cmap({1: "\u0020", 2: "A", 3: "\u0627", 4: "\u0627"})),
    }))
    # The neighbour is drawn at the line origin, the lam-alef span follows it with NO Td (Chrome's own shape:
    # the glyph is already at the pen), and the last letter is placed by a Td from the line origin — so a plan
    # that measures from the line origin lands where this test can see it.
    span = (b"/Span<</ActualText <FEFF0627064406440647> >> BDC\n<0004> Tj\nEMC\n" if three_letter
            else b"/Span<</ActualText <FEFF06440627> >> BDC\n<0003> Tj\nEMC\n")
    content = (b"BT\n/F1 12 Tf\n1 0 0 -1 72 700 Tm\n"
               b"<0002> Tj\n" + span +
               b"28 0 Td <0002> Tj\nET\n")
    page = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": [0, 0, 595, 842],
        "/Contents": pdf.make_stream(content),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font})})}))
    pages = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/Pages"),
                                                  "/Kids": pikepdf.Array([page]), "/Count": 1}))
    page["/Parent"] = pages
    pdf.Root["/Pages"] = pages
    pdf.save(path)


def copied(path: str) -> str:
    """What PDFium hands back for the page, without the invisible controls the layer is allowed to add."""
    import pypdfium2 as pdfium

    text = pdfium.PdfDocument(path)[0].get_textpage().get_text_range()
    return "".join(ch for ch in text if ch.isprintable() and ch not in "\u200b\u200e\u200f\u2060")


def pixels(path: str) -> bytes:
    import pypdfium2 as pdfium

    return pdfium.PdfDocument(path)[0].render(scale=150 / 72).to_pil().tobytes()


def main() -> int:
    tmp = os.path.join(os.environ.get("TMPDIR", tempfile.gettempdir()), "f2b-ligature-pen")
    os.makedirs(tmp, exist_ok=True)
    src, dst = os.path.join(tmp, "lig.pdf"), os.path.join(tmp, "lig.out.pdf")
    build(src)
    fix_text_layer.process(src, dst, strict_widths=True)
    got = copied(dst)
    check("the-ligature-copies-lam-then-alef", "A\u0644\u0627" in got and "A\u0627\u0644" not in got,
          f"copied {got!r}: expected the pair as 'Aلا' (lam first), never 'Aال'")
    check("the-page-is-identical-to-the-pixel", pixels(src) == pixels(dst),
          "a rendered pixel moved: the split must only move invisible copies")

    real = fix_text_layer.pen_offsets
    fix_text_layer.pen_offsets = lambda *_a, **_k: {}          # the mutation: offsets from the line origin
    try:
        fix_text_layer.process(src, dst, strict_widths=True)
    finally:
        fix_text_layer.pen_offsets = real
    mutated = copied(dst)
    check("without-the-pen-the-copy-is-wrong", "A\u0627\u0644" in mutated,
          f"the mutation was not caught: copied {mutated!r}; a test the defect cannot fail proves nothing")

    # «الله» drawn as ONE glyph: two of its four letters are the same, so the plan needs two different glyph ids
    # for them — the shape where a reader's duplicate filter (same code, near position) could drop one.
    three = os.path.join(tmp, "lilam.pdf")
    build(three, three_letter=True)
    fix_text_layer.process(three, dst, strict_widths=True)
    copied_three = copied(dst)
    check("a-three-letter-glyph-keeps-both-lams", "\u0627\u0644\u0644\u0647" in copied_three,
          f"copied {copied_three!r}: expected 'الله'")
    check("the-three-letter-page-is-identical-to-the-pixel", pixels(three) == pixels(dst),
          "a rendered pixel moved on the three-letter page")
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
