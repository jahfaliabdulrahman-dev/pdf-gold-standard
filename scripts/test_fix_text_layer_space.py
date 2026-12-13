#!/usr/bin/env python3
"""A wrapped line's space is a RULE, not a word: the line below proves it with a word that is not «من».

Two blocks on one page, read through a real /StructTreeRoot /ParentTree:

  · /P e1 owns MCIDs 0 and 1 — two lines of ONE paragraph, the first ending in «ا». That break is where
    the browser collapsed a space, so the writer must map an empty CID to U+0020 and show it at the end
    of line 1 — the mutation is the old word list: a rule keyed on `{"من"}` inserts nothing here.
  · /P e2 owns MCID 2 — a line of ANOTHER paragraph at the same leading. Its boundary is not a space,
    so the writer must not insert one there (stats line_end_space stays 1, not 2).

Also asserted: the inserted glyph is invisible and nothing moves — every input glyph is in the output at
the same position, and exactly one glyph is new. No Chrome, no corpus, no engine binary: the font and the
tree are built in memory.
"""
from __future__ import annotations

import io
import os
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


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def tiny_font() -> bytes:
    """Three glyphs: .notdef, an empty glyph (the space carrier), and a letter with a contour."""
    pen = TTGlyphPen(None)
    for x, y in ((0, 0), (500, 0), (500, 700), (0, 700)):
        pen.lineTo((x, y)) if (x, y) != (0, 0) else pen.moveTo((x, y))
    pen.closePath()
    empty = TTGlyphPen(None).glyph()
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "space", "letter"])
    fb.setupCharacterMap({0x20: "space", 0x41: "letter"})
    fb.setupGlyf({".notdef": empty, "space": empty, "letter": pen.glyph()})
    fb.setupHorizontalMetrics({".notdef": (600, 0), "space": (250, 0), "letter": (600, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "LineSpace", "styleName": "Regular"})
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


def build(path: str) -> None:
    pdf = pikepdf.Pdf.new()
    desc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/LineSpace"), "/Flags": 4,
        "/FontBBox": [0, 0, 1000, 1000], "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200,
        "/CapHeight": 700, "/StemV": 80, "/FontFile2": pdf.make_stream(tiny_font()),
    }))
    font = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type0"),
        "/BaseFont": pikepdf.Name("/LineSpace"), "/Encoding": pikepdf.Name("/Identity-H"),
        "/DescendantFonts": pdf.make_indirect(pikepdf.Array([pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/CIDFontType2"),
            "/BaseFont": pikepdf.Name("/LineSpace"),
            "/CIDSystemInfo": pikepdf.Dictionary({"/Registry": pikepdf.String("Adobe"),
                                                  "/Ordering": pikepdf.String("Identity"),
                                                  "/Supplement": 0}),
            "/FontDescriptor": desc, "/DW": 600,
            "/W": pikepdf.Array([1, pikepdf.Array([250.0]), 2, pikepdf.Array([600.0])]),
        })])),
        "/ToUnicode": pdf.make_stream(cmap({2: "\u0627"})),
    }))
    content = (
        b"/P <</MCID 0 >> BDC\nBT\n/F1 12 Tf\n1 0 0 -1 72 714 Tm\n<0002> Tj\nET\nEMC\n"
        b"/P <</MCID 1 >> BDC\nBT\n/F1 12 Tf\n1 0 0 -1 72 700 Tm\n<0002> Tj\nET\nEMC\n"
        b"/P <</MCID 2 >> BDC\nBT\n/F1 12 Tf\n1 0 0 -1 72 728 Tm\n<0002> Tj\nET\nEMC\n"
    )
    page = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": [0, 0, 595, 842],
        "/Contents": pdf.make_stream(content),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font})}),
        "/StructParents": 0,
    }))
    root = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/StructTreeRoot")}))
    doc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/StructElem"), "/S": pikepdf.Name("/Document"), "/P": root, "/K": [0, 1]}))
    e1 = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/StructElem"), "/S": pikepdf.Name("/P"), "/P": doc,
        "/K": pikepdf.Array([0, 1])}))
    e2 = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/StructElem"), "/S": pikepdf.Name("/P"), "/P": doc,
        "/K": pikepdf.Array([2])}))
    items = [pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/MCR"), "/MCID": i, "/Pg": page,
        "/P": e1 if i < 2 else e2})) for i in range(3)]
    pdf.Root["/StructTreeRoot"] = root
    root["/K"] = pikepdf.Array([doc])
    root["/ParentTree"] = pdf.make_indirect(pikepdf.Dictionary({
        "/Nums": pikepdf.Array([0, pdf.make_indirect(pikepdf.Array(items))])}))
    pages = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Pages"), "/Kids": pikepdf.Array([page]), "/Count": 1}))
    page["/Parent"] = pages
    pdf.Root["/Pages"] = pages
    pdf.save(path)


def glyphs(path: str):
    """Every glyph the writer's own reader sees: (y, x, char, byte)."""
    with pikepdf.open(path) as pdf:
        page = pdf.pages[0]
        fonts = {str(k): v for k, v in page["/Resources"]["/Font"].items()}
        data = ([page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents))[0].read_bytes()
        states = fix_text_layer.FontStates()
        return [(g[0], round(g[10], 2), g[2]) for g in fix_text_layer.stream_glyphs(data, fonts, states)]


def mapping_of(path: str) -> dict[str, str]:
    import re
    with pikepdf.open(path) as pdf:
        src = pdf.pages[0]["/Resources"]["/Font"]["/F1"]["/ToUnicode"].read_bytes().decode("latin-1")
    return dict(re.findall(r"<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]{4})>", src))


def main() -> int:
    tmp = os.path.join(os.environ.get("TMPDIR", tempfile.gettempdir()), "ftl-space-rule")
    os.makedirs(tmp, exist_ok=True)
    src, dst = os.path.join(tmp, "wrapped.pdf"), os.path.join(tmp, "wrapped.out.pdf")
    build(src)
    before = glyphs(src)
    stats = fix_text_layer.process(src, dst, strict_widths=True)
    after = glyphs(dst)

    check("a-wrapped-line-whose-word-is-not-من-takes-its-space", stats.get("line_end_space", 0) == 1,
          f"line_end_space={stats.get('line_end_space')}; a word-keyed rule inserts nothing for «ا»")
    check("the-block-boundary-takes-none", stats.get("line_end_space", 0) == 1,
          f"line_end_space={stats.get('line_end_space')}; the second /P's boundary is not a space")

    got = mapping_of(dst)
    inserted = [cid for cid, uni in got.items() if uni == "0020"]
    check("the-carrier-is-mapped-to-U+0020", len(inserted) == 1,
          f"space CIDs in the output: {inserted}")

    new = [g for g in after if g not in before]
    check("exactly-one-glyph-is-new", len(new) == 1, f"new glyphs: {new}")
    check("the-new-glyph-is-a-space", len(new) == 1 and new[0][2] == " ", f"new glyphs: {new}")
    check("the-new-glyph-is-at-the-wrapped-line's-baseline", len(new) == 1 and abs(new[0][0] - 700) < 0.5,
          f"new glyphs: {new}; the space belongs to the line ABOVE the break")
    check("no-input-glyph-moved", all(g in after for g in before), "an input glyph is missing from the output")
    check("the-letter-keeps-its-own-text", got.get("0002") != "0020",
          f"CID 2 maps to {got.get('0002')!r}; a drawn letter must never be renamed to a space")

    print()
    if FAILS:
        print(f"LINE-END SPACE RULE FAILED — {FAILS}")
        return 1
    print("LINE-END SPACE RULE PASSED — the space is keyed on the block, not on a word")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
