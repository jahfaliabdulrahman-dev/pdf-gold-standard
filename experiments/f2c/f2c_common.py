"""Shared mechanics for the F2C Phase-A probe.

The probe is deliberately small and isolated: it reads a finished invoice, finds the two
seller-name line blocks, and rewrites ONLY those blocks. Nothing here is imported by the
product, and no production file is edited.

The facts this module encodes are measured, not assumed:
  · a CPDF_TextObject is one show operator, and its position is the text position at that show
    (PDFium chromium/8149: cpdf_streamcontentparser.cpp:1315-1373, 1389-1446);
  · the text page inserts objects sorted by GetPos().x (cpdf_textpage.cpp:949-959);
  · the line buffer gets ONE bidi decision (fx_bidi.cpp:79-106; cpdf_textpage.cpp:853-889).

It reuses the repository's canonical readers rather than growing second ones:
  · `conformance.cmap.parse_tu_report` for ToUnicode;
  · `fix_text_layer.parse_w` for /W;
  · `render_sha.page_hashes` for the 150 dpi pixel hash;
  · `invoice_text_measure.normalize` for the claim comparison;
  · `pikepdf.parse_content_stream` for the block's operators.
"""
from __future__ import annotations

import io
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium

PROJ = Path(__file__).resolve().parents[2]
for _p in (str(PROJ), str(PROJ / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from conformance.cmap import parse_tu_report  # noqa: E402
from fix_text_layer import parse_w  # noqa: E402
from invoice_text_measure import normalize  # noqa: E402
from render_sha import page_hashes  # noqa: E402

BLOCK_RE = re.compile(rb"BT\r?\n(?:(?!ET\r?\n).)*?ET\r?\n", re.S)

#: The clone font that carries the anchor. The original F4 maps no code to U+200E; cloning is
#: the smallest change that gives the anchor a standard name without touching a code the
#: visible text uses.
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


class UnsupportedContent(RuntimeError):
    """An operator the probe did not model. It is raised, never skipped silently."""


def widths(font) -> tuple[dict[int, float], float]:
    """(code -> width, /DW), from the repository's one /W reader."""
    desc = font["/DescendantFonts"][0]
    return parse_w(desc["/W"]), float(desc.get("/DW", 1000))


def unicode_map(font) -> dict[int, str]:
    """The repository's one ToUnicode reader. A failed parse is a named refusal, not `{}`."""
    report = parse_tu_report(font["/ToUnicode"].read_bytes().decode("latin-1"))
    if report.get("unparsable") or report.get("capped"):
        raise RuntimeError("ToUnicode is unparsable/capped: " + "; ".join(report.get("problems") or [])[:300])
    widths = report.get("codespace_widths") or []
    if widths and 2 not in widths:
        raise RuntimeError(f"ToUnicode codespace is not 2-byte: {widths}")
    return report["map"]


def content_bytes(page) -> bytes:
    """The page's content stream, or a named refusal for the multi-stream form this probe omits."""
    contents = page["/Contents"]
    if isinstance(contents, pikepdf.Array):
        raise UnsupportedContent("a /Contents array is outside this probe's measured scope")
    return contents.read_bytes()


def write_content(page, data: bytes) -> None:
    contents = page["/Contents"]
    if isinstance(contents, pikepdf.Array):
        raise UnsupportedContent("a /Contents array is outside this probe's measured scope")
    contents.write(data)


class PageFonts:
    """The page's font resources, parsed once: widths and ToUnicode per resource name."""

    def __init__(self, page):
        node = page
        while "/Resources" not in node and "/Parent" in node:
            node = node["/Parent"]
        self.resources = node["/Resources"]
        self._widths: dict[str, tuple[dict[int, float], float]] = {}
        self._unicode: dict[str, dict[int, str]] = {}

    def font(self, name: str):
        return self.resources["/Font"][name]

    def widths(self, name: str):
        if name not in self._widths:
            self._widths[name] = widths(self.font(name))
        return self._widths[name]

    def unicode(self, name: str):
        if name not in self._unicode:
            self._unicode[name] = unicode_map(self.font(name))
        return self._unicode[name]


def _font_program(font):
    """The embedded TrueType program of a Type0 font, for the empty-glyph check."""
    from fontTools.ttLib import TTFont

    desc = font["/DescendantFonts"][0]["/FontDescriptor"]
    data = desc["/FontFile2"].read_bytes()
    return TTFont(io.BytesIO(data))


def cid_to_gid(font, cid: int) -> int | None:
    """The GID a CID selects, via /CIDToGIDMap (a stream, not necessarily identity).

    `/F4` carries a /CIDToGIDMap stream: CID 1 -> GID 1 for this font, but the probe must not
    assume identity for another font. A missing/out-of-range entry is `None`, never 0.
    """
    desc = font["/DescendantFonts"][0]
    mapping = desc.get("/CIDToGIDMap", "/Identity")
    if isinstance(mapping, pikepdf.Name):
        return cid
    data = mapping.read_bytes()
    if len(data) < 2 * (cid + 1):
        return None
    return int.from_bytes(data[2 * cid:2 * cid + 2], "big")


def glyph_is_blank(font, cid: int) -> bool:
    """Empty outline and zero advance for the GID that this CID selects."""
    gid = cid_to_gid(font, cid)
    if gid is None or gid == 0:
        return False
    tt = _font_program(font)
    order = tt.getGlyphOrder()
    if gid >= len(order):
        return False
    glyph = tt["glyf"][order[gid]]
    if getattr(glyph, "numberOfContours", 0) != 0 or getattr(glyph, "components", None):
        return False
    return tt["hmtx"][order[gid]][0] == 0


def choose_anchor_code(font, used_codes: set[int]) -> int:
    """First CID that is blank, zero-width, unmapped in ToUnicode and unused by the block."""
    tt = _font_program(font)
    desc = font["/DescendantFonts"][0]
    cid_count = int(desc.get("/CIDCount", tt["maxp"].numGlyphs))
    umap = unicode_map(font)
    wmap, dw = widths(font)
    for cid in range(1, min(cid_count, 65535) + 1):
        if cid in used_codes or cid in umap:
            continue
        if wmap.get(cid, dw) != 0:
            continue
        if glyph_is_blank(font, cid):
            return cid
    raise RuntimeError("no blank zero-width CID outside the visible block: the anchor cannot be hollow")


def glyphs_in_block(pdf, block: bytes, fonts: PageFonts) -> list[Glyph]:
    """Every drawn glyph in one BT...ET, with its pen position inside the block's text space.

    The operators are read with `pikepdf.parse_content_stream`; an operator this probe did not
    model raises `UnsupportedContent` instead of being skipped (a skipped operator would move
    glyphs with nothing but the pixel gate to catch it).
    """
    try:
        stream = pikepdf.Stream(pdf, block)
        instructions = list(pikepdf.parse_content_stream(stream))
    except Exception as exc:  # noqa: BLE001
        raise UnsupportedContent(f"the block cannot be parsed: {type(exc).__name__}: {exc}") from None
    out: list[Glyph] = []
    x = y = 0.0
    line_x = line_y = 0.0
    font: str | None = None
    size = 0.0
    tr = 0
    rev = False
    saw_bt = False
    for ins in instructions:
        op = str(ins.operator)
        args = ins.operands
        if op == "BT":
            saw_bt = True
        elif op == "ET":
            pass
        elif op == "Tf":
            font = str(args[0])
            size = float(args[1])
        elif op == "Tm":
            a, b, c, d = (float(args[i]) for i in range(4))
            if (a, b, c, d) != (1.0, 0.0, 0.0, -1.0):
                raise UnsupportedContent(f"unexpected text matrix [{a} {b} {c} {d}]")
            x, y = float(args[4]), float(args[5])
            line_x, line_y = x, y
        elif op == "Td":
            # Td moves the line matrix; the next show starts at the new line origin, not at the
            # previous glyph's advance. Summing the advance and the Td would double-count it.
            line_x += float(args[0])
            line_y += float(args[1])
            x, y = line_x, line_y
        elif op == "Tr":
            tr = int(args[0])
        elif op == "BMC":
            name = str(args[0])
            if name != "/ReversedChars":
                raise UnsupportedContent(f"unexpected BMC tag {name}")
            rev = True
        elif op == "EMC":
            rev = False
        elif op == "Tj":
            if font is None:
                raise UnsupportedContent("a show before any Tf")
            w, dw = fonts.widths(font)
            umap = fonts.unicode(font)
            raw = bytes(args[0])
            if len(raw) % 2:
                raise UnsupportedContent(f"odd-length Identity-H string: {len(raw)} bytes")
            pen = x
            for i in range(0, len(raw), 2):
                code = int.from_bytes(raw[i:i + 2], "big")
                out.append(Glyph(pen, y, code, font, size, tr, rev, umap.get(code, "")))
                pen += w.get(code, dw) * size / 1000.0
            x = pen
        elif op == "TJ":
            if font is None:
                raise UnsupportedContent("a show before any Tf")
            w, dw = fonts.widths(font)
            umap = fonts.unicode(font)
            for item in list(args[0]):
                if isinstance(item, (int, float, Decimal)):
                    x -= float(item) * size / 1000.0
                    continue
                raw = bytes(item)
                if len(raw) % 2:
                    raise UnsupportedContent(f"odd-length Identity-H string: {len(raw)} bytes")
                for i in range(0, len(raw), 2):
                    code = int.from_bytes(raw[i:i + 2], "big")
                    out.append(Glyph(x, y, code, font, size, tr, rev, umap.get(code, "")))
                    x += w.get(code, dw) * size / 1000.0
        else:
            raise UnsupportedContent(f"unhandled text-block operator {op!r}")
    if not saw_bt:
        raise UnsupportedContent("the block has no BT")
    return out


def block_text(glyphs: list[Glyph]) -> str:
    return "".join(g.ch for g in glyphs)


def find_seller_blocks(pdf, page, fonts: PageFonts) -> list[tuple[int, re.Match, list[Glyph]]]:
    """The two blocks that print the seller name, header first.

    A seller line is the only place that prints `Test` + `Company` + the Arabic seller word;
    the address lines carry `Test Street`/`Test District` and no `Company`.
    """
    raw = content_bytes(page)
    out = []
    skipped = []
    for i, m in enumerate(BLOCK_RE.finditer(raw)):
        try:
            glyphs = glyphs_in_block(pdf, m.group(0), fonts)
        except UnsupportedContent as exc:
            skipped.append((i, str(exc)[:80]))
            continue                    # a non-seller block this probe does not model
        text = block_text(glyphs)
        if "Test" in text and "Company" in text and ("شركة" in text or "ةكرش" in text):
            out.append((i, m, glyphs))
    if len(out) != 2:
        raise RuntimeError(f"expected two seller-name blocks, found {len(out)}: "
                           f"{[(i, block_text(g)[:60]) for i, _m, g in out]}; skipped={skipped[:6]}")
    return sorted(out, key=lambda row: min(g.y for g in row[2]))


def pdfium_version() -> str:
    return str(getattr(pdfium, "PDFIUM_INFO", "unknown"))


def render_sha(path: str) -> list[str]:
    """The 150 dpi page hashes — the repository's one definition (`scripts/render_sha.py`)."""
    return page_hashes(path, 150)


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


def verdict(windows: list[str], expected: str, occurrences: int = 2,
            window_lines: list[int] | None = None,
            expected_lines: list[int] | None = None) -> str:
    """`exact` only when EVERY expected seller occurrence is one logical text line
    at the same source line as the base occurrence.

    A window with an internal newline is `fragmented`. Two windows on adjacent lines are a
    duplicate. When the base occurrence lines are supplied, the candidate's two start lines
    must match them within one line; a duplicated header at another line cannot pass.
    """
    if len(windows) != occurrences:
        return "missing" if not windows else "wrong-count"
    if any("\n" in w.strip("\r\n") for w in windows):
        return "fragmented"
    if window_lines is not None and len(window_lines) == occurrences:
        if min(abs(window_lines[i + 1] - window_lines[i]) for i in range(len(window_lines) - 1)) <= 1:
            return "duplicate"
    if expected_lines is not None:
        if (window_lines is None or len(window_lines) != occurrences
                or len(expected_lines) != occurrences):
            return "unbound"
        if any(abs(window_lines[i] - expected_lines[i]) > 1 for i in range(occurrences)):
            return "wrong-occurrence"
    want = normalize(expected)
    return "exact" if all(normalize(w) == want for w in windows) else "not-exact"


def clone_anchor_font(pdf, page, source: str, code: int, resources=None, used_codes=None,
                      mark: str = "\u200e") -> None:
    """Add /FA: the same font program and widths as `source`, with `code` -> `mark`.

    The three preconditions that make the anchor hollow are asserted here, not in prose:
    the chosen GID is empty and zero-width (font program), it is absent from the block, and
    the clone's ToUnicode really maps it to `mark` after the rewrite.

    `mark` is a parameter because the three marks a text layer can need are the same glyph:
    U+200E (LRM), U+200F (RLM) and U+0020 (a space the writer dropped). F2C used the LRM and
    this default keeps its behaviour byte-identical.
    """
    if not mark:
        raise ValueError("an empty mark would add a glyph with no text: the anchor must carry one")
    res = resources if resources is not None else page["/Resources"]
    if ANCHOR_FONT in res["/Font"]:
        raise RuntimeError(f"{ANCHOR_FONT} already exists; refusing to repoint a page resource")
    font = res["/Font"][source]
    w, dw = widths(font)
    if used_codes is not None and code in used_codes:
        raise RuntimeError(f"{source}: CID {code:#06x} is used by the visible block")
    if w.get(code, dw) != 0 or not glyph_is_blank(font, code):
        raise RuntimeError(f"{source}: GID {code:#06x} is not a blank zero-width glyph")
    if code in unicode_map(font):
        raise RuntimeError(f"{source}: GID {code:#06x} already has a ToUnicode entry")
    clone = pdf.make_indirect(pikepdf.Dictionary(font))
    tu = font["/ToUnicode"].read_bytes().decode("latin-1")
    if tu.count("endcmap") != 1:
        raise RuntimeError(f"{source}: ToUnicode must carry exactly one endcmap")
    # UTF-16BE: a BMP mark is one code unit; anything longer (a base + combining mark) must not be
    # silently truncated, so it is refused rather than written wrong.
    units = mark.encode("utf-16-be")
    if len(units) % 2:
        raise RuntimeError("the mark is not representable as UTF-16BE")
    hexmark = " ".join(units[i:i + 2].hex().upper() for i in range(0, len(units), 2))
    tu = tu.replace("endcmap", f"1 beginbfchar\n<{code:04X}> <{hexmark}>\nendbfchar\nendcmap", 1)
    clone["/ToUnicode"] = pdf.make_stream(tu.encode("latin-1"))
    res["/Font"][ANCHOR_FONT] = clone
    if unicode_map(clone).get(code) != mark:
        raise RuntimeError("the clone's ToUnicode did not take the anchor mapping")
