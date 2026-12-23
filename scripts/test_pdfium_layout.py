#!/usr/bin/env python3
"""The writer fits glyph advances to PDFium's two line-layout guesses (`pdfium_fit`).

Usage: python3 scripts/test_pdfium_layout.py [built.pdf ...]

No Chrome: each page is written here in Chrome's stream shape, with a font built in memory. Every page is read by
PDFium twice — as the writer ships it, and with the fit switched off — so the defect each case stands for is shown
to be there, and shown to be gone:

  1. a merged glyph of 1426 units beside a space of 236: PDFium asks for 237.7 and pastes the two words
  2. a list number on a line with a raised mark: PDFium cuts the line and puts the number inside the sentence

Nothing may move: the fitted page renders pixel for pixel like the page it was written from. A finished document
given on the command line is measured too: no word space in it is one PDFium cannot read.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile

import pikepdf
import pypdfium2 as pdfium
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
sys.path.insert(0, HERE)

import fix_text_layer  # noqa: E402
import pdfium_fit  # noqa: E402
from conformance import pdfium_layout  # noqa: E402
from conformance.cmap import parse_tu  # noqa: E402

FAILS: list[str] = []
SIZE = 12.0
#: CID -> (advance in thousandths, text). 1 is the blank glyph mapped to the space.
GLYPHS = {1: (236.0, " "), 2: (500.0, "\u0628"), 3: (1426.0, "\u0635"), 4: (500.0, "\u064a"),
          5: (300.0, "\u0663"), 6: (0.0, "\u064e"), 7: (500.0, "\u0644")}
#: a mark as Chrome draws it: no advance, and ink ABOVE its own origin — so a mark under a line has its origin far
#: below the baseline (a kasratan measured in the report: origin 0.75 em under, ink 0.25 em under)
MARK_BOX = (250, 500)


def check(name: str, ok: bool, detail: object = "") -> None:
    print((("PASS " if ok else "FAIL ") + name) + (f" - {detail}" if detail != "" and not ok else ""))
    if not ok:
        FAILS.append(name)


def font_bytes() -> bytes:
    def box(width, low=0, high=600):
        right = max(160, int(width) - 20)
        pen = TTGlyphPen(None)
        pen.moveTo((20, low)); pen.lineTo((right, low))
        pen.lineTo((right, high)); pen.lineTo((20, high)); pen.closePath()
        return pen.glyph()

    order = [".notdef", "space"] + ["g%d" % cid for cid in sorted(GLYPHS) if cid > 1]
    widths = [600] + [int(GLYPHS[cid][0]) for cid in sorted(GLYPHS)]
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({0x20: "space"})
    empty = TTGlyphPen(None).glyph()
    builder.setupGlyf({name: (empty if i < 2 else box(widths[i], *(MARK_BOX if name == "g6" else (0, 600))))
                       for i, name in enumerate(order)})
    builder.setupHorizontalMetrics({name: (widths[i], 0 if i < 2 else 20) for i, name in enumerate(order)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "LayoutGuard", "styleName": "Regular"})
    builder.setupOS2()
    builder.setupPost()
    out = io.BytesIO()
    builder.save(out)
    return out.getvalue()


def write_page(path: str, content: bytes) -> None:
    pdf = pikepdf.Pdf.new()
    descriptor = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/FontDescriptor"), FontName=pikepdf.Name("/LayoutGuard"), Flags=4,
        FontBBox=[0, 0, 1500, 1000], ItalicAngle=0, Ascent=800, Descent=-200, CapHeight=700, StemV=80,
        FontFile2=pdf.make_stream(font_bytes())))
    body = "".join("<%04X> <%04X>\n" % (cid, ord(text)) for cid, (_w, text) in sorted(GLYPHS.items()))
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n/CMapName /T def 1 "
            "begincodespacerange <0000> <FFFF> endcodespacerange\n%d beginbfchar\n%sendbfchar\nendcmap "
            "CMapName currentdict /CMap defineresource pop end end\n" % (len(GLYPHS), body)).encode()
    widths = pikepdf.Array()
    for cid, (advance, _text) in sorted(GLYPHS.items()):
        widths.append(cid)
        widths.append(pikepdf.Array([advance]))
    descendant = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/Font"), Subtype=pikepdf.Name("/CIDFontType2"), BaseFont=pikepdf.Name("/LayoutGuard"),
        CIDSystemInfo=pikepdf.Dictionary(Registry=pikepdf.String("Adobe"), Ordering=pikepdf.String("Identity"),
                                         Supplement=0),
        FontDescriptor=descriptor, DW=600, W=widths))
    font = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/Font"), Subtype=pikepdf.Name("/Type0"), BaseFont=pikepdf.Name("/LayoutGuard"),
        Encoding=pikepdf.Name("/Identity-H"), DescendantFonts=pikepdf.Array([descendant]),
        ToUnicode=pdf.make_stream(cmap)))
    pdf.add_blank_page(page_size=(595, 842))
    page = pdf.pages[0]
    page.Contents = pdf.make_stream(b"q\n1 0 0 -1 0 842 cm\n" + content + b"Q\n")
    page.Resources = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
    pdf.save(path)


def shows(*items: tuple, hidden: tuple[int, ...] = ()) -> bytes:
    """One BT block: (cid or (cid, cid, …), x, y) in stream order, each show placed by a `Td` from the line origin."""
    out, origin = [b"BT\n/F1 %d Tf\n1 0 0 -1 0 0 Tm\n" % SIZE], (0.0, 0.0)
    for index, (cid, x, y) in enumerate(items):
        out.append(b"%.6f %.6f Td " % (x - origin[0], -(y - origin[1])))
        origin = (x, y)
        codes = cid if isinstance(cid, tuple) else (cid,)
        out.append((b"3 Tr " if index in hidden else b"") + b"<%s> Tj" % b"".join(b"%04X" % c for c in codes)
                   + (b" 0 Tr\n" if index in hidden else b"\n"))
    return b"".join(out) + b"ET\n"


def advance(cid: int) -> float:
    return GLYPHS[cid][0] * SIZE / 1000


def hoisted(x: float, y: float) -> bytes:
    """A mark as the writer paints it: a text object of its own, under an ActualText of a tab (PDFium reads none
    of its characters, and still measures the line against it)."""
    return b"/Span <</ActualText <FEFF0009>>> BDC\n" + shows((6, x, y)) + b"EMC\n"


def read(path: str) -> str:
    text = pdfium.PdfDocument(path)[0].get_textpage().get_text_range()
    return "".join(ch for ch in text if ch not in "\u200b\u200e\u200f\u2060\r\n")


def pixels(path: str) -> bytes:
    return pdfium.PdfDocument(path)[0].render(scale=4).to_pil().tobytes()


def written(folder: str, name: str, content: bytes, fit: bool) -> str:
    source, out = os.path.join(folder, name + ".pdf"), os.path.join(folder, "%s-%s.pdf" % (name, fit))
    write_page(source, content)
    real = fix_text_layer.fit_pdfium_layout
    if not fit:
        fix_text_layer.fit_pdfium_layout = lambda data, *_args: data
    try:
        fix_text_layer.process(source, out, strict_widths=True)
    finally:
        fix_text_layer.fit_pdfium_layout = real
    return out


def rules() -> None:
    thresholds = [pdfium_layout.normalize_threshold(w) for w in (399, 400, 700, 800, 1426)]
    check("NormalizeThreshold's four divisors", thresholds == [199.5, 100.0, 140.0, 800 / 6, 1426 / 6], thresholds)
    check("a merged glyph of 1426 units cannot be read beside a space of 236",
          not pdfium_layout.reads_a_space(236, 500, 1000, 1426, 1000)
          and pdfium_layout.reads_a_space(236, 500, 1000, 1286, 1000))
    widest = pdfium_layout.widest_that_reads(lambda _w: 236.0, lambda w: pdfium_layout.normalize_threshold(w),
                                             1426, 1286)
    check("the fitted width follows from the threshold: the largest that stays under the gap",
          widest == 1387 and pdfium_layout.normalize_threshold(widest) <= 236 * pdfium_layout.SPACE_MARGIN
          < pdfium_layout.normalize_threshold(widest + 1), widest)
    check("no width below the floor is offered",
          pdfium_layout.widest_that_reads(lambda _w: 236.0, pdfium_layout.normalize_threshold, 1426, 1400) is None)
    check("a mark 4 pt above a 3.6 pt glyph cuts the line, and does not once the glyph is 8 pt wide",
          pdfium_layout.cuts_line(4.0, 300, 12, 300, 12) and not pdfium_layout.cuts_line(4.0, 700, 12, 300, 12))


def word_space(folder: str) -> None:
    x, y = 100.0, 100.0
    lig = x + advance(2) * 2 + advance(1)
    # «ب ب» is the word on the left, then the space, then the merged glyph with its hidden last letter at its edge
    companion = lig + 1286 * SIZE / 1000
    content = shows((2, x, y), (2, x + advance(2), y), (1, x + 2 * advance(2), y), (3, lig, y), (4, companion, y),
                    hidden=(4,))
    off, on = written(folder, "space", content, False), written(folder, "space", content, True)
    check("without the fit PDFium pastes the two words", " " not in read(off), repr(read(off)))
    check("with it PDFium reads one space, between the words and nowhere else",
          read(on).split() == ["\u064a\u0635", "\u0628\u0628"], repr(read(on)))
    check("nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, "space.pdf")))
    with pikepdf.open(on) as pdf:
        font = pdf.pages[0].Resources.Font.F1
        widths = fix_text_layer.parse_w(font.DescendantFonts[0].W)
        narrowed = [w for cid, w in widths.items() if cid > max(GLYPHS) and 1286 <= w < 1426]
    check("the narrowed advance still reaches the hidden letter", len(narrowed) == 1, widths)
    check("its width in /W is the width in the font program (PDF/A 6.2.11.5)",
          not fix_text_layer.drawn_width_mismatches(on), fix_text_layer.drawn_width_mismatches(on))


def pen_is_kept(folder: str) -> None:
    """A glyph drawn at the pen, with no `Td` of its own, after a narrowed one."""
    x, y = 100.0, 100.0
    lig = x + advance(2) + advance(1)
    content = (b"BT\n/F1 %d Tf\n1 0 0 -1 0 0 Tm\n%.6f %.6f Td <0002> Tj\n%.6f 0 Td <0001> Tj\n%.6f 0 Td <0003> Tj\n"
               b"<0004> Tj\n30 0 Td <0002> Tj\nET\n" % (SIZE, x, -y, advance(2), advance(1)))
    off, on = written(folder, "pen", content, False), written(folder, "pen", content, True)
    check("the glyph after the narrowed one has no Td of its own, and the fit did narrow",
          (len(read(off).split()), len(read(on).split())) == (2, 3) and lig > x, repr((read(off), read(on))))
    check("the narrowed glyph leaves every later glyph where it was (pixels)",
          pixels(on) == pixels(os.path.join(folder, "pen.pdf")))


def list_number(folder: str) -> None:
    x, y = 100.0, 100.0
    letters = [x + i * advance(7) for i in range(4)]
    number = letters[-1] + advance(7) + 8
    sentence = shows(*[(7, at, y) for at in letters])
    # the stream's order: the number (its own element), the mark hoisted out of the line, the sentence. A mark
    # above its letter, and one under it — whose origin is farther from the baseline than LINE_BAND
    for name, depth in (("above", -2.4), ("below", 9.0)):
        content = shows((5, number, y)) + hoisted(letters[1], y + depth) + sentence
        off, on = written(folder, name, content, False), written(folder, name, content, True)
        check("a mark %s the line: without the fit the number is not the first thing read" % name,
              not read(off).startswith("\u0663"), repr(read(off)))
        check("...and with it the number opens its line", read(on).startswith("\u0663"), repr(read(on)))
        check("...the sentence is read whole, right after it", read(on).replace(" ", "") == "\u0663" + "\u0644" * 4,
              repr(read(on)))
        check("...and nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, name + ".pdf")))


def narrowed_or_widened(path: str) -> list[float]:
    """The /W entries the writer added: empty when the fit changed no advance."""
    with pikepdf.open(path) as pdf:
        font = pdf.pages[0].Resources.Font.F1
        widths = fix_text_layer.parse_w(font.DescendantFonts[0].W)
    return [w for cid, w in widths.items() if cid > max(GLYPHS)]


def two_glyph_shows(folder: str) -> None:
    """PDFium measures a text object by its first and last glyph, and an object may hold several glyphs."""
    x, y = 100.0, 100.0
    lig = x + 2 * advance(2) + advance(1)
    right = shows((2, x, y), (2, x + advance(2), y), (1, x + 2 * advance(2), y), ((3, 2), lig, y))
    space = x + advance(2) + advance(3)
    left = shows(((2, 3), x, y), (1, space, y), (2, space + advance(1), y))
    for name, content, side in (("right", right, "first"), ("left", left, "last")):
        off, on = written(folder, "two-" + name, content, False), written(folder, "two-" + name, content, True)
        check("the wide glyph is the %s of a two-glyph show: pasted without the fit" % side, " " not in read(off),
              repr(read(off)))
        check("...and read as two words with it", len(read(on).split()) == 2, repr(read(on)))
        check("...with nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, "two-%s.pdf" % name)))


def split_show_keeps_its_end(folder: str) -> None:
    """A tight space on BOTH sides of one two-glyph show: narrowing its first glyph (a split) must not move where the
    show ends, or the second space is measured from the wrong place and left pasted."""
    x, y = 100.0, 100.0
    middle = x + advance(2) + advance(1)
    second = middle + 2 * advance(3)
    content = shows((2, x, y), (1, x + advance(2), y), ((3, 3), middle, y), (1, second, y),
                    (5, second + advance(1), y))
    off, on = written(folder, "split", content, False), written(folder, "split", content, True)
    check("two tight spaces around a two-glyph show: pasted without the fit", " " not in read(off), repr(read(off)))
    check("...and both read with it", len(read(on).split()) == 3, repr(read(on)))
    check("...with nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, "split.pdf")))


def marks_are_not_neighbours(folder: str) -> None:
    """A mark over the gap, or one of the line above, is no end of a word."""
    x, y = 100.0, 100.0
    gap_at = x + 2 * advance(2)
    lig = gap_at + advance(1)
    words = shows((2, x, y), (2, x + advance(2), y), (1, gap_at, y), (3, lig, y))
    for name, mark in (("over the gap", hoisted(gap_at + 1.0, y - 2.4)), ("of the line above", hoisted(gap_at, y - 6.0))):
        key = "mark-" + name.split()[0]
        on = written(folder, key, words + mark, True)
        check("a mark %s does not stop the space being fitted" % name, len(read(on).split()) == 2, repr(read(on)))
        check("...with nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, key + ".pdf")))


def columns_and_rotation(folder: str) -> None:
    x, y = 100.0, 100.0
    letters = [x + i * advance(7) for i in range(4)]
    number = letters[-1] + advance(7) + 8
    line = shows((5, number, y)) + hoisted(letters[1], y - 2.4) + shows(*[(7, at, y) for at in letters])
    other = shows(*[(7, at + 250, y) for at in letters])
    on = written(folder, "columns", line + other, True)
    check("text in another column at the same height does not disable the line fit",
          "\u0663" + "\u0644" * 4 in read(on).replace(" ", ""), repr(read(on)))
    check("...with nothing moved (pixels)", pixels(on) == pixels(os.path.join(folder, "columns.pdf")))
    turned = b"q\n0 1 -1 0 400 0 cm\n" + line + b"Q\n"
    on = written(folder, "rotated", turned, True)
    check("a rotated label is left as it is: no advance is changed", not narrowed_or_widened(on),
          narrowed_or_widened(on))


def names_are_not_operators() -> None:
    stream = b"/G-Q gs /A-BT Do /X-q sh /Y-ET gs"
    found = [m.group(8) for m in fix_text_layer.LAYOUT_TOK.finditer(stream) if m.group(8)]
    check("the layout walker reads no operator inside a name", not found, found)


class Finished:
    """What `layout_shows` needs of a font, read back from a finished file (its CIDs are no longer the glyphs)."""

    def __init__(self, font):
        descendant = font.DescendantFonts[0]
        self.width = fix_text_layer.parse_w(descendant.get("/W", []))
        self.dw = float(descendant.get("/DW", 1000))
        self.neww, self.map = {}, parse_tu(font.ToUnicode.read_bytes().decode("latin1"))
        self.tt = TTFont(io.BytesIO(descendant.FontDescriptor.FontFile2.read_bytes()), lazy=True)
        table = descendant.get("/CIDToGIDMap")
        raw = table.read_bytes() if isinstance(table, pikepdf.Stream) else b""
        self.gid = {cid: int.from_bytes(raw[2 * cid:2 * cid + 2], "big") for cid in range(len(raw) // 2)}

    def base(self, cid):
        return self.map.get(cid, "")


def unread_spaces(path: str) -> list[tuple[int, str, str]]:
    """(page, word end, word start) for every word space of a finished file PDFium cannot read."""
    found, states = [], {}
    with pikepdf.open(path) as pdf:
        for number, page in enumerate(pdf.pages, 1):
            fonts = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
            data = page.Contents.read_bytes()
            all_shows = fix_text_layer.layout_shows(
                fix_text_layer.mask_f5_separators(data), fonts,
                lambda font: states.setdefault(font.objgen, Finished(font)))
            ends = [s for s in all_shows if pdfium_fit.is_word_end(s)]
            for space in all_shows:
                if space["inked"] or space["text"] != " " or not space["upright"]:
                    continue
                left, right, _near = pdfium_fit.neighbours(space, ends)
                if left is None or right is None:
                    continue
                gap = right["x"] - left["end"]
                if (gap >= pdfium_layout.WORD_GAP * max(left["size"], right["size"])
                        and not pdfium_layout.reads_a_space(gap, left["last"], left["size"], right["first"],
                                                            right["size"])):
                    found.append((number, left["text"], right["text"]))
    return found


def main() -> int:
    rules()
    with tempfile.TemporaryDirectory(prefix="pdfium-layout-") as folder:
        word_space(folder)
        pen_is_kept(folder)
        list_number(folder)
        two_glyph_shows(folder)
        split_show_keeps_its_end(folder)
        marks_are_not_neighbours(folder)
        columns_and_rotation(folder)
    names_are_not_operators()
    for path in sys.argv[1:]:
        unread = unread_spaces(path)
        check("%s: no glyph beside a word space is over PDFium's threshold" % os.path.basename(path), not unread,
              unread[:6])
    if FAILS:
        print("\nPDFIUM LAYOUT FAILED — %s" % FAILS)
        return 1
    print("\nPDFIUM LAYOUT PASSED — spaces and line order are read, and nothing moved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
