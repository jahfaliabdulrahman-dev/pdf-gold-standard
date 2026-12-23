#!/usr/bin/env python3
"""Chrome wraps SPACES in `/ActualText <U+200E>`. The repair may only answer for the font's own space.

Two spans on one page, both wrapped the same way by the browser:

  · CID 1 is the font's space (an empty glyph the cmap names U+0020) -> it must come back as U+0020.
  · CID 2 is a real letter (a drawn contour) -> it must keep what the span says. Rewriting it to a space
    would silently replace a letter with a blank in every copy, and nothing on the page would move.

The second case is the mutation: a rule that renames every width-bearing glyph makes it fail.
No engine binary, no corpus, no Chrome: the font is built in memory.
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


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def tiny_font() -> bytes:
    """Three glyphs: .notdef, an empty space, and a letter with a contour."""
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
    fb.setupNameTable({"familyName": "SpanGuard", "styleName": "Regular"})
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


def build(path: str, mark: bytes = b"200E") -> None:
    pdf = pikepdf.Pdf.new()
    desc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/SpanGuard"), "/Flags": 4,
        "/FontBBox": [0, 0, 1000, 1000], "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200,
        "/CapHeight": 700, "/StemV": 80, "/FontFile2": pdf.make_stream(tiny_font()),
    }))
    font = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type0"), "/BaseFont": pikepdf.Name("/SpanGuard"),
        "/Encoding": pikepdf.Name("/Identity-H"),
        "/DescendantFonts": pdf.make_indirect(pikepdf.Array([pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/CIDFontType2"),
            "/BaseFont": pikepdf.Name("/SpanGuard"),
            "/CIDSystemInfo": pikepdf.Dictionary({"/Registry": pikepdf.String("Adobe"),
                                                  "/Ordering": pikepdf.String("Identity"), "/Supplement": 0}),
            "/FontDescriptor": desc, "/DW": 600,
            "/W": pikepdf.Array([1, pikepdf.Array([250.0]), 2, pikepdf.Array([600.0])]),
        })])),
        "/ToUnicode": pdf.make_stream(cmap({1: "\u0020", 2: "\u0627"})),
    }))
    span = b"/Span<</ActualText <FEFF" + mark + b"> >> BDC\n<%s> Tj\nEMC\n"
    content = (b"BT\n/F1 12 Tf\n1 0 0 -1 72 700 Tm\n"
               + span % b"0001" + b"40 0 Td\n" + span % b"0002" + b"ET\n")
    page = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": [0, 0, 595, 842],
        "/Contents": pdf.make_stream(content),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font})})}))
    pages = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/Pages"),
                                                  "/Kids": pikepdf.Array([page]), "/Count": 1}))
    page["/Parent"] = pages
    pdf.Root["/Pages"] = pages
    pdf.save(path)


def mapping_of(path: str) -> dict[str, str]:
    with pikepdf.open(path) as pdf:
        src = pdf.pages[0]["/Resources"]["/Font"]["/F1"]["/ToUnicode"].read_bytes().decode("latin-1")
    return dict(re.findall(r"<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]{4})>", src))


def main() -> int:
    tmp = os.path.join(os.environ.get("TMPDIR", tempfile.gettempdir()), "f2b-span-guard")
    os.makedirs(tmp, exist_ok=True)
    src, dst = os.path.join(tmp, "spans.pdf"), os.path.join(tmp, "spans.out.pdf")
    build(src)
    stats = fix_text_layer.process(src, dst, strict_widths=True)
    got = mapping_of(dst)
    check("space-inside-a-mark-span-becomes-a-space", got.get("0001") == "0020",
          f"CID 1 maps to {got.get('0001')!r}, expected '0020'")
    check("letter-inside-a-mark-span-keeps-its-own-text", got.get("0002") != "0020",
          f"CID 2 maps to {got.get('0002')!r}; a drawn letter must never be renamed to a space")
    check("the-refusal-is-counted", stats.get("mark_on_drawn_glyph", 0) == 1,
          f"stats: {dict(stats)}")
    check("an-lrm-span-adds-no-mark", stats.get("source_marks", 0) == 0, f"stats: {dict(stats)}")

    # `&rlm;` in the source: Chrome draws a space for it. The space stays, and the mark comes back beside it.
    build(src, b"200F")
    stats = fix_text_layer.process(src, dst, strict_widths=True)
    got = mapping_of(dst)
    marks = [cid for cid, uni in got.items() if uni == "200F" and cid not in ("0001", "0002")]
    with pikepdf.open(dst) as pdf:
        shows = re.findall(r"<([0-9A-Fa-f]{4})> Tj", pdf.pages[0].Contents.read_bytes().decode("latin-1"))
    check("an-rlm-span-keeps-its-space", got.get("0001") == "0020", f"CID 1 maps to {got.get('0001')!r}")
    check("an-rlm-span-gets-its-mark-back", len(marks) == 1 and stats.get("source_marks", 0) == 1,
          f"mark CIDs: {marks}; stats: {dict(stats)}")
    check("the-mark-is-shown-right-before-the-space",
          len(marks) == 1 and [s.upper() for s in shows[:2]] == [marks[0].upper(), "0001"], f"shows: {shows}")
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
