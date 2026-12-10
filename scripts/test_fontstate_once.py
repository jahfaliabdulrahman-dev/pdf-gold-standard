#!/usr/bin/env python3
"""`FontState` is built exactly ONCE per font object inside one `process()` call — counted, never timed.

The defect this guards is a one-line spelling: `states.setdefault(F.objgen, FontState(F))`. Python evaluates
a `setdefault` default BEFORE looking the key up, so that line built a whole `FontState` — a `TTFont` load
plus a full `glyf` decompile — on EVERY call, then threw away every object but the first. Measured on the
one-page invoice: 1,709 constructions for three fonts.

The output never showed it (the identity proof lives beside the benchmark, not here), so the guard has to
watch the CONSTRUCTION, not the result and not the clock: a wall-clock assertion is flaky on CI and would
still pass on a fast machine with the defect in place. The fixture is two fonts with a repeated `Tf` per
show — Chrome's own shape — built in memory: no Chrome, no corpus, no engine.

`--module-dir DIR` runs the guard against a `fix_text_layer.py` other than `scripts/` — the way the guard's
own teeth are demonstrated: point it at the base commit's module (or a copy with the `setdefault` spelling
restored) and it must fail.
"""
from __future__ import annotations

import collections
import io
import os
import re
import shutil
import sys
import tempfile

import pikepdf
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

HERE = os.path.dirname(os.path.abspath(__file__))
MODULE_DIR = HERE
if "--module-dir" in sys.argv:
    MODULE_DIR = os.path.abspath(sys.argv[sys.argv.index("--module-dir") + 1])
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
sys.path.insert(0, MODULE_DIR)

import fix_text_layer  # noqa: E402

if os.path.dirname(os.path.abspath(fix_text_layer.__file__)) != MODULE_DIR:
    # A `--module-dir` that silently falls back to `scripts/` would make the mutant demonstration a no-op:
    # the guard would test the fixed module and "fail to fail" while looking green.
    raise SystemExit(f"imported {fix_text_layer.__file__}, not the module under test in {MODULE_DIR}")

FAILS: list[str] = []

#: Chrome repeats `Tf` before every show; three shows per font is the smallest shape the old spelling could
#: not survive (measured on this fixture: the pre-fix module builds 12 objects per font — four passes over the
#: stream, three `Tf` each — and keeps one). Kept explicit so a fixture edit cannot silence the guard.
TF_PER_FONT = 3


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def tiny_font() -> bytes:
    """One square glyph, one empty space, nothing else: enough for a Type0 font and a width table."""
    pen = TTGlyphPen(None)
    for x, y in ((0, 0), (400, 0), (400, 700), (0, 700)):
        pen.lineTo((x, y)) if (x, y) != (0, 0) else pen.moveTo((x, y))
    pen.closePath()
    empty = TTGlyphPen(None).glyph()
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder([".notdef", "space", "box"])
    builder.setupCharacterMap({0x20: "space", 0x41: "box"})
    builder.setupGlyf({".notdef": empty, "space": empty, "box": pen.glyph()})
    builder.setupHorizontalMetrics({".notdef": (500, 0), "space": (250, 0), "box": (400, 0)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "OnceGuard", "styleName": "Regular"})
    builder.setupOS2()
    builder.setupPost()
    out = io.BytesIO()
    builder.save(out)
    return out.getvalue()


def cmap_bytes() -> bytes:
    return ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            "/CMapName /T def 1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            "2 beginbfchar\n<0001> <0020>\n<0002> <0041>\nendbfchar\n"
            "endcmap CMapName currentdict /CMap defineresource pop end end\n").encode("latin-1")


def font_object(pdf: pikepdf.Pdf, to_unicode: bytes | None = None) -> pikepdf.Dictionary:
    desc = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/FontDescriptor"), "/FontName": pikepdf.Name("/OnceGuard"), "/Flags": 4,
        "/FontBBox": [0, 0, 1000, 1000], "/ItalicAngle": 0, "/Ascent": 800, "/Descent": -200,
        "/CapHeight": 700, "/StemV": 80, "/FontFile2": pdf.make_stream(tiny_font()),
    }))
    return pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/Type0"),
        "/BaseFont": pikepdf.Name("/OnceGuard"), "/Encoding": pikepdf.Name("/Identity-H"),
        "/DescendantFonts": pdf.make_indirect(pikepdf.Array([pikepdf.Dictionary({
            "/Type": pikepdf.Name("/Font"), "/Subtype": pikepdf.Name("/CIDFontType2"),
            "/BaseFont": pikepdf.Name("/OnceGuard"),
            "/CIDSystemInfo": pikepdf.Dictionary({"/Registry": pikepdf.String("Adobe"),
                                                  "/Ordering": pikepdf.String("Identity"), "/Supplement": 0}),
            "/FontDescriptor": desc, "/DW": 500,
            "/W": pikepdf.Array([1, pikepdf.Array([250.0]), 2, pikepdf.Array([400.0])]),
        })])),
        "/ToUnicode": pdf.make_stream(cmap_bytes() if to_unicode is None else to_unicode),
    }))


def fixture(path: str, bad_map: bool = False) -> bytes:
    """One page, two font objects, `TF_PER_FONT` `Tf` operators each — the repeated font selection Chrome writes."""
    pdf = pikepdf.Pdf.new()
    body = b"BT\n1 0 0 -1 72 700 Tm\n"
    for name in ("/F1", "/F2"):
        for index in range(TF_PER_FONT):
            body += (b"" if index == 0 else b"0 8 Td ") + name.encode() + b" 12 Tf <0002> Tj\n"
    body += b"ET\n"
    # A structural fault the parser names (a codespace range with no `endcodespacerange`) — not merely an
    # unreadable one: `process()` must refuse it, and the refusal must survive the get-then-insert.
    maps = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
            b"1 begincodespacerange\n<0000> <FFFF>\n"
            b"endcmap CMapName currentdict /CMap defineresource pop end end\n") if bad_map else None
    page = pdf.make_indirect(pikepdf.Dictionary({
        "/Type": pikepdf.Name("/Page"), "/MediaBox": [0, 0, 595, 842],
        "/Contents": pdf.make_stream(body),
        "/Resources": pikepdf.Dictionary({"/Font": pikepdf.Dictionary({"/F1": font_object(pdf, maps),
                                                                       "/F2": font_object(pdf, maps)})})}))
    pages = pdf.make_indirect(pikepdf.Dictionary({"/Type": pikepdf.Name("/Pages"),
                                                  "/Kids": pikepdf.Array([page]), "/Count": 1}))
    page["/Parent"] = pages
    pdf.Root["/Pages"] = pages
    pdf.save(path)
    return body


def main() -> int:
    print(f"module under test: {fix_text_layer.__file__}")
    tmp = tempfile.mkdtemp(prefix="fontstate-once-")
    try:
        src, dst = os.path.join(tmp, "two-fonts.pdf"), os.path.join(tmp, "two-fonts.out.pdf")
        body = fixture(src)
        check(f"the fixture carries {2 * TF_PER_FONT} Tf operators for 2 fonts",
              len(re.findall(rb"/F\d 12 Tf", body)) == 2 * TF_PER_FONT, str(body))

        real = fix_text_layer.FontState
        counts: collections.Counter = collections.Counter()

        def counted(font):
            counts[font.objgen] += 1
            return real(font)                 # the real object, built once per DISTINCT font after the fix

        setattr(fix_text_layer, "FontState", counted)   # a factory returning the real class; guarded below
        try:
            fix_text_layer.process(src, dst, strict_widths=True)
        finally:
            fix_text_layer.FontState = real

        check("the fixture exercised two font objects", len(counts) == 2,
              f"constructed for {dict(counts)}: the guard would pass without measuring anything")
        check("every font is built EXACTLY once in one process() call",
              bool(counts) and set(counts.values()) == {1},
              f"constructions per font {dict(counts)} — a `setdefault(key, FontState(F))` default builds one "
              f"per call to `st_of` (four passes over the stream, {TF_PER_FONT} Tf each = {4 * TF_PER_FONT} "
              f"here) and keeps only the first")

        # The other half of the contract, and the half a get-then-insert could quietly break: a map the
        # parser cannot read must still stop the build BY NAME. (Before the fix the raise also came from
        # every construction; after it, from the first one — the caller still sees CMapError either way.)
        bad = os.path.join(tmp, "bad-cmap.pdf")
        fixture(bad, bad_map=True)
        try:
            fix_text_layer.process(bad, dst, strict_widths=True)
        except fix_text_layer.CMapError as error:
            refused = "refusing to rewrite a font" in str(error)
            detail = str(error)
        else:
            refused, detail = False, "process() returned with an unreadable /ToUnicode"
        check("a /ToUnicode the parser cannot read still stops process() by name", refused, detail)
        print(f"\n{len(FAILS)} failure(s)")
        return 1 if FAILS else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
