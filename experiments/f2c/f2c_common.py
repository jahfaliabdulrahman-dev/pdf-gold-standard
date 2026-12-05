"""Shared mechanics for the F2C Phase-A probe.

The probe is deliberately small and isolated: it reads a finished invoice, finds the two
seller-name line blocks, and rewrites ONLY those blocks. Nothing here is imported by the
product, and no production file is edited.

The facts this module encodes are measured, not assumed:
  · a CPDF_TextObject is one show operator, and its position is the text position at that show
    (PDFium chromium/8149: cpdf_streamcontentparser.cpp:1315-1373, 1389-1446);
  · the text page inserts objects sorted by GetPos().x (cpdf_textpage.cpp:949-959);
  · the line buffer gets ONE bidi decision (fx_bidi.cpp:79-106; cpdf_textpage.cpp:853-889).

The probe therefore changes what can be changed without moving ink: the ORDER of the objects
(the buffer's order) and, for Lever 2, the logical replacement text.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

import pikepdf
import pypdfium2 as pdfium

BLOCK_RE = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TOK = re.compile(
    rb"/(F\d+)\s+([\d.]+)\s+Tf|1 0 0 -1 ([\d.]+) ([\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
    rb"|3 Tr|0 Tr|(<[0-9A-Fa-f]+>) Tj|/ReversedChars BMC|EMC"
)

#: The clone font that maps the empty GID 0x0001 to U+200E. The original F4 maps no code to
#: U+200E; cloning is the smallest change that gives the anchor a standard name without touching
#: any code the visible text uses.
ANCHOR_CODE = 0x0001
ANCHOR_UNICODE = 0x200E
ANCHOR_FONT = "/FA"
#: Anchor spacing. It must be >= 0.07 em: ProcessTextObjectItems drops a repeat of the same
#: code+font within 0.07*font_size of the previous one (cpdf_textpage.cpp:1464-1485).
ANCHOR_EM = 0.5


@dataclass
class Glyph:
    x: float
    y: float
    code: int
    font: str
    size: float
    tr: int
    rev: bool
    ch: str


def widths(font) -> tuple[dict[int, float], float]:
    """(code -> width, /DW). A missing code is /DW in a Type0 font."""
    desc = font["/DescendantFonts"][0]
    dw = float(desc.get("/DW", 1000))
    out: dict[int, float] = {}
    W = desc["/W"]
    i = 0
    while i < len(W):
        first = int(W[i])
        nxt = W[i + 1]
        if isinstance(nxt, pikepdf.Array):
            for k, w in enumerate(nxt):
                out[first + k] = float(w)
            i += 2
        else:
            last = int(nxt)
            w = float(W[i + 2])
            for c in range(first, last + 1):
                out[c] = w
            i += 3
    return out, dw


def unicode_map(font) -> dict[int, str]:
    data = font["/ToUnicode"].read_bytes().decode("latin-1")
    table: dict[int, str] = {}
    for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", data):
        table[int(src, 16)] = "".join(chr(int(dst[i:i + 4], 16)) for i in range(0, len(dst), 4))
    return table


class PageFonts:
    """The page's font resources, parsed once: widths and ToUnicode per resource name."""

    def __init__(self, page):
        self.page = page
        self._widths: dict[str, tuple[dict[int, float], float]] = {}
        self._unicode: dict[str, dict[int, str]] = {}
        self.names = [str(k) for k in page["/Resources"]["/Font"].keys()]

    def font(self, name: str):
        return self.page["/Resources"]["/Font"][name]

    def widths(self, name: str):
        if name not in self._widths:
            self._widths[name] = widths(self.font(name))
        return self._widths[name]

    def unicode(self, name: str):
        if name not in self._unicode:
            self._unicode[name] = unicode_map(self.font(name))
        return self._unicode[name]


def glyphs_in_block(block: bytes, fonts: PageFonts) -> list[Glyph]:
    """Every drawn glyph in one BT...ET, with its pen position inside the block's text space."""
    out: list[Glyph] = []
    x = y = 0.0
    font: str | None = None
    size = 0.0
    tr = 0
    rev = False
    for t in TOK.finditer(block):
        if t.group(1):
            font = "/" + t.group(1).decode()
            size = float(t.group(2))
        elif t.group(3):
            x, y = float(t.group(3)), float(t.group(4))
        elif t.group(5):
            x += float(t.group(5))
            y += float(t.group(6))
        elif t.group(0) == b"3 Tr":
            tr = 3
        elif t.group(0) == b"0 Tr":
            tr = 0
        elif t.group(0) == b"/ReversedChars BMC":
            rev = True
        elif t.group(0) == b"EMC":
            rev = False
        elif t.group(7):
            if font is None:
                raise RuntimeError("a show before any Tf: the block cannot be attributed to a font")
            w, dw = fonts.widths(font)
            umap = fonts.unicode(font)
            h = t.group(7)[1:-1].decode()
            pen = x
            for i in range(0, len(h), 4):
                code = int(h[i:i + 4], 16)
                out.append(Glyph(pen, y, code, font, size, tr, rev, umap.get(code, "")))
                pen += w.get(code, dw) * size / 1000.0
    return out


def block_text(glyphs: list[Glyph]) -> str:
    return "".join(g.ch for g in glyphs)


def find_seller_blocks(page, fonts: PageFonts) -> list[tuple[int, re.Match, list[Glyph]]]:
    """The two blocks that print the seller name, header first.

    A seller line is the only place that prints `Test` + `Company` + the Arabic seller word;
    the address lines carry `Test Street`/`Test District` and no `Company`.
    """
    raw = page["/Contents"].read_bytes()
    out = []
    for i, m in enumerate(BLOCK_RE.finditer(raw)):
        glyphs = glyphs_in_block(m.group(0), fonts)
        text = block_text(glyphs)
        if "Test" in text and "Company" in text and ("شركة" in text or "ةكرش" in text):
            out.append((i, m, glyphs))
    if len(out) != 2:
        raise RuntimeError(f"expected two seller-name blocks, found {len(out)}: "
                           f"{[(i, block_text(g)[:60]) for i, _m, g in out]}")
    return sorted(out, key=lambda row: min(g.y for g in row[2]))


def pdfium_version() -> str:
    return str(getattr(pdfium, "PDFIUM_INFO", "unknown"))


def render_sha(path: str) -> list[str]:
    """The 150 dpi page hashes — the same definition as scripts/render_sha.py."""
    doc = pdfium.PdfDocument(path)
    try:
        return [hashlib.sha256(page.render(scale=150 / 72).to_pil().tobytes()).hexdigest() for page in doc]
    finally:
        doc.close()


def pdfium_text(path: str) -> str:
    doc = pdfium.PdfDocument(path)
    try:
        page = doc[0]
        try:
            textpage = page.get_textpage()
            try:
                return textpage.get_text_range()
            finally:
                textpage.close()
        finally:
            page.close()
    finally:
        doc.close()


def clone_anchor_font(pdf, page, source: str = "/F4") -> None:
    """Add /FA: the same font program and widths as `source`, with GID 0x0001 -> U+200E.

    GID 0x0001 is empty (no contours) and its /W entry is 0 in both Plex faces; the assertion is
    here because a nonzero anchor would move the first visible glyph even when the TJ number is
    computed from the same width.
    """
    font = page["/Resources"]["/Font"][source]
    w, dw = widths(font)
    if w.get(ANCHOR_CODE, dw) != 0:
        raise RuntimeError(f"{source}: GID {ANCHOR_CODE:#06x} has width {w.get(ANCHOR_CODE, dw)}, not 0")
    if ANCHOR_CODE in unicode_map(font):
        raise RuntimeError(f"{source}: GID {ANCHOR_CODE:#06x} already has a ToUnicode entry")
    clone = pdf.make_indirect(pikepdf.Dictionary(font))
    tu = font["/ToUnicode"].read_bytes().decode("latin-1")
    tu = tu.replace("endcmap", f"1 beginbfchar\n<{ANCHOR_CODE:04X}> <{ANCHOR_UNICODE:04X}>\nendbfchar\nendcmap", 1)
    clone["/ToUnicode"] = pdf.make_stream(tu.encode("latin-1"))
    page["/Resources"]["/Font"][ANCHOR_FONT] = clone
