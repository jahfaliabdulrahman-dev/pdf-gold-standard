#!/usr/bin/env python3
"""The lam-alef copy is decided by the PEN, not by the line origin.

`Td` is measured from the start of the current line (ISO 32000-1 Table 108); a text-showing operator moves
only the pen (Table 109). Chrome writes a `Td` per glyph only where the glyph is not already at the pen, so a
lam-alef span that follows its neighbour with no `Td` is drawn AHEAD of the line origin by that neighbour's
width. The rewriter writes `Td` too, so it must add the pen to every offset it computes for the cluster —
otherwise the invisible lam lands inside the previous letter's cell and PDFium, which orders a line's shows by
`GetPos().x`, puts the lam in the buffer before the alef and the RTL reversal swaps them.

Every place the pen is consumed has a page and a mutation, because a fix that is only threaded through ONE of
the three `letters_plan` call sites leaves the other two broken and green:

  1. `letters_plan`       a glyph that stands for several letters, alone          (single)
  2. `split_in_cluster`   the same, drawn in ONE `Tj` beside mark glyphs           (cluster)
  3. `split_multi`        the same, drawn in its own `Tj` after mark glyphs        (multi)

The mutation makes `pen_offsets` answer «the line origin» for every show — byte for byte what 0041e93 did — and
each of the three pages must then copy the pair the wrong way round. No Chrome, no corpus: the font is built in
memory. The refusals are exercised too: a render mode the passes do not model, character spacing the pen cannot
add, and a show the pen pass never saw must each stop the build by name instead of guessing.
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


def tiny_font(with_mark: bool = False) -> bytes:
    """The fixture face. Without `with_mark`: .notdef, an empty space, a letter, a two-letter ligature and a
    four-letter one — the face the single-glyph and «الله» pages use. With it, a sixth zero-width mark glyph,
    which a mark cluster needs and which the ligature pages must not see (a zero-width glyph is a poor
    companion: two glyphs at one x are the fake bold PDFium drops)."""
    def box() -> object:
        pen = TTGlyphPen(None)
        for x, y in ((0, 0), (500, 0), (500, 700), (0, 700)):
            pen.lineTo((x, y)) if (x, y) != (0, 0) else pen.moveTo((x, y))
        pen.closePath()
        return pen.glyph()          # a pen answers `glyph()` once: a second call returns an EMPTY outline,
                                    # and an empty drawn glyph is dropped by every reader (measured)
    empty = TTGlyphPen(None).glyph()
    fb = FontBuilder(1000, isTTF=True)
    order = [".notdef", "space", "letter", "ligature", "lilam"] + (["mark"] if with_mark else [])
    metrics = {".notdef": (600, 0), "space": (250, 0), "letter": (NEIGHBOUR, 0),
               "ligature": (LIGATURE, 0), "lilam": (900, 0)}
    glyf = {".notdef": empty, "space": empty, "letter": box(), "ligature": box(), "lilam": box()}
    if with_mark:
        metrics["mark"] = (0, 0)
        glyf["mark"] = box()
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({0x20: "space", 0x41: "letter"})
    fb.setupGlyf(glyf)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "PenGuard", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    out = io.BytesIO()
    fb.save(out)
    return out.getvalue()


def cmap(mapping: dict[int, str]) -> bytes:
    body = "".join(f"<{cid:04X}> <{''.join('%04X' % ord(c) for c in text)}>\n" for cid, text in mapping.items())
    return ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CMapName /T def 1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            f"{len(mapping)} beginbfchar\n{body}endbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end\n").encode("latin-1")


def page(path: str, content: bytes, ligature_text: str = "\u0627", with_mark: bool = False) -> None:
    """One page with the fixture font. `ligature_text` is what the FONT says glyph 3 is — a real Chrome subset
    names the letters of its own ligature, so the cluster paths read the base from the map, not from ActualText."""
    pdf = pikepdf.Pdf.new()
    desc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/PenGuard"), "/Flags": 4,
        "/FontBBox": [0, 0, 1000, 1000], "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200,
        "/CapHeight": 700, "/StemV": 80, "/FontFile2": pdf.make_stream(tiny_font(with_mark)),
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
                                 3, pikepdf.Array([float(LIGATURE)]), 4, pikepdf.Array([900.0])]
                                + ([5, pikepdf.Array([0.0])] if with_mark else [])),
        })])),
        "/ToUnicode": pdf.make_stream(cmap({1: "\u0020", 2: "A", 3: ligature_text, 4: "\u0627",
                                            **({5: "\u064e"} if with_mark else {})})),
    }))
    # The neighbour is drawn at the line origin, the span follows it with NO Td (Chrome's own shape: the glyph
    # is already at the pen), and the last letter is placed by a Td from the line origin — so a plan that
    # measures from the line origin lands where these tests can see it.
    body = (b"BT\n/F1 12 Tf\n1 0 0 -1 72 700 Tm\n<0002> Tj\n" + content + b"28 0 Td <0002> Tj\nET\n")
    pg = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": [0, 0, 595, 842],
        "/Contents": pdf.make_stream(body),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font})})}))
    pages = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/Pages"),
                                                  "/Kids": pikepdf.Array([pg]), "/Count": 1}))
    pg["/Parent"] = pages
    pdf.Root["/Pages"] = pages
    pdf.save(path)


def span(actual: str, body: bytes) -> bytes:
    return (b"/Span<</ActualText <FEFF" + actual.encode("utf-16-be").hex().upper().encode() + b"> >> BDC\n"
            + body + b"EMC\n")


def copied(path: str) -> str:
    """What PDFium hands back for the page, without the invisible controls the layer is allowed to add."""
    import pypdfium2 as pdfium

    text = pdfium.PdfDocument(path)[0].get_textpage().get_text_range()
    return "".join(ch for ch in text if ch.isprintable() and ch not in "\u200b\u200e\u200f\u2060")


def glyph_x(path: str, cid: str = "0003") -> float:
    """Absolute x of the show that draws `cid`, read from the stream this writer wrote.

    The pen is the property under test on the mark-cluster paths: a synthetic mark cluster copies its pair in an
    order `main` produces identically (`Aاَل`), so a copy assertion there would prove nothing about this change.
    The DRAWN glyph has to sit at the pen (634/1000 x 12 = 7.608 pt past the line origin) when the plan is right,
    and at the line origin when the pen is the mutation.
    """
    with pikepdf.open(path) as pdf:
        data = pdf.pages[0]["/Contents"].read_bytes()
    x = 0.0
    for m in re.finditer(rb"1 0 0 -1 ([\d.]+) [\d.]+ Tm|(-?[\d.]+) (-?[\d.]+) Td"
                         rb"|<([0-9A-Fa-f]+)>\s*Tj", data):
        if m.group(1):
            x = float(m.group(1))
        elif m.group(2):
            x += float(m.group(2))
        elif m.group(4) and m.group(4).decode().upper().startswith(cid):
            return round(x, 3)
    raise AssertionError(f"no show of cid {cid} in the stream")


def pixels(path: str) -> bytes:
    import pypdfium2 as pdfium

    return pdfium.PdfDocument(path)[0].render(scale=150 / 72).to_pil().tobytes()


class _LineOrigin(dict):
    """The mutation: every show answers «the line origin» — byte for byte what 0041e93 computed."""

    def __contains__(self, _key) -> bool: return True
    def __getitem__(self, _key) -> float: return 0.0
    def get(self, _key, _default=None) -> float: return 0.0


def with_line_origin(fn, *args, **kwargs):
    real = fix_text_layer.pen_offsets
    fix_text_layer.pen_offsets = lambda *_a, **_k: _LineOrigin()
    try:
        return fn(*args, **kwargs)
    finally:
        fix_text_layer.pen_offsets = real


def main() -> int:
    tmp = os.path.join(os.environ.get("TMPDIR", tempfile.gettempdir()), "f2b-ligature-pen")
    os.makedirs(tmp, exist_ok=True)
    src, dst = os.path.join(tmp, "lig.pdf"), os.path.join(tmp, "lig.out.pdf")
    lam_alef = "\u0644\u0627"          # the pair, in the order it must be COPIED (lam first, logical order)

    # 1 · one glyph for the pair, alone in the line
    page(src, span(lam_alef, b"<0003> Tj\n"))
    fix_text_layer.process(src, dst, strict_widths=True)
    got = copied(dst)
    check("the-ligature-copies-lam-then-alef", f"A{lam_alef}" in got and "A\u0627\u0644" not in got,
          f"copied {got!r}: expected 'Aلا' (lam first), never 'Aال'")
    check("the-page-is-identical-to-the-pixel", pixels(src) == pixels(dst),
          "a rendered pixel moved: the split must only move invisible copies")
    with_line_origin(fix_text_layer.process, src, dst, strict_widths=True)
    mutated = copied(dst)
    check("without-the-pen-the-single-copy-is-wrong",
          "A\u0627\u0644" in mutated and f"A{lam_alef}" not in mutated,
          f"the mutation was not caught: copied {mutated!r}; a test the defect cannot fail proves nothing")

    # 2 · the pair plus a mark, drawn in ONE Tj (`split_in_cluster`)
    cluster = os.path.join(tmp, "cluster.pdf")
    page(cluster, span("\u0644\u064e\u0627", b"<00050003> Tj\n"), ligature_text=lam_alef, with_mark=True)
    pen = round(NEIGHBOUR / 1000 * 12, 3)          # the neighbour advances the pen by 7.608 pt at 12 pt
    fix_text_layer.process(cluster, dst, strict_widths=True)
    check("a-cluster-in-one-tj-is-placed-at-the-pen", glyph_x(dst) == 72 + pen,
          f"the ligature sits at {glyph_x(dst)}, not at the pen {72 + pen}: split_in_cluster did not get it")
    check("the-cluster-page-is-identical-to-the-pixel", pixels(cluster) == pixels(dst),
          "a rendered pixel moved on the cluster page")
    with_line_origin(fix_text_layer.process, cluster, dst, strict_widths=True)
    check("without-the-pen-the-cluster-moves-to-the-line-origin", glyph_x(dst) == 72.0,
          f"the mutation was not caught on the cluster path: the ligature sits at {glyph_x(dst)}")

    # 3 · the pair after a mark in its own Tj (`split_multi`)
    multi = os.path.join(tmp, "multi.pdf")
    page(multi, span("\u0644\u064e\u0627", b"<0005> Tj\n<0003> Tj\n"), ligature_text=lam_alef, with_mark=True)
    fix_text_layer.process(multi, dst, strict_widths=True)
    check("a-cluster-across-shows-is-placed-at-the-pen", glyph_x(dst) == 72 + pen,
          f"the ligature sits at {glyph_x(dst)}, not at the pen {72 + pen}: split_multi did not get it")
    with_line_origin(fix_text_layer.process, multi, dst, strict_widths=True)
    check("without-the-pen-the-multi-moves-to-the-line-origin", glyph_x(dst) == 72.0,
          f"the mutation was not caught on the multi path: the ligature sits at {glyph_x(dst)}")

    # 4 · «الله» drawn as ONE glyph: two of its four letters are the same, so the plan needs two different glyph
    # ids for them — the shape where a reader's duplicate filter (same code, near position) could drop one.
    lilam = "\u0627\u0644\u0644\u0647"
    three = os.path.join(tmp, "lilam.pdf")
    page(three, span(lilam, b"<0004> Tj\n"))
    fix_text_layer.process(three, dst, strict_widths=True)
    copied_three = copied(dst)
    check("a-four-letter-glyph-keeps-both-lams", lilam in copied_three,
          f"copied {copied_three!r}: expected 'الله'")
    check("the-four-letter-page-is-identical-to-the-pixel", pixels(three) == pixels(dst),
          "a rendered pixel moved on the four-letter page")

    # 5 · the refusals: a guess must stop the build by name, never land an invisible copy somewhere plausible.
    def refuses(name: str, content: bytes, needle: str) -> None:
        path = os.path.join(tmp, name + ".pdf")
        page(path, content)
        try:
            fix_text_layer.process(path, dst, strict_widths=True)
        except RuntimeError as exc:
            check(f"{name}-is-refused", needle in str(exc), f"refused for another reason: {exc}")
        else:
            check(f"{name}-is-refused", False, "the build went through: a guess was written")

    refuses("refuses-mode-2", b"2 Tr\n" + span(lam_alef, b"<0003> Tj\n"), "render mode 2")
    refuses("refuses-character-spacing", b"1 Tc\n" + span(lam_alef, b"<0003> Tj\n"), "character spacing")
    refuses("refuses-a-show-it-cannot-place", span(lam_alef, b"(A) Tj\n"), "literal string")

    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
