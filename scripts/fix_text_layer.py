#!/usr/bin/env python3
"""Rebuild the text layer of a Chrome/Skia-printed PDF so every glyph carries exactly ONE code point.

Why: Skia stores RTL runs in visual order and gives ligature glyphs (لأ، في، بي…) their two letters via
/ActualText in logical order. Extractors disagree on how to read that: poppler/MuPDF/PDFium reverse the run
character by character (letters inside the ligature flip), PDFKit keeps the stored order, pdf.js ignores
ActualText. One glyph -> one base code point is the only convention all of them read the same way.

What it does (painting is unchanged: verified pixel-identical at 300 dpi on the guide):
  * single-letter spans: ToUnicode gets the base letter (not the Presentation Form); the span is unwrapped
  * ligature glyph with n letters: kept as drawn, re-addressed through an alias CID that maps to the LAST
    logical letter, followed by n-1 INVISIBLE copies (Tr 3) of the same outline, one per remaining letter,
    each taking an equal share of the advance — every glyph now carries exactly one code point
  * kerning gaps inside a word (0.10–0.25 em) get a duplicate glyph in the embedded TrueType program whose
    hmtx advance equals the /W advance, so readers do not invent a space and PDF/A 6.2.11.5 holds
  * each line's per-word text objects are merged into one BT..ET, spaces are drawn with a blank glyph of the
    neighbouring word's font, redundant Tf are dropped and /ReversedChars regions are joined across spaces, so
    MuPDF (direction reset at every BT) and pdf.js (new item at every Tf / marked-content boundary) see whole runs
  * a Latin phrase inside an Arabic line gets invisible zero-width direction marks where its isolate edges were
    (LRM outside its brackets, RLM outside sentence punctuation at the line edge): Preview then keeps
    «(Business Process» and «Model and Notation).» in order
  * vocalised text (tashkeel): the DRAWN mark glyphs move to a text object of their own before the line (same
    positions) and map to an invisible joiner; each letter gets invisible copies of its marks on the baseline, just
    left of it, so the line reads letter+marks in order (basmala exact in Preview, PDFium and MuPDF)
  * mark clusters (tashkeel): each glyph gets its own letter/mark; unmapped base glyphs are resolved from ActualText
  * a glyph that needs different text in different places gets alias CIDs (CIDToGIDMap), never a shared mapping
Usage: fix_text_layer.py in.pdf out.pdf
Measured on guide v2.1 (word sequence vs source): Preview 80.8→98.8%, PDFium 37.0→95.7%, poppler 78.3→95.1%,
MuPDF 13.5→80.0%, pdf.js 12.3→58.7%.
"""
import collections, copy, io, os, re, struct, sys, unicodedata

import pikepdf
from fontTools.ttLib import TTFont


def _house_key() -> str:
    """The key name, imported at CALL time.

    This module is also the standalone script its `Usage:` line documents; a top-level `import pdfops`
    repointed `sys.path[0]` for every importer (one of them is the certificate gate) and made the script
    fail outside the repo root. The contract lives in one place; the import costs nothing after the first call.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    from conformance.pdfops import MARK_CIDS_KEY
    return MARK_CIDS_KEY

PRES = lambda ch: 0xFB50 <= ord(ch) <= 0xFDFF or 0xFE70 <= ord(ch) <= 0xFEFF
is_mark = lambda ch: unicodedata.category(ch) == "Mn"


# The ToUnicode parser lives in `conformance/cmap.py`: it is the one reader shared by the writer and the
# checker (`conformance.checks.mcid_text`), and the script no longer needs to be on the checker's sys.path.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from conformance.cmap import CMapError, parse_tu, parse_tu_report, write_tu  # noqa: E402,F401
from conformance import pdfium_layout  # noqa: E402

def parse_w(W):
    w, i, W = {}, 0, list(W)
    while i < len(W):
        c = int(W[i])
        if isinstance(W[i + 1], pikepdf.Array):
            for j, v in enumerate(W[i + 1]):
                w[c + j] = float(v)
            i += 2
        else:
            for k in range(c, int(W[i + 1]) + 1):
                w[k] = float(W[i + 2])
            i += 3
    return w


# --- where the pen is ---------------------------------------------------------------------------------
#
# ISO 32000-1:2008 §9.4.2, Table 108: `Td` moves "to the start of the next line, offset from the start of the
# CURRENT LINE" — the line matrix, not the pen. §9.4.3, Table 109: a text-showing operator updates `Tm` alone,
# "by altering its e and f translation components … the horizontal or vertical displacement of each glyph".
# Chrome writes one `Tj` per glyph and a `Td` only where the glyph does not already sit at the pen, so a show
# with no `Td` of its own stands ahead of the line origin by the width of the glyph drawn before it. Every
# offset this module writes is a `Td`, i.e. measured from the line origin: without the pen added, an invisible
# copy lands inside the PREVIOUS glyph's cell.
#
# Measured on `standard-clear`, the seller's address: line origin 516.85, `خ` 634/1000 em = 7.1008 pt at 11.2 pt,
# so the lam-alef glyph is drawn at 523.95 — but its lam copy was written at 516.85 + (518-140)/1000*11.2 =
# 521.08, i.e. 2.87 pt to the left of its own glyph. PDFium orders a line's text objects by `GetPos().x`
# (`core/fpdftext/cpdf_textpage.cpp:949-959`) and `GetPos()` is the pen, so the copy came out `االختبار` for
# `الاختبار`: the lam entered the buffer before the glyph that carries the alef, and the RTL reversal swapped them.
#: Where an operator may start: at the start of the stream, or after white space or a closing delimiter. A `\b`
#: is not enough — a NAME is a `/` and regular characters (ISO 32000-1 §7.3.5), so `\bTD\b` matched the table-cell
#: tag in `/TD <</MCID 6>> BDC` and the writer refused the page for an operator it did not contain.
OP = rb"(?<![^\s)\]>])"
PEN_TOK = re.compile(rb"(-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) Tm"
                     rb"|(-?[\d.]+) (-?[\d.]+) (?:Td|TD)\b|" + OP + rb"T\*"
                     rb"|(/F\w+)\s+([\d.]+)\s+Tf|<([0-9A-Fa-f]+)>\s*Tj|\[([^\]]*)\]\s*TJ|" + OP + rb"(?:BT|ET)\b")


#: A text render mode in the stream. The mode is part of the graphics state (ISO 32000-1 §9.3.1, Table 105), so
#: it survives `BT`/`ET`; the invisible copies are drawn with `3 Tr` and must restore the mode the line was using,
#: not a hard-coded `0 Tr` — Chrome's fake bold is `2 Tr` plus a line width, and restoring 0 would turn it off for
#: the rest of the run without changing a single coordinate.
TR_MODE = re.compile(rb"\b([0-7]) Tr\b")
#: Character spacing and horizontal scaling. `pen_offsets` adds glyph widths only, so a non-zero `Tc` or a `Tz`
#: below 100 would make the pen it computes wrong by `Tc`/`Th` per glyph — the streams this module was measured on
#: set neither, and a stream that does is refused rather than silently misplaced (`process`).
TC_MODE = re.compile(rb"\b(-?[\d.]+) Tc\b")
TZ_MODE = re.compile(rb"\b(-?[\d.]+) Tz\b")
#: A show this walker does not model: a literal-string `(...) Tj`, or the `'`/`\"` operators that move to the next
#: line and show in one step. Chrome writes hex strings and separate `Td`, so a stream with one of these is refused
#: by name (`process`) rather than offset by an unknown amount.
UNMODELLED = re.compile(rb"\)\s*T[jJ]\b|(?:^|[\s>;])['\"]\s")


def restore_mode(text, pos, default: int = 0) -> int:
    """The text render mode in force at byte `pos` of `text` — the operator that puts it back after a hidden copy.

    The mode is graphics state (ISO 32000-1:2008 §9.3.1, Table 105) and survives `BT`/`ET`, so a hard-coded `0 Tr`
    is right only where the stream draws at 0. This reads what the block itself set, which is where the mode of a
    Chrome line lives; a stream that carried a non-zero mode across a `BT` would be read as 0 here.
    """
    cur = default
    for m in TR_MODE.finditer(text, 0, pos):
        cur = int(m.group(1))
    return cur


def _advance(st, hexcodes, size):
    """How far one show moves the pen: the sum of its glyphs' widths, in unscaled text space units."""
    if st is None or not hexcodes:
        return 0.0
    h = hexcodes.decode()
    return sum(st.neww.get(int(h[i:i + 4], 16), st.width.get(int(h[i:i + 4], 16), st.dw))
               for i in range(0, len(h), 4)) / 1000 * size


def pen_offsets(data, fontmap, st_of, stats=None):
    """{byte position of a show's first code: pen − line origin}, in unscaled text space units.

    Tracked from the start of the stream because one `BT..ET` may hold several `Tm` (Chrome writes a second one
    for a mixed line) and a `Td` anywhere inside it moves the line origin while a show moves only the pen.

    A font whose `/ToUnicode` cannot be read stops the pen where it stands (`pen_font_unread`) instead of
    failing the build: the writer already refuses such a font when it has to rewrite a span in it, and a font
    it never touches must not become a new hard error here. Where a show's font has no width table at all the
    pen is a guess from that point on, and `process` refuses a span after it (`pen_gap_at`).

    A show written as a literal string — `(A) Tj` — or with the `'`/`"` operators is a pen move this walker does
    not model, so the stream is counted (`pen_unmodelled`) and `process` refuses it by name rather than placing an
    invisible copy at an offset that is off by an unknown amount.
    """
    if stats is not None and UNMODELLED.search(data):
        stats["pen_unmodelled"] += 1
    out, st, size, origin, pen = {}, None, 0.0, 0.0, 0.0
    for t in PEN_TOK.finditer(data):
        if t.group(1) is not None:                       # Tm replaces the line matrix: measure from it
            origin = pen = 0.0
        elif t.group(7) is not None:                     # Td/TD: the line origin moves, the pen goes with it
            origin += float(t.group(7)); pen = origin
        elif t.group(9) is not None:
            F = fontmap.get(t.group(9).decode())
            try:
                st = st_of(F) if F is not None and F.get("/Subtype") == "/Type0" else None
            except CMapError:
                st = None
                if stats is not None: stats["pen_font_unread"] += 1
            size = float(t.group(10))
        elif t.group(11) is not None:
            out[t.start()] = pen - origin                # keyed at the show's opening `<`, like TJ in `repl`
            if st is None and stats is not None and "pen_gap_at" not in stats:
                stats["pen_gap_at"] = t.start()          # a show whose font has no width table: the pen is a guess
            pen += _advance(st, t.group(11), size)
        elif t.group(12) is not None:
            out[t.start()] = pen - origin
            if st is None and stats is not None and "pen_gap_at" not in stats:
                stats["pen_gap_at"] = t.start()
            for el in re.finditer(rb"<([0-9A-Fa-f]+)>|(-?[\d.]+)", t.group(12)):
                pen += _advance(st, el.group(1), size) if el.group(1) else -float(el.group(2)) / 1000 * size
        elif t.group(0) in (b"BT", b"ET"):
            origin = pen = 0.0
        else:                                            # T*: the next line, x unchanged
            pen = origin
    return out


class FontState:
    def __init__(self, F):
        self.F, self.D = F, F.DescendantFonts[0]
        report = parse_tu_report(F.ToUnicode.read_bytes().decode("latin1"))
        if report["unparsable"] or report["capped"] or any("lone UTF-16 surrogate" in p for p in report["problems"]):
            # The writer must not rebuild a layer from a map it could not read completely: an empty map used
            # to be accepted silently, and the output then lost every code the parser had not seen.
            raise CMapError("refusing to rewrite a font whose /ToUnicode is "
                            + ("unparsable" if report["unparsable"] else "capped" if report["capped"] else "not Unicode")
                            + ": " + "; ".join(report["problems"][:3]))
        self.old = report["map"]
        self.width = parse_w(self.D.get("/W", []))
        self.dw = float(self.D.get("/DW", 1000))
        tt = TTFont(io.BytesIO(self.D.FontDescriptor.FontFile2.read_bytes()), lazy=True)
        self.tt = tt
        self.upem = tt["head"].unitsPerEm
        self.nglyphs = tt["maxp"].numGlyphs
        glyf, order = tt["glyf"], tt.getGlyphOrder()
        self.empty = frozenset(g for g in range(1, self.nglyphs) if glyf[order[g]].numberOfContours == 0)
        self.blank = min(self.empty) if self.empty else None
        self.space_gid = None               # the glyph the FACE calls U+0020, when the subset kept a cmap
        try:
            name = (tt.getBestCmap() or {}).get(0x20)
            if name is not None:
                self.space_gid = tt.getGlyphID(name)
        except Exception:
            self.space_gid = None
        self.map = {}                       # cid -> final text (1 code point, or marks only)
        self.gid = {}                       # alias cid -> gid
        self.alias = {}                     # (gid, text) -> cid
        self.signed_marks = set()           # mark CIDs that close a signed amount: published, never renamed
        self.next = max(self.nglyphs, max(self.old, default=0) + 1, len(order))
        self.next_gid = max(self.nglyphs, len(order))
        self.font_dirty = False
        self.neww = {}

    def is_space_glyph(self, cid):
        """Is this CID the font's own space — an empty glyph, or the one its cmap names U+0020?

        Used to decide whether an `/ActualText <U+200E>` span is Chrome misnaming a space or a mark wrapped
        around a real letter: only a glyph that IS the space may be renamed to U+0020.
        """
        gid = self.gid.get(cid, cid)
        return gid in self.empty or (self.space_gid is not None and gid == self.space_gid)

    def base(self, cid):
        """Default text of a glyph: its ToUnicode entry with single Presentation Forms folded to the base letter."""
        s = self.old.get(cid, "")
        if len(s) == 1 and s != "\x00":
            n = unicodedata.normalize("NFKC", s)
            return n if len(n) == 1 else s
        return "" if s == "\x00" else s

    def _duplicate_glyph(self, gid, advance):
        """Add a copy of glyph `gid` to the embedded TrueType program with a different advance.

        PDF/A 6.2.11.5 compares the width in /W with the width in the font program; a width-only alias
        keeps the old hmtx and fails it. The copy has the same outlines, so a show at the absolute Td draws
        the same ink; only the advance differs.
        """
        order = self.tt.getGlyphOrder()
        glyf = self.tt["glyf"]
        hmtx = self.tt["hmtx"]          # decompile with the ORIGINAL numGlyphs, before maxp grows
        source = glyf[order[gid]]
        _adv, lsb = hmtx.metrics[order[gid]]
        existing = set(order) | set(glyf.glyphs)
        i = self.next_gid
        while "gap%04d" % i in existing:
            i += 1
        name = "gap%04d" % i
        clone = copy.deepcopy(source)
        clone.recalcBounds(glyf)
        glyf.glyphs[name] = clone
        order.append(name)
        self.tt.setGlyphOrder(order)
        self.tt["maxp"].numGlyphs = len(order)
        hmtx.metrics[name] = (advance, lsb)
        self.font_dirty = True
        self.next_gid = len(order)
        return len(order) - 1

    def want(self, cid, text, width=None):
        """Return a CID that draws glyph `cid` and maps to `text`."""
        if cid not in self.gid and self.map.setdefault(cid, text) == text and width is None:
            return cid
        gid = self.gid.get(cid, cid)
        if width is not None:
            # The font is TrueType (FontFile2); hmtx is integer units, /W is thousandths. Use the width the
            # font can actually carry, so the two agree exactly.
            advance = round(width * self.upem / 1000)
            width = advance * 1000 / self.upem
        key = (gid, text, width)
        if key not in self.alias:
            c = self.next; self.next += 1
            self.alias[key] = c
            self.gid[c] = (self._duplicate_glyph(gid, advance) if STRICT_WIDTHS else gid) if width is not None else gid
            self.map[c] = text
            self.neww[c] = self.width.get(cid, self.dw) if width is None else width
        return self.alias[key]

    def _blank_glyph(self, width: float) -> int | None:
        """A gid for the blank glyph whose own hmtx advance agrees with `width` (thousandths of an em).

        PDF/A 6.2.11.5 compares the width in /W with the width in the embedded program. The subset's only
        empty glyph can be a *space* with a real advance (measured on Najd: `space`, 270 units): drawing a
        zero-width direction mark on it puts /W 0 against hmtx 270. A zero-advance copy of the same outline
        fixes it where the two disagree, and leaves the glyph untouched wherever they already agree (so a
        document whose marks and spaces already match keeps every byte of its layer).
        """
        gid = self.blank
        if gid is None or not STRICT_WIDTHS:
            return gid
        order = self.tt.getGlyphOrder()
        advance = round(width * self.upem / 1000)
        if gid < len(order):
            have = self.tt["hmtx"][order[gid]][0]
            if abs(have * 1000 / self.upem - width) <= 1:
                return gid
        cache = self.__dict__.setdefault("_blank_alias", {})
        key = (gid, advance)
        if key not in cache:
            cache[key] = self._duplicate_glyph(gid, advance)
        return cache[key]

    def space_cid(self, width):
        """A blank glyph of this font mapped to U+0020 (None if the subset has no empty glyph)."""
        if self.blank is None: return None
        key = ("space", round(width, 3))
        if key not in self.alias:
            c = self.next; self.next += 1
            self.alias[key] = c; self.gid[c] = self.blank; self.map[c] = " "; self.neww[c] = width
        return self.alias[key]

    def other_gid(self, cid, k):
        """A different inked glyph of this font (for invisible companions: two identical glyphs side by side with the
        same letter look like fake bold to PDFium, which then drops one)."""
        gid = self.gid.get(cid, cid)
        if not hasattr(self, "inked"):
            tt = TTFont(io.BytesIO(self.D.FontDescriptor.FontFile2.read_bytes()), lazy=True); glyf, order = tt["glyf"], tt.getGlyphOrder()
            self.inked = {g: (glyf[order[g]].yMin, glyf[order[g]].yMax) for g in range(1, self.nglyphs) if glyf[order[g]].numberOfContours != 0}
        # nearest vertical extent first: Preview takes a companion that sits higher or lower (a mark, say) for another line
        lo, hi = self.inked.get(gid, (0, 0))
        pool = sorted((g for g in self.inked if g != gid), key=lambda g: (abs(self.inked[g][0] - lo) + abs(self.inked[g][1] - hi), g)) or [gid]
        return pool[(k - 2) % len(pool)]

    def mark_cid(self, text, signed=False):
        """A zero-width blank glyph mapped to an invisible direction mark (None if the subset has no empty glyph).

        `signed=True` registers the CID as one the later stages must NOT rename: it closes a signed amount, and
        a space instead of an LRM reverses that amount in Preview. Other marks keep the old behaviour — the
        space repair still normalises them, which existing cases were measured on.
        """
        if self.blank is None: return None
        key = ("mark", text)
        if key not in self.alias:
            c = self.next; self.next += 1
            self.alias[key] = c; self.gid[c] = self._blank_glyph(0.0); self.map[c] = text; self.neww[c] = 0.0
        if signed:
            self.signed_marks.add(self.alias[key])
        return self.alias[key]

    def finish(self, pdf):
        # Publish the CIDs this layer created for direction marks, by name, so the later stages do not have to
        # guess: postprocess's space repair must never rename a mark we placed (it would turn a deliberate LRM
        # into U+0020 and reverse a correctly ordered amount in Preview — measured). The list is provenance,
        # not inference.
        marks = sorted(self.signed_marks)
        if marks:
            self.F[_house_key()] = pikepdf.Array(marks)
        for cid, s in self.old.items():                 # glyphs never seen inside a span keep a folded default
            self.map.setdefault(cid, self.base(cid) or s)
        self.F.ToUnicode = pdf.make_stream(write_tu({c: s for c, s in self.map.items() if s and s != "\x00"}))
        if self.font_dirty:
            buf = io.BytesIO()
            self.tt.save(buf, reorderTables=False)
            data = buf.getvalue()
            stream = pdf.make_stream(data)
            stream["/Length1"] = len(data)
            self.D.FontDescriptor.FontFile2 = stream
        if self.gid:
            top = self.next
            m = bytearray()
            for c in range(top):
                g = self.gid.get(c, c if c < self.nglyphs else 0)
                m += g.to_bytes(2, "big")
            self.D.CIDToGIDMap = pdf.make_stream(bytes(m))
            W = self.D.get("/W", pikepdf.Array())
            for c, w in sorted(self.neww.items()):
                W.append(c); W.append(pikepdf.Array([round(w, 4)]))
            self.D.W = W


SPAN = re.compile(rb"/Span<</ActualText <FEFF([0-9A-Fa-f]*)> >> BDC\n(.*?)EMC\n", re.S)
TJ = re.compile(rb"<([0-9A-Fa-f]+)> Tj")
TF = re.compile(rb"(/F\w+)\s+([\d.]+)\s+Tf")
ADJ = re.compile(rb"%%ADJ ([\d.]+)%%\n")
TD = re.compile(rb"(-?[\d.]+) (-?[\d.]+) Td")


HM = b"%%HM%%\n"                   # tag: a text object that holds only hoisted marks (removed by join_lines)
VM = b"%%VM%%"                      # tag: a DRAWN mark glyph (mapped to U+200B) that hoist_marks() moves out of the line
HT = re.compile(rb"(/F\w+)\s+([\d.]+)\s+Tf|(1 0 0 -1 -?[\d.]+ -?[\d.]+ Tm)|(-?[\d.]+) (-?[\d.]+) Td|<([0-9A-Fa-f]+)> Tj(%%VM%%)?")


def hoist_marks(data, fontmap, st_of, stats):
    """Tashkeel glyphs are drawn above/below the letters, inside the line's glyph sequence; poppler and PDFium then
    cut the line at every mark. Paint the marks from a text object of their own (same positions, so same pixels)
    and leave only letters and their invisible on-baseline mark copies in the line itself. join_lines() may
    paint the marks object one object earlier, in front of a punctuation glyph (see there for why)."""
    def one(m):
        body = m.group(0)
        if VM not in body: return body
        first = HT.search(body)
        if not first or not first.group(1): return body.replace(VM, b"")       # line must select its own font first
        font = tm = None; x = y = 0.0; marks = []; out = []; pos = 0
        for t in HT.finditer(body):
            if t.group(1): font = (t.group(1), t.group(2))
            elif t.group(3): tm = t.group(3); x = y = 0.0
            elif t.group(4): x += float(t.group(4)); y += float(t.group(5))
            elif t.group(7):
                F = fontmap.get(font[0].decode()); st = st_of(F); h = t.group(6).decode()
                adv = sum(st.neww.get(int(h[i:i + 4], 16), st.width.get(int(h[i:i + 4], 16), st.dw)) for i in range(0, len(h), 4))
                if adv == 0 and tm is not None:                                     # removing it must not move the pen
                    marks.append((font, tm, x, y, t.group(6)))
                    out.append(body[pos:t.start()]); pos = t.end(); continue
                out.append(body[pos:t.start()] + b"<" + t.group(6) + b"> Tj"); pos = t.end()
        out.append(body[pos:])
        if not marks: return b"".join(out)
        pre = [b"BT\n" + HM + MARKS_ACTUAL]; cur = None; cx = cy = 0.0
        for font, tm, x, y, h in marks:
            if (font, tm) != cur:
                pre.append(b"%s %s Tf\n%s\n" % (font[0], font[1], tm)); cur = (font, tm); cx = cy = 0.0
            pre.append(b"%.7f %.7f Td <%s> Tj\n" % (x - cx, y - cy, h)); cx, cy = x, y
        pre.append(b"EMC\nET\n"); stats["marks_hoisted"] += len(marks)
        line = b"".join(out)
        # MuPDF starts every BT with "no direction": a line that begins with a mark copy would leave that mark
        # outside the RTL run. Start the line with an invisible zero-width RLM — shown AT the mark's own place
        # (after the `Td` that puts the mark there). At the line origin it stood a fraction of a point to the right
        # of the mark, and PDFium, which orders a line by x, copied it between the letter and its mark («مر‏ّ»).
        f1, tm1, tj1 = HT.search(line), re.search(rb"1 0 0 -1 -?[\d.]+ -?[\d.]+ Tm\n", line), re.search(rb"<([0-9A-Fa-f]{4})", line)
        if f1 and f1.group(1) and tm1 and tj1:
            st = st_of(fontmap.get(f1.group(1).decode())); c0 = int(tj1.group(1), 16)
            if all(is_mark(ch) for ch in st.map.get(c0, "x")):
                rl = st.want(c0, RLM, width=0.0)
                at = tj1.start()
                line = (line[:at] + b"3 Tr <%04X> Tj %d Tr\n" % (rl, restore_mode(line, at)) + line[at:])
                stats["rlm_line_start"] += 1
        return b"".join(pre) + line
    return BLOCK.sub(one, data)


def split_units(text):
    """Logical units of a cluster: a base letter with its following marks."""
    units = []
    for ch in text:
        if is_mark(ch) and units:
            units[-1] += ch
        else:
            units.append(ch)
    return units


TOK = re.compile(rb"(/F\w+)\s+([\d.]+)\s+Tf|(-?[\d.]+) (-?[\d.]+) Td|<([0-9A-Fa-f]+)> Tj|" + OP + rb"(?:ET|Tm)\b")
STRICT_WIDTHS = False  # set by process(strict_widths=True): no drawn glyph may differ from the font's width
GAP_MIN, GAP_MAX = 0.10, 0.25      # em: a positive kern readers may read as a space; larger jumps are real gaps


def close_gaps(data, fontmap, st_of, stats):
    """Close a positive kern between two letters without a hidden filler or U+2060.

    Glyphs are placed by explicit `Td`, so /W only tells a reader how wide a glyph is. Where the next letter
    starts further right than this glyph's width, poppler and pdf.js read a space into the word. The gap is
    closed by replacing the drawn CID with an alias whose GID is a copy of the glyph in the embedded TrueType
    program and whose hmtx advance equals the real advance. The copy has the same outlines and the show stays
    at the same absolute position, so no ink moves; /W and the font program agree (PDF/A 6.2.11.5, PDF/UA
    7.21.5); the text carries no invisible joiner. The old path — drawn glyph mapped to U+2060 plus a hidden
    wide copy — was removed after the owner's C1 decision (2026-12-10); its 28 positions in the guide now
    read as one token with no space in every engine (pdfminer returns the letters reversed, its known
    behaviour). `strict_widths=False` keeps the old width-only alias and is not used by the build.
    """
    st = None; size = 0.0; x = y = 0.0; seq = []
    for t in TOK.finditer(data):
        if t.group(1):
            F = fontmap.get(t.group(1).decode()); st = st_of(F) if F is not None and F.get("/Subtype") == "/Type0" else None
            size = float(t.group(2))
        elif t.group(3):
            x += float(t.group(3)); y += float(t.group(4))
        elif t.group(5):
            if st is not None and len(t.group(5)) == 4:
                seq.append((x, y, int(t.group(5), 16), st, size, t.start(5), id(st)))
            else:
                seq.append(None)
        else:
            x = y = 0.0; seq.append(None)
    edits = []
    for i, a in enumerate(seq):
        if a is None: continue
        for b in seq[i + 1:i + 6]:
            if b is None: break
            if b[6] != a[6] or abs(b[1] - a[1]) > 1e-6: continue          # marks sit on another baseline: skip them
            x0, _, cid, s, sz, pos, _ = a
            text = s.map.get(cid) or s.base(cid); nxt = b[3].map.get(b[2]) or b[3].base(b[2])
            w = s.neww.get(cid, s.width.get(cid, s.dw)) / 1000 * sz
            gap = (b[0] - x0 - w) / sz
            if GAP_MIN < gap < GAP_MAX and text and nxt and not text.isspace() and not nxt.isspace():
                hidden = data[pos - 6:pos - 1] == b"3 Tr "
                edits.append((pos, 4, b"%04X" % s.want(cid, text, width=round((b[0] - x0) / sz * 1000, 4))))
                stats["gap_closed" if hidden else "gap_closed_by_width"] += 1
            break
    out = bytearray(data)
    for pos, n, new in sorted(edits, reverse=True):
        out[pos:pos + n] = new
    return bytes(out)


POS = re.compile(rb"(/F\w+)\s+([\d.]+)\s+Tf|1 0 0 -1(?:\.0+)? (-?[\d.]+) (-?[\d.]+) Tm|(-?[\d.]+) (-?[\d.]+) Td"
                 rb"|<([0-9A-Fa-f]+)> Tj|" + OP + rb"ET\b|" + OP + rb"BT\b|(?:[-+]?[\d.]+\s+){6}Tm|(?:[-+]?[\d.]+\s+){6}cm"
                 rb"|" + OP + rb"(?:TD\b|T\*|TJ\b)|\([^)]*\)\s*Tj|" + OP + rb"['\"]|" + OP + rb"Do\b")
# F-5: the table separator is a real but invisible text object (3 Tr, 1 pt, one U+060C) emitted by
# scripts/table_separator.py.  It is NOT part of the visible text layer this writer rebuilds, so it is
# masked out of the visible-glyph table and left byte-for-byte in the content stream.  Without this, the
# reader refuses the object (a literal-string Tj on the guide, a non-Chrome Tm on the report) and the second
# pass cannot run at all.  Masking with spaces keeps every other glyph's byte offset unchanged.
F5_SEPARATOR = re.compile(rb"q\s+BT\s+/F[^\s]+\s+1(?:\.0+)?\s+Tf\s+3\s+Tr\b.*?\bQ\b", re.S)


def mask_f5_separators(data):
    return F5_SEPARATOR.sub(lambda m: b" " * len(m.group(0)), data)
LRM, RLM = "\u200e", "\u200f"
MARK_W = 20.0          # width (1/1000 em) of an invisible on-baseline mark copy
DUP_W = 120            # 1/1000 em between a ligature's last hidden letter and the glyph's right edge (see letters_plan)
SEP_MIN, SEP_W = 0.1, 0.8   # invisible separator after hoisted marks: at least 0.1 em, or 0.8 x the next glyph's width, above the line
WJ = "\u200b"          # zero-width space: what a DRAWN mark maps to (Preview drops it; U+2060 was pasted at every line end)
# Readers that honour /ActualText get ONE tab for the whole block of drawn marks: PDFium then skips the block (nothing
# printable in it), poppler and MuPDF stop cutting the line at each mark. Preview ignores /ActualText (hence WJ above).
MARKS_ACTUAL = b"/Span <</ActualText <FEFF0009>>> BDC\n"
OPEN, CLOSE = "([{", ")]}"

# --- the address tail: a run with NO strong right-to-left letter, split by the Arabic comma ----------
#
# WHY A MARK AT ALL. A PDF carries glyph codes, not a paragraph direction. What decides the copy order is
# the READER applying the Unicode Bidirectional Algorithm to the string it sees, and UAX #9 P2 finds the
# paragraph direction from "the first character of type L, AL, or R" (UAX #9 v18 §3.3.1), and §2.6 on the
# implicit directional marks: their "effect on bidirectional ordering is exactly the same as a
# corresponding strong directional character; the only difference is that they do not appear in the
# display". Chrome writes a `city، postal، country` run in VISUAL order — `SA ،12345 ،Riyadh` — with no
# strong R letter of its own (U+060C is class CS), so a reader that does not guess reverses nothing and
# copies it backwards. One RLM at each edge makes the run right-to-left by P3 and it is reversed exactly
# once.
#
# WHY NO NAME, NO COORDINATE. The rule has to hold for any issuer, so the tail is recognised by SHAPE:
# a run of glyphs with no strong RTL letter, broken by U+060C, with at least three non-empty segments of
# which two carry a Latin letter or a digit and at least one carries an ASCII letter. A bare list of
# numbers is excluded on purpose (reversing a numeric list is a different claim, and nothing measured
# needs it).
#
# WHY TWO SEGMENTS ARE ALSO A TAIL — but only inside an RTL block. A tail can wrap INSIDE itself: in a
# narrow party column the city lands on the line above and the last line carries `postal، country` alone
# (measured: the buyer card of `Standard_Invoice` prints `SA ،12222`, and the 3-segment rule left it in
# visual order — Preview copied `SA ،12222` instead of `12222، SA`). So a 2-segment run is accepted only
# when a NEIGHBOUR LINE of the same block carries a strong RTL letter: a 2-segment Latin line in a Latin
# block is not the end of an Arabic address, and reversing it would be a lie the reader can see. Measured
# over the eight documents and 45 pages of the long ones: 8 lines qualify, all of them address tails.
#
# WHY 1 EM OF EMPTY SPACE. The run must not run across the page into a neighbouring card on the SAME
# baseline: the two party cards share one in these invoices. The quantity that decides that is the gap the
# reader sees — `x_next − (x_prev + advance_prev)` — not the distance between origins, because a wide glyph
# pushes its origin far from its neighbour while leaving no gap at all. Measured on `standard-clear` (line
# y=544, which carries BOTH cards): inside a tail the residual never exceeds +0.0147 pt (0.0011 em) and
# never overlaps by more than -0.1792 pt; the one residual above 1 em is +257.1006 pt = 20.09 em, between
# the buyer's `h` and the seller's `S`. One em sits ~900x above the noise and ~20x below the boundary.
TAIL_GAP_EM = 1.0
#: Bidi classes that END a tail run: a strong right-to-left LETTER. `AN` (Arabic-Indic digits) and `CS`
#: (the Arabic comma) deliberately do not — a tail of digits and commas is still one run. The implicit
#: marks are excluded too: `RLM` IS class R, and a run that this very rule marked would otherwise cut at
#: its own mark, lose the guard below, and gain two more marks on the next pass.
STRONG_RTL = ("R", "AL")
#: The marks an author or this writer put there. A run whose edge already carries one is left alone —
#: the invariant that makes the writer idempotent (`test_fix_text_layer_parity` runs it twice).
MARKERS = (RLM, "\u061c")          # RLM, ALM


def _segment_ok(segment: str) -> tuple[bool, bool]:
    """`(carries a letter or a digit, carries an ASCII letter)` for one U+060C-separated segment."""
    has_alnum = any(ch.isalnum() for ch in segment)
    has_latin = any(ch.isascii() and ch.isalpha() for ch in segment)
    return has_alnum, has_latin


def is_tail(segments: list[str], in_block: bool) -> bool:
    """Is this run the END OF AN ADDRESS — the one predicate the writer and the scanner both call.

    EVERY tail needs an RTL block — there is no asymmetry by length. An earlier version required the block
    for two segments only, because the block was read from the NEIGHBOURING lines alone: `Simplified_Invoice`'s
    `Riyadh، 23333، SA` sits alone on its baseline and lost its mark (14 sites instead of 15). The cause was
    the block's definition, not the rule: the line that CARRIES the tail is part of the block too. Reading
    the block from the line and its neighbours makes one condition cover both lengths — measured 15 sites
    and 0 on the four long documents. A three-segment Latin run in a Latin paragraph is now unmarked, which
    is the answer a seat asked for and the one the rule always meant.

    `_segment_ok` is the shape test: a segment carries a letter or a digit, and "Latin" means ASCII letters
    — which is what makes `SA ،12222` and `SA ،12345 ،Riyadh` tails in any country, with no city list and
    no fixed coordinate anywhere in the rule.
    """
    if len(segments) < 2:
        return False
    if not in_block:
        return False
    flags = [_segment_ok(segment) for segment in segments]
    return sum(1 for alnum, _latin in flags if alnum) >= 2 and any(latin for _alnum, latin in flags)


def _view(item):
    """`(char, x, size, advance)` for either shape a caller has: the writer's 12-field glyph tuple or the
    4-field view the fixtures and the measurements use. One function, so a rule cannot read one shape and a
    test another."""
    if len(item) == 4:
        return item[0], item[1], item[2], item[3]
    if len(item) != 12:
        raise ValueError("a glyph is a 12-field writer tuple or a 4-field (char, x, size, advance) view; got "
                         "%d fields" % len(item))
    state = item[3]
    return (item[2], item[10], item[9],
            state.neww.get(item[11], state.width.get(item[11], state.dw)) / 1000 * item[9])


def y_of(item):
    """The glyph's baseline y — field 0 of the writer's tuple.

    A named reader for the same reason `_view` exists: `direction_marks` used to reach into `glyph[0]`
    directly, so a reorder of `stream_glyphs`' tuple would have moved the mark's `Tm` without breaking
    anything the checks could see.
    """
    return item[0]


def tail_extents(rows, index: int):
    """Every `(first, last)` glyph-index pair of an address-tail run in ONE ROW of a page table.

    `rows` is the writer's `[(y, glyphs left to right, text), ...]` — the SAME table `block_neighbours`
    reads — and `index` picks the row. Taking the table rather than a list plus a context string is what
    makes "the block" one derivation: the line, its neighbours, and the RTL test all come out of the table
    at once. An earlier signature took `(items, context)` and the writer built `items` from its own glyph
    list while the scanner built another, so the two could disagree about which glyphs form the line without
    any check noticing.

    `x` is the glyph's origin in TEXT SPACE points (the frame `Tm`/`Td` works in — every invoice page wraps
    its content in one `cm`, so text space and page space differ by a constant scale) and `advance` its own
    width. Each returned pair points at the FIRST and LAST glyph that carry a letter or a digit: the trailing
    separators a bidi split leaves behind (`|` between the two halves of a bilingual city, and the space
    after it) are trimmed, so the closing mark lands against the tail's own last letter.

    A LIST, not the first hit: the two party cards share one baseline in these invoices, so the seller's
    tail and the buyer's tail are two runs of the same line, and a rule that returned one would leave the
    other in visual order (measured on `standard-clear`, whose buyer's tail came first in x).
    """
    items = [_view(item) for item in rows[index][1]]
    above, below = block_neighbours(rows, index)
    runs: list[tuple[int, int]] = []
    start = None
    for position, (text, x, size, _advance) in enumerate(items):
        strong = any(unicodedata.bidirectional(ch) in STRONG_RTL for ch in text if ch not in MARKERS)
        if strong:
            if start is not None:
                runs.append((start, position - 1))
                start = None
            continue
        if start is None:
            start = position
        else:
            previous = items[position - 1]
            if x - (previous[1] + previous[3]) > TAIL_GAP_EM * max(size, previous[2]):
                runs.append((start, position - 1))
                start = position
    if start is not None:
        runs.append((start, len(items) - 1))
    # The block is the ROW that carries the tail plus the rows flush with it. Reading it from the
    # neighbours alone was the defect behind the old "two segments need a block, three do not" asymmetry:
    # a tail alone on its baseline had no neighbour to vouch for it.
    line = "".join(item[0] for item in items)
    in_block = any(unicodedata.bidirectional(ch) in STRONG_RTL
                   for ch in line + above + below if ch not in MARKERS)
    out = []
    for first, last in runs:
        # A run that ALREADY carries an RLM is left alone. Two reasons, and the first is the invariant: the
        # mark exists to give the run a strong R direction, so a run that has one is done. The second is
        # that the writer is run twice in this project (`test_fix_text_layer_parity` runs it over an
        # already-written document), and a rule that fired on its own output would add a mark per pass.
        # The edge check is what makes it work: `MARKERS` are excluded from `STRONG_RTL`, so the run does
        # not cut at its own mark, and the mark then sits just OUTSIDE the trimmed `[first, last]` span.
        raw = "".join(item[0] for item in items[first:last + 1])
        before = items[first - 1][0] if first else ""
        after = items[last + 1][0] if last + 1 < len(items) else ""
        if RLM in raw or before in MARKERS or after in MARKERS:
            continue
        while first <= last and not any(ch.isalnum() for ch in items[first][0]):
            first += 1
        while last >= first and not any(ch.isalnum() for ch in items[last][0]):
            last -= 1
        if first > last:
            continue
        text = "".join(item[0] for item in items[first:last + 1])
        segments = [seg.strip() for seg in text.split("\u060c")]
        segments = [seg for seg in segments if seg]
        if not is_tail(segments, in_block):
            continue
        out.append((first, last))
    return out


# A sign extends a number to the left (UAX#9: ES adjacent to EN). `%` is deliberately NOT here: it is ET,
# and treating it as a sign marked `dig-percent` as a signed amount and cost Preview's reading
# (measured: pdfkit exact 1.0 -> 0.0, and the mark landed where the percent glyph was).
SIGNS = set("+-\u2212")
#: Neutral prefix signs that, attached with no gap to an LTR run, are part of that run (see direction_marks).
ATTACHED_PREFIX = set("#@$€£¥")


def _prefix_attached(g_neutral, g_run) -> bool:
    """True when the neutral glyph `g_neutral` is an attached prefix sign of the L-run starting at `g_run`."""
    ch = g_neutral[2].strip()[:1]
    if ch not in ATTACHED_PREFIX:
        return False
    _, x, size, adv = _view(g_neutral)
    return _view(g_run)[1] - (x + adv) <= 0.1 * size


def bidi_kind(txt):
    for ch in txt:
        t = unicodedata.bidirectional(ch)
        if t in ("R", "AL", "AN"): return "R"
        if t in ("L", "EN"): return "L"
    return "N"


#: Two lines are flush when their edges agree within this many points. Measured on `Standard_Invoice`: the
#: three lines of the buyer's card end at 208.92, 208.93 and 208.93 — agreeing to 0.01 pt — while the next
#: row (the seller's) ends at 572.25.
EDGE_TOLERANCE_PT = 1.5

#: A neighbour may be at most this many times wider than the line it neighbours. Measured on
#: `Standard_Invoice`: the buyer's wrapped line is 175.6 pt against a 60.6 pt tail (2.9x), while the
#: full-width totals row is 554 pt (9.1x). 4 sits between them with margin on both sides — a threshold
#: chosen from the two ends of the measurement, not a round number.
WIDTH_RATIO = 4.0

def block_neighbours(rows, index: int, reach: int = 6) -> tuple[str, str]:
    """The text of the lines that belong to the SAME BLOCK as `rows[index]` — above and below it.

    `tail_extents` asks one question of this function: is there a strong RTL letter in the row or in its
    block? EVERY tail needs that answer — no length is exempt. "Inside a block" is a geometric claim, and the
    first two attempts at it were wrong in opposite directions:

      · the page's neighbours (±1 row) are not the block: on `Standard_Invoice` the buyer's tail sits at
        y=511 while the rows at y=512 and y=510 belong to the SELLER's card and to a label — a seat read
        `SA ،12222` beside an unrelated Arabic line and the rule fired;
      · x-overlap is not the block either: a full-width totals row overlaps every column, so it proved
        Arabic context for anything.

    A block is flush: its lines share an EDGE. An RTL card is flush right (three lines ending within 0.01 pt
    of each other on `Standard_Invoice`), an LTR block flush left. So a neighbouring row belongs to the
    block when its left or right edge is within 1.5 pt of this line's, and the search may skip up to
    `reach` rows in the reading order because the two party cards interleave (measured: the buyer's own
    line is 4 rows away on `Standard_Invoice`, so 6 leaves two rows of slack; a card that grows past that
    loses its block, which is why the number is written here with its measurement): the buyer's tail at y=511 is
    followed by the seller's rows before the buyer's own y=471.
    """
    def edges(glyphs):
        """The line's left and right edge, read through `_view` so the glyph shape has ONE reader in this
        module. Two readers is how a rule and its guard drift apart without any check seeing it."""
        if not glyphs:
            return None
        first, last = _view(glyphs[0]), _view(glyphs[-1])
        return first[1], last[1] + last[3]

    mine = edges(rows[index][1])
    if mine is None:
        return "", ""
    found = {"above": "", "below": ""}
    for direction, name in ((-1, "above"), (1, "below")):
        for step in range(1, reach + 1):
            other = index + direction * step
            if not (0 <= other < len(rows)):
                break
            theirs = edges(rows[other][1])
            if theirs is None:
                continue
            flush = min(abs(theirs[0] - mine[0]), abs(theirs[1] - mine[1])) <= EDGE_TOLERANCE_PT
            # ... and it must be a LINE OF THE SAME COLUMN, not a row as wide as the page: a totals row that
            # ends on the same right edge as the card is otherwise a neighbour, and its Arabic proved a block
            # for a two-segment run that has none. A block's lines are of comparable width; a full-width row
            # is a different thing by construction.
            similar = max(theirs[1] - theirs[0], mine[1] - mine[0]) <= \
                WIDTH_RATIO * min(theirs[1] - theirs[0], mine[1] - mine[0])
            if flush and similar:
                found[name] = rows[other][2]
                break
    return found["above"], found["below"]


def stream_glyphs(data, fontmap, st_of):
    """Every glyph ONE content stream shows, in show order — the writer's own reading of the page.

    Twelve fields per glyph. Geometry (2, 9, 10, and the advance from 3+11) is read ONLY through `_view`;
    the mark writer adds 0 (baseline y), 7 (end of the show), 8 (resource name) and 11 (the code) for identity,
    never for position.
      0 y (text space, rounded)  1 x for ORDER ONLY (`ox + px`, points mixed with em — two spaces in one
      sum, kept because the older rules order by it)   2 the character   3 the `FontState`   4 the byte
      position of the show's `<`   5 the glyph's index inside that show   6 how many glyphs the show
      carries   7 the byte position just after it   8 the font resource name   9 the size in points
      10 x in TEXT SPACE points (`ox + x + (px - x) * size` — the one geometry may use)   11 the glyph code

    This lives here, not inside a pass, because a check that reads the document with a DIFFERENT reader is
    measuring a different document: `tail_extents` takes a page table, so the scanner that certifies the writer
    must build that table the same way. It did not: the two tables disagreed on the corpus — a different y
    convention, a different rank order, and a different line text on some rows — while every gate stayed green,
    because the published COUNTS agreed. The divergence was latent, not visible. No number is quoted here:
    none is reproducible by a command in this repository, and a number without a producer is a claim.
    """
    glyphs = []
    data = mask_f5_separators(data)
    # `st` is the Type0 state of the CURRENT font; `placed` says this TEXT OBJECT has set its origin. Both are
    # per object: a `BT` starts a new one, and a show that inherits the previous object's matrix would be
    # placed at an origin the document never gave it.
    st = None; x = y = 0.0; ox = oy = 0.0; placed = False; seen_tf = False; in_text = False
    fname, size = None, 0.0                                        # the active font resource and its size
    for t in POS.finditer(data):
        if t.group(1):
            fname, size = t.group(1).decode(), float(t.group(2)); seen_tf = True
            F = fontmap.get(fname); st = st_of(F) if F is not None and F.get("/Subtype") == "/Type0" else None
        elif t.group(3):
            ox, oy = float(t.group(3)), float(t.group(4)); x = y = 0.0; placed = True
        elif t.group(5): x += float(t.group(5)); y += float(t.group(6))
        elif t.group(0) == b"BT":
            placed = False; x = y = 0.0; ox = oy = 0.0; in_text = True
            continue
        elif t.group(0) == b"ET":
            in_text = False
            continue
        elif t.group(0).rstrip().endswith((b"Tm", b"cm")):
            # ANY other matrix — a rotation, a scale, a second `Tm` after Chrome's, a `cm` inside the text
            # object — invalidates the origin. It used to fall through POS unnoticed, and the next show then
            # inherited the previous matrix: a glyph placed at an origin the document never gave it.
            placed = False
            continue
        elif t.group(0).rstrip().endswith((b"TD", b"T*", b"TJ")):
            # These move or show text in ways this reader does not model. Ignoring them is how a page turns
            # into a SHORTER, quieter table: `TD` moves the line, `TJ` shows an array. Refuse by name.
            raise RuntimeError("%r at byte %d is not modelled by this reader (it models `Tm`/`Td`+`<hex> Tj` "
                               "only): a page it cannot read must fail, not shrink"
                               % (t.group(0).rstrip().decode("latin-1"), t.start()))
        elif t.group(0).rstrip() in (b"'", b'"'):
            raise RuntimeError("the text-showing operator %r at byte %d moves the line as it shows it; this "
                               "reader cannot place its glyphs" % (t.group(0).strip().decode("latin-1"),
                                                                   t.start()))
        elif t.group(0).lstrip().startswith(b"("):
            raise RuntimeError("a literal-string show at byte %d: this reader models hex strings only, and a "
                               "glyph it cannot decode must not vanish" % t.start())
        elif t.group(0).rstrip().endswith(b"Do"):
            if in_text:
                raise RuntimeError("an XObject is painted INSIDE a text object at byte %d: its glyphs are not "
                                   "in this stream, so the row would be read without them" % t.start())
            continue
        elif t.group(7):
            if not seen_tf:
                raise RuntimeError("text is shown at byte %d with no `Tf` before it: the reader cannot know "
                                   "which font drew it" % t.start(7))
            if st is None:
                continue                    # not a Type0 font: this reader models Type0 text only, by design
            if not placed:
                raise RuntimeError("a Type0 show at byte %d is not preceded by Chrome's `1 0 0 -1 x y Tm`: "
                                   "this reader models the matrix the template emits, and guessing an origin "
                                   "would place the glyphs somewhere the block rule then believes"
                                   % t.start(7))
            h = t.group(7).decode(); px = x
            for i in range(0, len(h), 4):
                c = int(h[i:i + 4], 16)
                # `ox + px` mixes points (the Tm/Td offsets) with em units (the advances) and is kept only
                # because the existing rules order by it; `ox + x + (px - x) * size` is the glyph's real
                # position in points, which the tail rule needs to tell one run from its neighbour.
                glyphs.append((round(oy - y, 1), ox + px, st.map.get(c) or st.base(c) or "", st, t.start(7),
                               i // 4, len(h) // 4, t.end(), fname, size,
                               ox + x + (px - x) * size, c))
                px += st.neww.get(c, st.width.get(c, st.dw)) / 1000      # only ordering matters here
    return glyphs


def lines_of(glyphs):
    """`{y: [glyph, ...]}` — one line per baseline, in the order each line first appears in the stream.

    The insertion order is the CONTENT STREAM's order, not the sorted geometric order. `direction_marks`
    reads it to keep its CID allocation identical to the writer that produced the golden layer (see the loop
    comment there). Both callers take copies; no list here is mutated.
    """
    lines = {}
    for g in glyphs:
        lines.setdefault(g[0], []).append(g)
    return lines


def line_x(glyph):
    """The ordering key inside a line: field 1, `ox + px`, left to right."""
    return glyph[1]


def rows_from_lines(lines):
    """`[(y, glyphs left to right, the line's text)]`, descending page y, from the one line table."""
    rows = []
    for y in sorted(lines, reverse=True):
        row = sorted(lines[y], key=line_x)
        rows.append((y, row, "".join(g[2] for g in row)))
    return rows


# --- a space at a wrapped line's logical end (P1-6) ---------------------------------------------------
#
# Chromium issue 375668842: a collapsible space that falls at a line wrap is never written to the PDF, and
# ISO 32000-1 §14.8.2.5 (PDF Reference 1.7 §10.7, «Identifying Word Breaks») asks the producer for exactly
# the spaces of the equivalent text. Acrobat's word reader then joins the wrapped pair — measured:
# «من» + «خمسين» read as «منخمسين» on p10 of the guide.
#
# The rule is general, not a word list: at EVERY line break that falls INSIDE one text block, where the
# source carries a space, put one mapped U+0020 at the line's logical end. The block is read from the
# document's own structure tree (`/StructTreeRoot /ParentTree`): the glyphs of one /P, /TD or /LI are one
# text flow, so a break between two of its lines is a space the browser collapsed. Chrome numbers the
# fragments of one wrapped span as SEPARATE MCIDs (measured: the three lines of a guide insight are three
# MCIDs of one /P), so the MCID value is not the identity — the element the chain ends at is.
# A break at an ELEMENT boundary is not a space and is skipped: measured on the invoice, six line pairs
# pass the geometry and all six are cell boundaries (zero insertions, 2026-12-11). So is a break after a
# character that offers a break opportunity with no space in the source (UAX #14 HY/BA/SY/B2: hyphen, soft
# hyphen, slash, dash, ZWSP/word joiner). An untagged document gets NO insertion, and the count says so
# (`line_end_no_structure`): its element identity does not exist, and inventing one from geometry is the
# rule this change removes.
#
# WHERE the glyph goes was measured, not assumed. A space shown FIRST in its text object gets bidi level 0
# (`pdf_run_BT` resets the level and `guess_bidi_level` gives a space the CURRENT level), so MuPDF does not
# reverse it with the RTL run: it reads the space at the line's START (measured: every wrapped line), and
# when the previous text object's baseline is within 0.8 em (`BASE_MAX_DIST`) its mixed-bidi branch keeps
# the two in ONE line (measured: «اختياري» glued to a neighbouring cell, and the report's «١» row).
# Appending the space to the END of the PREVIOUS text object instead makes it inherit that object's bidi
# level and start the new line itself (`fz_add_stext_char_imp`, stext-device.c): the line keeps its order
# and the space becomes its last logical char. Measured on the guide: MuPDF only trailing spaces, and
# 0 page changes in PDFium, poppler, PDFKit, pdf.js and PDFMiner.
#: UAX #14 break opportunities that carry NO space in the source: a break here is inside a token.
NO_SPACE_AFTER = frozenset("-\u00ad\u2010\u2011\u2012\u2013\u2014\u2015/\\\u2212\u200b\ufeff\u2060")

BDC_TOKEN = re.compile(rb"/([A-Za-z0-9]+)\s*(?:<<(.*?)>>\s*)?(BDC|BMC)|" + OP + rb"EMC\b", re.S)


def _adv(g):
    """The glyph's advance in the same units as `g[10]` (the /W entry is per mille of the Tm size)."""
    st = g[3]
    return st.neww.get(g[11], st.width.get(g[11], st.dw)) / 1000.0 * g[9]


def _run_is_rtl(run):
    """The run's base direction, from the scripts actually in it. A run with no letters (a number) is
    Arabic-directed in this pipeline: the line's logical end is its visual left, like every Arabic line."""
    ar = sum(1 for g in run if ("\u0600" <= g[2] <= "\u06ff" or "\u0750" <= g[2] <= "\u077f"
                                or "\u08a0" <= g[2] <= "\u08ff" or "\ufb50" <= g[2] <= "\ufdff"
                                or "\ufe70" <= g[2] <= "\ufefc"))
    la = sum(1 for g in run if g[2].isascii() and g[2].isalpha())
    return ar >= la


def _start_glyph(run, rtl):
    """The glyph at the line's aligned edge — where Chrome puts the block's MCID."""
    return run[-1] if rtl else run[0]


def _mcid_spans(data):
    """`[(start, end, mcid)]` — every marked-content region that names an MCID, nesting included.

    A BDC whose dictionary we do not parse (an /ActualText /Span) must still be PUSHED, or its EMC pops the
    enclosing region and the line loses its element: measured on the raw guide, the first version matched
    MCID dictionaries only, and every /Span EMC popped one level early.
    """
    spans, stack = [], []
    for m in BDC_TOKEN.finditer(data):
        if m.group(0) == b"EMC":
            if stack:
                start, mcid = stack.pop()
                if mcid is not None:
                    spans.append((start, m.end(), mcid))
        else:
            mcid = None
            if m.group(2):
                mm = re.search(rb"/MCID\s+(\d+)", m.group(2))
                if mm:
                    mcid = int(mm.group(1))
            stack.append((m.start(), mcid))
    return spans


def _mcids_at(spans, pos):
    return {mcid for s, e, mcid in spans if s <= pos < e}


def structure_elements(pdf):
    """`(page, mcid) -> the structure element that owns the content item`, from the parent tree.

    None when the document carries no parent tree: the caller then falls back to geometry and COUNTS it —
    an untagged PDF has no element identity to read, and pretending the geometry is one would be a claim
    the document does not carry.
    """
    root = pdf.Root.get("/StructTreeRoot")
    parent_tree = root.get("/ParentTree") if root is not None else None
    nums = parent_tree.get("/Nums") if parent_tree is not None else None
    if nums is None:
        return None
    table = {int(nums[i]): nums[i + 1] for i in range(0, len(nums), 2)}

    def element(page, mcid):
        sp = page.obj.get("/StructParents")
        if sp is None:
            return None
        arr = table.get(int(sp))
        if arr is None:
            return None
        try:
            item = arr[mcid]
        except (IndexError, KeyError, TypeError):
            return None
        for it in (item if isinstance(item, pikepdf.Array) else [item]):
            if not isinstance(it, pikepdf.Dictionary):
                continue
            if "/S" in it:                      # the element itself: measured in the report's raw, where
                return it                       # Chrome files /StructElem entries instead of /MCR items
            p = it.get("/P")                    # an /MCR content item: its owner is /P
            if isinstance(p, pikepdf.Dictionary):
                return p
        return None

    return element


def _empty_space_cid(st, cache):
    """One empty CID of this font, mapped to U+0020, reused for every insertion in it.

    An empty glyph carries no ink, and its /W is the width Chrome already wrote for that CID — the same
    pair the `من` measurement passed PDF/A 6.2.11.5 and veraPDF/UA with. The cache matters: the first
    version took the next fresh CID per insertion, which on a 17-page document would exhaust a small
    subset and stop inserting silently.
    """
    if st is None:
        return None
    cid = cache.get(id(st))
    if cid is not None:
        return cid
    # The NARROWEST empty CID (0 when the font has one): the glyph's own origin is where the space's
    # position must sit to keep a reader from splitting the last letter off the word, and the pen-to-char
    # distance MuPDF measures (advance of the last letter + the offset) must stay under its 0.8 em limit.
    # A wide empty CID pushed the position a quarter em left, and MuPDF broke the line there instead.
    best = None
    for c in sorted(st.empty):
        if c not in st.old and c not in st.map:
            w = st.width.get(c, st.dw)
            if best is None or w < best[1]:
                best = (c, w)
    if best is not None:
        st.map[best[0]] = " "
        cache[id(st)] = best[0]
        return best[0]
    return None


#: The roles that ARE a text block: one paragraph / cell / list item is one flow.
TEXT_BLOCK_ROLES = frozenset({"/P", "/TD", "/TH", "/LI", "/LBody", "/Caption",
                              "/H1", "/H2", "/H3", "/H4", "/H5", "/H6", "/Quote", "/Note", "/BibEntry"})
#: Elements a line of text INHERITS its block from: an inline run belongs to its parent's flow.
INLINE_ROLES = frozenset({"/Span", "/Link", "/Figure", "/Form", "/Annot"})
#: A container's own role: it owns no content item of its own, so a ParentTree entry never names one.
CONTAINER_ROLES = frozenset({"/Document", "/Artifact", "/Part", "/Sect", "/StructTreeRoot"})


def _line_block(g, spans, element, page, cache):
    """The text block (paragraph, cell, list item) that owns this glyph, from the document's own tree.

    The ParentTree entry is the element that directly owns the content item, but Chrome files a wrapped
    span's FRAGMENTS as separate /NonStruct elements (measured: one guide insight's three lines are three
    elements under one /P), and the report's paragraphs are /NonStruct leaves with no /P above them at all.
    So: climb to the nearest TEXT_BLOCK_ROLE; when there is none, the element itself is the block (a
    /NonStruct leaf whose /K are MCIDs is a text flow). An inline run inherits its parent's block.
    """
    for mcid in sorted(_mcids_at(spans, g[4])):
        key = (page.obj.objgen, mcid)
        if key in cache:
            el = cache[key]
        else:
            el = element(page, mcid)
            first = el
            for _ in range(32):
                if not isinstance(el, pikepdf.Dictionary):
                    el = None
                    break
                role = str(el.get("/S"))
                if role in TEXT_BLOCK_ROLES:
                    break
                if role in CONTAINER_ROLES:
                    el = None
                    break
                el = el.get("/P")
            if el is None and isinstance(first, pikepdf.Dictionary) and str(first.get("/S")) not in INLINE_ROLES:
                el = first                      # a /NonStruct leaf under no role element: it is the flow
            cache[key] = el
        if el is not None:
            return el
    return None

def _visual_lines(glyphs):
    """`[[glyph, ...]]` — one entry per visual line, in page order.

    Glyphs whose baselines differ by less than half an em are ONE line: a margin marker set beside a
    paragraph (measured: the guide's «١» sits 3 units off its text's baseline) must not become a line of its
    own, or the marker's line would pair with the next text line and take a space after a figure.
    """
    if not glyphs:
        return []
    sizes = sorted(g[9] for g in glyphs)
    med = sizes[len(sizes) // 2] or 1.0
    ys = sorted({g[0] for g in glyphs})
    clusters = [[ys[0]]]
    for y in ys[1:]:
        if y - clusters[-1][-1] <= 0.5 * med:
            clusters[-1].append(y)
        else:
            clusters.append([y])
    by_y = {}
    for g in glyphs:
        by_y.setdefault(g[0], []).append(g)
    return [[g for y in c for g in by_y[y]] for c in clusters]


def _theme_size(glyphs):
    sizes = sorted(g[9] for g in glyphs if not g[2].isspace())
    return sizes[len(sizes) // 2] if sizes else glyphs[0][9]


def _space_already_at(glyphs, y, x, size, rtl):
    """A space glyph already sits at (or just past) this line end — the boundary is present, don't add one."""
    lo, hi = (x - 1.5 * size, x + 0.5 * size) if rtl else (x - 0.5 * size, x + 1.5 * size)
    return any(g[0] == y and g[2].isspace() and lo <= g[10] <= hi for g in glyphs)


#: Instrumentation hook: a probe sets this list to record every candidate pair and the rule's decision.
#: None in production, so the writer's behaviour is identical with and without it.
SITE_LOG = None


def space_wrapped_lines(data, fontmap, st_of, stats, page=None, element=None, sites=None, same_baseline=False):
    """Put one mapped U+0020 at the logical end of every wrapped line whose source carries a space.

    The rule is the source's: a line break inside ONE text block (see `_line_block`) is where the browser
    collapsed a space, so the equivalent text carries one. A break between two blocks is not a space and
    gets none. No ink, and no glyph moves.

    WHERE the glyph goes: before the line's own first show (see the comment at the insertion), at the
    line's edge and baseline, in the line's own font and size.

    `same_baseline` (declared per document: `LINE_END_SPACE_SAME_BASELINE`) narrows «the line's own first
    show» to the shows on the SAME baseline as the line's end. A visual line also holds a list number set a
    unit off its text (`_visual_lines`). Once number and text are one list item, the first show in stream
    order is the number: the line-end space lands inside the number's text object, that object then spans two
    baselines, `merge_raised_short_blocks` takes it for a raised short block and draws the number last —
    inside its own sentence for a reader that follows draw order (measured on the report: 5 numbers in
    MuPDF, 5 in pdf.js).
    """
    if sites is None:
        sites = SITE_LOG
    glyphs = stream_glyphs(data, fontmap, st_of)
    if not glyphs:
        return data
    if element is None or page is None:
        stats["line_end_no_structure"] += 1
        return data
    spans = _mcid_spans(data)
    cache, cid_cache, inserts = {}, {}, []

    by_block = {}
    for g in glyphs:
        blk = _line_block(g, spans, element, page, cache)
        if blk is not None:
            by_block.setdefault(blk.objgen, []).append(g)

    for _bg, block_glyphs in by_block.items():
        lines = _visual_lines(block_glyphs)
        for upper, lower in zip(lines, lines[1:]):
            y, y2 = upper[0][0], lower[0][0]
            rtl = _run_is_rtl(upper)
            size = _theme_size(upper)
            if not (0.9 * size <= (y2 - y) <= 2.2 * size) or _run_is_rtl(lower) != rtl:
                continue
            # a whole line in a different size is another element, not a wrapped line: measured on the guide
            # p9, postprocess's repaired tree merged a 14.7 pt heading and a 12.8 pt paragraph into one
            # /NonStruct, and the second pass took their boundary for a wrap.
            if abs(_theme_size(lower) - size) > 0.05 * size:
                continue
            end = min(upper, key=lambda g: g[10]) if rtl else max(upper, key=lambda g: g[10] + _adv(g))
            start = _start_glyph(lower, rtl)
            last_char, next_first = end[2], start[2]
            end_x = end[10] if rtl else end[10] + _adv(end)
            rec = None
            if sites is not None:                   # instrumentation only: the rule's decision, per pair
                rec = {"page": list(page.obj.objgen), "y": y, "y2": y2, "size": round(size, 2),
                       "block": list(_bg), "end": last_char, "next": next_first,
                       "x": round(end_x, 2), "rtl": rtl, "action": None}
                sites.append(rec)
            if last_char in NO_SPACE_AFTER or last_char.isspace() or next_first.isspace():
                stats["line_end_no_space_in_source"] += 1
                if rec is not None: rec["action"] = "no_space_in_source"
                continue
            if _space_already_at(glyphs, end[0], end_x, size, rtl):
                stats["line_end_space_present"] += 1
                if rec is not None: rec["action"] = "space_present"
                continue

            # The show goes BEFORE the line's own `Tm`, as the first show of the line's text object: the
            # line is emitted in visual order, so its logical end (the leftmost glyph) is its FIRST show,
            # and the line's text object is reversed by every RTL reader — a space placed first becomes
            # the line's last logical character. Measured the other two ways: after the leftmost show's
            # bytes the space landed BETWEEN the last two letters (MuPDF read «الوثائق» as «الوثائ ق»),
            # and at the object's ET it belonged to the line drawn before (P2-8: two cells became one line).
            first = min((g for g in upper if not same_baseline or abs(g[0] - end[0]) <= 0.05),
                        key=lambda g: g[4])
            pre = data[max(0, first[4] - 400):first[4]]
            tms = list(re.finditer(rb"1 0 0 -1 [\d.]+ [\d.]+ Tm\n", pre))
            if not tms:
                stats["line_end_unresolved"] += 1
                continue
            at = max(0, first[4] - 400) + tms[-1].start()
            st = first[3]
            cid = _empty_space_cid(st, cid_cache)
            if cid is None:
                stats["line_end_unresolved"] += 1
                continue
            width = st.width.get(cid, st.dw) / 1000.0 * first[9]
            inserts.append((at, b"1 0 0 -1 %.7f %.7f Tm\n<%04X> Tj\n" % (end_x - width, end[0], cid)))
            stats["line_end_space"] += 1
            if rec is not None: rec["action"] = "inserted"

    if not inserts:
        return data
    out, last = [], 0
    for at, insert in sorted(inserts):
        out.append(data[last:at])
        out.append(insert)
        last = at
    out.append(data[last:])
    return b"".join(out)


def rows_of(glyphs):
    """`rows_from_lines(lines_of(glyphs))` — the page table for the tools that hold glyphs."""
    return rows_from_lines(lines_of(glyphs))


def page_rows(page, st_of):
    """The writer's table for a page. Its unit is ONE content stream — that is what the passes edit — so a page
    that splits its content over several streams is refused rather than silently flattened: a concatenated
    table could disagree with the per-stream table the writer actually used."""
    fontmap = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
    streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
    if len(streams) != 1:
        raise RuntimeError("page %s has %d content streams: the writer builds its table per stream, so a "
                           "flattened table could differ from the one it used" % (page.objgen, len(streams)))
    return rows_of(stream_glyphs(streams[0].read_bytes(), fontmap, st_of))


def direction_marks(data, fontmap, st_of, stats):
    """A Latin phrase inside an Arabic line is an isolate in the HTML, but the PDF carries no isolate: readers attach
    its brackets (and the sentence punctuation next to it) to the wrong side. Put invisible, zero-width direction
    marks where the isolate's edges were: LRM outside a bracket that belongs to the Latin run, RLM outside
    sentence punctuation that sits between the run and the line edge. No ink, no advance."""
    glyphs = stream_glyphs(data, fontmap, st_of)
    lines = lines_of(glyphs)                               # flow order: first appearance in the stream
    rows = rows_from_lines(lines)                          # (y, glyphs left to right, the line's text)
    ins = []                                               # (hex_start, glyph index to insert before, st, mark)
    objs = []                                              # (byte position, st, mark, signed) — a mark shown at the pen
    marks = []                                             # (byte position, whole instruction) — a mark with its own Tm
    # THE `ins`/`objs` PASS WALKS THE LINES IN FLOW ORDER — `lines_of`, NOT `rows`.
    # `FontState.mark_cid` hands out the next CID on the first use of a mark text, so this visit order is
    # written into `/ToUnicode`: visiting `rows` (descending page y) allocated LRM before RLM on the earlier
    # guide build and swapped 0x8B/0x8C against the golden layer (89ede771…), while main's flow order gives 0x8B=RLM,
    # 0x8C=LRM. The tail pass below needs `rows` for its neighbours; the two orders are not interchangeable.
    for line in lines.values():
        line = sorted(line, key=line_x)                  # left-to-right: lines_of groups, it does not order
        kinds = [bidi_kind(g[2]) if g[2].strip() else "S" for g in line]
        # A SIGN ATTACHED TO A NUMBER IS PART OF THE NUMBER (UAX#9: ES/ET adjacent to EN resolves to EN).
        # Without this, a leading `-` in an isolated LTR amount reads as a neutral at the line edge, the code
        # puts an RLM in front of it, and the sign jumps to the end of the amount in every reader — measured on
        # `mon-negative-table`: raw Chrome read `-6,006.965`, this function turned it into `6,006.965-`.
        #
        # THE SAME RULE FOR A CURRENCY SIGN — and this one is an adjustment to how PDFium decides, NOT a UAX#9
        # rule. W5 changes a run of terminators to numbers only when an EN touches it directly; here the template
        # prints `1,150.00 ⃁` with a SPACE between the two, so W5 does not fire and the sign stays ON. What was
        # measured: with the sign classified as a neutral run of its own at the line's left edge, this function
        # put an LRM in front of the amount, the LRM became the FIRST item of the amount's show, and PDFium's
        # generated space (`cpdf_textpage.cpp:1214-1347`, which reads `GetItemInfo(0)` of the object) moved from
        # between amount and sign to the sign's far side. Result: `1,150.00‎⃁` instead of `1,150.00 ⃁` in
        # `totals.payable` on all eight documents and in two sample rows — 11 cells that copied exactly. Treating
        # the sign (U+20A0..U+20CF) and the space that separates it as part of the amount keeps the run off the
        # line edge, so no mark is inserted and the space stands. Reached by measurement on the same page; the
        # right fix for the general case is a bidi implementation that agrees with PDFium's own table, which is a
        # declared limit of this module (`docs/invoice/f2b/gates.json`, `declared` — and `docs/invoice/f2b/plan.md`
        # §٦ lists the risks this change carries).
        for i, g in enumerate(line):
            if kinds[i] != "N": continue
            ch = g[2].strip()[:1]
            if not ch: continue
            if ch in SIGNS:
                if i + 1 < len(line) and kinds[i + 1] == "L": kinds[i] = "L"
            elif 0x20A0 <= ord(ch) <= 0x20CF:
                j = i + 1
                while j < len(line) and kinds[j] == "S": j += 1      # this template sets the sign off by a space
                if j < len(line) and kinds[j] == "L": kinds[i] = "L"
        i, n = 0, len(line)
        while i < n:
            if kinds[i] != "L": i += 1; continue
            j = i
            while True:                                               # extend over letters, and neutrals/spaces followed by more letters
                k = j + 1
                while k < n and kinds[k] in ("N", "S"): k += 1
                if k < n and kinds[k] == "L": j = k
                else: break
            a, b = i, j
            left_attached = a > 0 and line[a - 1][2] in OPEN
            right_attached = b + 1 < n and line[b + 1][2] in CLOSE
            if left_attached: a -= 1
            if right_attached: b += 1
            if left_attached: ins.append((line[a], 0, LRM))
            # A PREFIX SIGN ATTACHED TO THE HEAD OF AN L-RUN MID-LINE (guide p13 `@Voice`): UAX#9 lets the
            # leading neutral follow the surrounding RTL context, so PDFKit drops the sign to the far side
            # (`Voice@` — measured with PDFKit selection on guide p13). An LRM in front of the sign pins the
            # token into an L run: synthetic page 3 of round 2026-12-19c `at-voice-encodings.pdf` reads
            # `@Voice` with it and `Voice@` without it. Skip when a direction mark already precedes the sign:
            # the PR #94 lines (`#593…` after their RLM) read correctly as they stand.
            if (a > 0 and _prefix_attached(line[a - 1], line[a])
                    and unicodedata.bidirectional(line[a][2][:1]) == "L"
                    and any(k == "R" for k in kinds)):
                ins.append((line[a - 1], 0, LRM))
            if right_attached: ins.append((line[b], 1, LRM))
            # A SIGNED NUMBER closes with an LRM drawn in a TEXT OBJECT OF ITS OWN (see `objs`).
            # Measured four ways: an LRM inside the amount's own `Tj` extends that run's bounding box, and
            # PDFium then sorts the amount BEFORE the Arabic word in the row (pdfium/pdfkit exact flip
            # 1/0 <-> 0/1 with the mark at either edge). Preview, meanwhile, needs the mark to read
            # `-6,006.965` instead of `6,006.965-` on the page that prints the sign first.
            if (not right_attached and line[a][2].strip() in SIGNS
                    and any(kinds[m] == "L" for m in range(a, b + 1))):
                # Both edges when the amount stands mid-line (a paragraph): the left edge separates it from the
                # Arabic before it, the right edge from the Arabic after it. At the line's own left edge there is
                # nothing to separate from — and a mark there moved PDFium's run boundary in the table.
                if a > 0:
                    # `line[a][4]` is the first hex digit INSIDE `<...>`; inserting there would corrupt the
                    # show. The object goes before the whole show, i.e. at the `<`.
                    objs.append((max(0, line[a][4] - 1), line[a][3], LRM, True))
                objs.append((line[b][7], line[b][3], LRM, True))        # after the last digit's show
            if True:                                                  # punctuation between the run and the LEFT line edge
                k = a - 1
                while k >= 0 and kinds[k] in ("N", "S"): k -= 1
                if k < 0 and a > 0 and any(kinds[m] == "N" for m in range(a)):
                    first = next(m for m in range(a) if kinds[m] == "N")
                    ins.append((line[first], 0, RLM))
                    # A PREFIX SIGN ATTACHED TO THE HEAD OF THE L-RUN (`#593531962`, `@Voice`, `$12`, `€5`)
                    # is part of the token, not sentence punctuation: RLM before it is kept (the token keeps
                    # its own line/run), but the LRM before the run is NOT added. Measured 2026-12-19 on
                    # guide p14: with the LRM, Preview and PDFium read `593531962 #`; without it, both read
                    # `#593531962` in order while MuPDF keeps the code on its own line as before.
                    if not left_attached and not _prefix_attached(line[first], line[a]):
                        ins.append((line[a], 0, LRM))
            i = j + 1
    # THE ADDRESS TAIL (see `tail_extents`): one RLM at each edge of a run that carries no strong RTL
    # letter, so UAX #9 P2/P3 gives the run a right-to-left direction and a reader reverses it once.
    #
    # THE MARK IS PLACED BY AN EXPLICIT `Tm`, AT THE END OF ITS GLYPH'S TEXT OBJECT. Measured four
    # ways on `Simplified_Invoice` (the file whose tail shares a baseline with Arabic): a mark spliced
    # as a bare show at the pen — the shape the signed amounts below use — leaves the tail in visual
    # order, while the same mark with its own `Tm`, appended at the end of the block, makes Preview
    # read `Riyadh، 23333، SA`. The `Tm` is safe exactly because it is LAST in its object: every
    # Chrome block opens with its own `Tm`, so nothing after it inherits the origin it sets.
    #
    # `rows`, not the flow order above: `tail_extents` reads the row and its neighbours from the page
    # table. The visit above fixes the ins/objs allocation order; this pass's own mark_cid calls run
    # BEFORE those allocations (tail, then ins, then objs), so moving it can renumber the marks on a page
    # with a tail. MEASURED on the 19 accepted corpus documents: the layer moves only on
    # `standard-no-crn` (tail=4, ins=8); on `standard-clear`, `simplified` and the notes the marks land in
    # different fonts or on the same mark text, so the move leaves the bytes identical. The four golden
    # documents carry no tail at all, so parity cannot see this order; `test_invoice_layer_seal.py` pins
    # it on `standard-no-crn` with that move as its mutation. On a second pass this pass adds nothing (a
    # run whose edge already carries RLM is skipped in `tail_extents`).
    for row_index, (_y, line, _line_text) in enumerate(rows):
        extent = tail_extents(rows, row_index)
        for t_first, t_last in extent:
            first_glyph, last_glyph = line[t_first], line[t_last]
            # Geometry through `_view`, the same reader `tail_extents` and `edges` use: a mark placed by a
            # second, hand-rolled advance calculation is the drift this module already paid for once.
            for glyph, x in ((first_glyph, _view(first_glyph)[1]),
                             (last_glyph, _view(last_glyph)[1] + _view(last_glyph)[3])):
                c = glyph[3].mark_cid(RLM)
                if c is None: continue
                # THE `ET` MUST BE THIS GLYPH'S OWN. `find` returns the first `ET` anywhere after the show;
                # if the object has none (a malformed or non-Chrome stream) the hit could belong to the NEXT
                # object, and a `Tm` planted there would move that object's glyphs. A `BT` between the show
                # and the hit proves the object ended without one, so the site is skipped, not guessed.
                # (Hex strings hold only 0-9A-F, so `BT` cannot appear inside one.)
                end = data.find(b"ET", glyph[7])
                if end < 0 or b"BT" in data[glyph[7]:end]: continue
                marks.append((end, b"%s %.2f Tf 1 0 0 -1 %.4f %.4f Tm <%04X> Tj\n"
                              % (glyph[8].encode(), _view(glyph)[2], x, y_of(glyph), c)))
                stats["tail_marks"] += 1
    edit_marks = {}
    for g, after, mark in ins:
        c = g[3].mark_cid(mark)
        if c is None: continue
        edit_marks.setdefault(g[4], []).append((g[5] + after, c)); stats["dir_marks"] += 1
    # ONE list of operations on the ORIGINAL bytes, applied from the end. A mark inside a show's hex makes the
    # string longer, and the separate objects are inserted at byte positions measured on that same original
    # data: two passes, the first changing lengths, left every later position stale — it cut a `Tf` in half
    # (`/F5 12.80 <066A> Tj00002 Tf`, measured on `standard-rounding`, which then failed to build at all).
    ops = []
    for start, adds in edit_marks.items():
        end = data.index(b">", start)
        h = data[start:end].decode()
        cids = [h[i:i + 4] for i in range(0, len(h), 4)]
        for idx, c in sorted(adds, reverse=True): cids.insert(idx, "%04X" % c)
        ops.append((start, end, "".join(cids).encode()))
    # The separate objects go at the END of the stream: a zero-advance, zero-bbox glyph has no paint, and text
    # order in every reader is decided by position, not by stream order. Nothing inside the number's own `Tj`
    # is touched, so its bounding box — and PDFium's ordering of the row — does not move.
    inserts: dict[int, list[bytes]] = {}
    for pos, st, mark, signed in objs:
        c = st.mark_cid(mark, signed=signed)
        if c is None: continue
        inserts.setdefault(pos, []).append(b" <%04X> Tj" % c)     # a show of its own, at the pen
        stats["dir_marks"] += 1
    for pos, body in marks:
        inserts.setdefault(pos, []).append(body)
    # Several insertions at one byte position must land in the order they were built, so they are joined
    # here rather than queued as separate (pos, pos) operations — two operations at one position apply in
    # reverse order, which silently reverses two marks on one line.
    for pos, bodies in inserts.items():
        ops.append((pos, pos, b"".join(bodies)))
    out = bytearray(data)
    for start, end, replacement in sorted(ops, key=lambda t: t[0], reverse=True):
        out[start:end] = replacement
    return bytes(out)


BLOCK = re.compile(rb"BT\n(?:(?!ET\n).)*?ET\n", re.S)
TM_Y = re.compile(rb"1 0 0 -1 [\d.]+ ([\d.]+) Tm")
ONE_TJ = re.compile(rb"<([0-9A-Fa-f]{4})> Tj")
# EMC, then one space drawn on its own (Tm + Td/Tj), then the next reversed run
RUN_GAP = re.compile(rb"EMC\n\s*((?:1 0 0 -1 [\d.]+ [\d.]+ Tm\n)?-?[\d.]+ -?[\d.]+ Td\s+(?:3 Tr )?<[0-9A-Fa-f]{4}> Tj(?: 0 Tr)?\n)\s*/ReversedChars BMC\n")
MC_TOK = re.compile(rb"^(/[A-Za-z][^\n]*? (?:BDC|BMC)|EMC)\n", re.M)    # one marked-content open or close per line


def join_lines(data, fontmap, st_of, stats):
    """Skia paints one BT..ET per word and per space, the space in a different (Latin) subset font.
      * pdf.js starts a new text item at every font change, so it never sees a whole Arabic line and returns its
        words in visual order -> draw each space with a blank glyph of the NEIGHBOURING word's font;
      * MuPDF forgets the text direction at every BT, so a space cannot inherit it and each word is reversed alone
        -> merge the adjacent text objects of a line into one BT..ET.
    Nothing is painted differently: a space has no ink and every block sets its own Tm."""
    out, pos, group = [], 0, []      # group: [block bytes, font at start, font at end, is_space, tm_y]
    font = (None, "0")

    def text_of(body, f):
        txt, cur = "", f
        for t in TOK.finditer(body):
            if t.group(1): cur = (t.group(1).decode(), t.group(2).decode())
            elif t.group(5):
                F = fontmap.get(cur[0]); st = st_of(F) if F is not None and F.get("/Subtype") == "/Type0" else None
                h = t.group(5).decode()
                for i in range(0, len(h), 4):
                    c = int(h[i:i + 4], 16); txt += (st.map.get(c) or st.base(c) or "?") if st else "?"
        return txt, cur

    def flush():
        if len(group) > 1:
            # A TEXT SHOW BETWEEN A PUNCTUATION MARK AND ITS WORD MAKES PREVIEW READ A SPACE THERE.
            # Chrome paints a punctuation mark in a text object of its own right before the word it follows,
            # so a hoisted-marks object left before that word sits exactly between the two: PDFKit `selection`
            # returned `ليُنسخ :` instead of `ليُنسخ:` and `أصلًا .` instead of `أصلًا.` (report p6), and the
            # same split appears on every word carrying a mark that is followed by punctuation. When the
            # object before a marks object ends in a punctuation glyph, paint the marks object one object
            # EARLIER: in front of that punctuation. The mark stays before its own letters (same paint
            # order -> no pixel moves; every position is an absolute Tm/Td), and the punctuation stays
            # adjacent to its word because the marks object no longer lands between them. Moving marks
            # more widely reorders lines for PDFKit's run builder and scrambled the paragraph order on
            # report p6 (measured).
            order, i = [], 0
            while i < len(group):
                if (i + 1 < len(group) and HM in group[i + 1][0] and HM not in group[i][0]
                        and (text_of(group[i][0], group[i][1])[0].rstrip()[-1:] or "x") in ".:،؛؟!…"):
                    # the word's own block can itself open with a zero-width RLM glyph that hoist_marks put
                    # before a mark-first block: that show would sit between the punctuation and the word.
                    # It is MOVED, not dropped, to just before the word's first glyph show (after its Td
                    # positioning, where the mark glyphs are): deleting it let PDFium's bidi segmenter
                    # read the punctuation and the mark's letter as one LeftWeak run and reverse them —
                    # `ثانٍ.` came out `ثان.ٍ` (report p12, measured: 41 → 42). In front of the mark show
                    # the RLM is still the punctuation/letter boundary, and Preview no longer reads a
                    # space there (`preview_hits` 0; PDFium p12: 40 — better than main's 41).
                    if i + 2 < len(group) and text_of(group[i + 2][0], group[i + 2][1])[0].startswith(RLM):
                        m_rl = re.search(rb"3 Tr <[0-9A-Fa-f]{4}> Tj \d+ Tr\n", group[i + 2][0])
                        if m_rl:
                            body = group[i + 2][0][:m_rl.start()] + group[i + 2][0][m_rl.end():]
                            m_show = re.search(rb"(?:3 Tr )?<[0-9A-Fa-f]{4}> Tj", body)
                            if m_show:
                                body = body[:m_show.start()] + m_rl.group(0) + body[m_show.start():]
                                stats["rlm_line_start"] -= 1
                            group[i + 2][0] = body
                    order += [i + 1, i]; i += 2
                else:
                    order.append(i); i += 1
            seen = [False]                                           # is the font in force known from a Tf inside this line?
            for g in group: seen.append(seen[-1] or bool(TF.search(g[0])))
            for i, g in enumerate(group):
                if not g[3]: continue
                pj = next((j for j in range(i - 1, -1, -1) if not group[j][3]), None)
                nj = next((j for j in range(i + 1, len(group)) if not group[j][3]), None)
                if pj is not None and seen[pj + 1]: nf = group[pj][2]
                elif nj is not None and TF.search(group[nj][0]) and TF.search(group[nj][0]).start() < TJ.search(group[nj][0]).start():
                    t = TF.search(group[nj][0]); nf = (t.group(1).decode(), t.group(2).decode())
                else: continue
                sf = g[2]
                if not seen[i + 1] or nf[0] == sf[0]: continue           # the space's own font must be known too
                Fn, Fs = fontmap.get(nf[0]), fontmap.get(sf[0])
                if Fn is None or Fs is None or Fn.get("/Subtype") != "/Type0": continue
                sn, ss = st_of(Fn), st_of(Fs)
                m = ONE_TJ.search(g[0]); cid = int(m.group(1), 16)
                adv = ss.neww.get(cid, ss.width.get(cid, ss.dw)) / 1000 * float(sf[1])
                sc = sn.space_cid(round(adv / float(nf[1]) * 1000, 4))
                if sc is None: continue
                body = TF.sub(b"", g[0])                               # the space no longer selects the Latin font
                k = ONE_TJ.search(body)
                at = k.start()
                g[0] = (body[:at] + b"%s %s Tf 3 Tr <%04X> Tj %d Tr"
                        % (nf[0].encode(), nf[1].encode(), sc, restore_mode(body, at)) + body[k.end():])
                g.append(nf); stats["space_refont"] += 1
            # PDFium keeps consecutive objects on one line while they are vertically closer than a fraction of their
            # widths, then sorts that line by x: the last hoisted mark would land inside the line's first word. End the
            # marks with an invisible copy just far enough above the line (same glyph, Tr 3: no pixels).
            # Only for marks that open the line: in the middle of a line the separator would cut the line for MuPDF.
            for i, g in enumerate(group[:1]):
                if HM not in g[0] or HM in group[i + 1][0]: continue
                f, w, n = group[i + 1][1], 0.0, 0
                for t in TOK.finditer(group[i + 1][0]):
                    if t.group(1): f = (t.group(1).decode(), t.group(2).decode())
                    elif t.group(5):
                        F = fontmap.get(f[0])
                        if F is None or F.get("/Subtype") != "/Type0": break
                        st = st_of(F); c = int(t.group(5)[:4], 16); n += 1
                        w = max(w, st.neww.get(c, st.width.get(c, st.dw)) / 1000 * float(f[1]))
                        if n == 2: break
                size, y, last = 0.0, 0.0, None
                for t in HT.finditer(g[0]):
                    if t.group(1): size = float(t.group(2))
                    elif t.group(3): y = 0.0
                    elif t.group(4): y += float(t.group(5))
                    elif t.group(6): last = t.group(6)[:4]
                if last and size:
                    g[0] = (g[0][:-7] + b"0 %.7f Td 3 Tr <%s> Tj %d Tr\nEMC\nET\n"
                            % (-max(SEP_MIN * size, SEP_W * w) - y, last, restore_mode(g[0], len(g[0]) - 7)))
            seen_order = {}                                              # font known before block i, in paint order
            known = False
            for i in order:
                seen_order[i] = known
                known = known or bool(TF.search(group[i][0]))
            # every block must start in the font it originally started in, and the line must leave the font state
            # it originally left; then drop each Tf that changes nothing (pdf.js starts a new item at every Tf)
            parts, actual, changed = [], None, False
            for i in order:
                g = group[i]
                first_tf, first_tj = TF.search(g[0]), TJ.search(g[0])
                own = first_tf and first_tj and first_tf.start() < first_tj.start()
                if changed and seen_order[i] and not own and actual != g[1]:
                    parts.append(b"%s %s Tf\n" % (g[1][0].encode(), g[1][1].encode())); actual = g[1]
                for t in TF.finditer(g[0]): actual = (t.group(1).decode(), t.group(2).decode())
                if len(g) > 5: changed = True
                parts.append(g[0])
            merged = b"".join(parts).replace(b"ET\nBT\n", b"")
            if changed and actual != group[-1][2]:
                merged = merged[:-3] + b"%s %s Tf\nET\n" % (group[-1][2][0].encode(), group[-1][2][1].encode())
            cur, keep, p = None, [], 0
            for t in TF.finditer(merged):
                f = (t.group(1).decode(), t.group(2).decode())
                keep.append(merged[p:t.start()]); p = t.end()
                if f != cur: keep.append(t.group(0)); cur = f
                elif merged[p:p + 1] == b"\n": p += 1
            keep.append(merged[p:]); merged = b"".join(keep)
            # one /ReversedChars region per run of Arabic words: a region boundary also starts a new pdf.js item.
            # The EMC the pattern consumes must close a /ReversedChars region: a hoisted-marks /Span now ends
            # right before the space of the next run, and consuming its EMC would leave the Span open over the
            # rest of the line (the reader would take everything after the mark as ActualText).
            kept, p, sc, stk, n = [], 0, 0, [], 0
            for m in RUN_GAP.finditer(merged):
                for t in MC_TOK.finditer(merged, sc, m.start()):
                    if t.group(1) == b"EMC":
                        if stk: stk.pop()
                    else: stk.append(t.group(0).split(b" ")[0])
                sc = m.start()
                if stk and stk[-1] == b"/ReversedChars":
                    kept.append(merged[p:m.start()]); kept.append(m.group(1)); p = m.end(); n += 1
            kept.append(merged[p:]); merged = b"".join(kept)
            out.append(merged); stats["lines_joined"] += 1; stats["rtl_runs_joined"] += n
        else:
            out.extend(g[0] for g in group)
        group.clear()

    for m in BLOCK.finditer(data):
        between = data[pos:m.start()]
        if between.strip(): flush()
        body = m.group(0); tm = TM_Y.search(body); y = tm.group(1) if tm else None
        txt, endfont = text_of(body, font)
        if group and (y is None or y != group[-1][4]): flush()
        if not group: out.append(between)
        is_space = bool(txt) and txt.isspace() and len(ONE_TJ.findall(body)) == 1 and len(TJ.findall(body)) == 1
        group.append([body, font, endfont, is_space, y]); font = endfont; pos = m.end()
        if y is None: flush()
    flush(); out.append(data[pos:])
    return b"".join(out).replace(HM, b"")


def drawn_width_mismatches(path):
    """Drawn glyphs (text render mode other than 3) whose width in the font dictionary differs from the embedded font
    program by more than 1/1000 em -> sorted [(base font, cid, dictionary width, font width)]. This is what PDF/A
    6.2.11.5 and PDF/UA 7.21.5 forbid. veraPDF 1.28.2 reports fewer: it does not repeat a check across pages (page 6
    of an old build alone: 27 failures; that whole file: 22), so its count is a verdict, not an inventory. Every pair
    veraPDF reported is in this list; both give zero on the same builds."""
    tok = re.compile(rb"(/F\w+)\s+[\d.]+\s+Tf|\b([0-7]) Tr\b|<([0-9A-Fa-f]+)> Tj|\b(q|Q)\b")
    bad = set()
    with pikepdf.open(path) as pdf:
        cache = {}
        for page in pdf.pages:
            fonts = page.Resources.get("/Font", {})
            data = b"".join(c.read_bytes() + b"\n" for c in (page.Contents if isinstance(page.Contents, pikepdf.Array) else [page.Contents]))
            font, tr, stack = None, 0, []
            for t in tok.finditer(data):
                if t.group(1): font = t.group(1).decode()
                elif t.group(2): tr = int(t.group(2))
                elif t.group(4): 
                    if t.group(4) == b"q": stack.append((font, tr))
                    elif stack: font, tr = stack.pop()
                elif tr != 3 and font in fonts and fonts[font].get("/Subtype") == "/Type0":
                    F = fonts[font]; key = F.objgen
                    if key not in cache:
                        D = F.DescendantFonts[0]
                        tt = TTFont(io.BytesIO(D.FontDescriptor.FontFile2.read_bytes()), lazy=True)
                        m = D.get("/CIDToGIDMap"); gidmap = m.read_bytes() if isinstance(m, pikepdf.Stream) else None
                        cache[key] = (str(F.BaseFont)[1:], parse_w(D.get("/W", [])), float(D.get("/DW", 1000)), tt["hmtx"], tt.getGlyphOrder(), 1000 / tt["head"].unitsPerEm, gidmap)
                    name, W, dw, hmtx, order, k, gidmap = cache[key]
                    h = t.group(3).decode()
                    for i in range(0, len(h), 4):
                        cid = int(h[i:i + 4], 16)
                        gid = cid if gidmap is None else int.from_bytes(gidmap[2 * cid:2 * cid + 2], "big")
                        fw = hmtx[order[gid]][0] * k if gid < len(order) else 0.0
                        if abs(W.get(cid, dw) - fw) > 1: bad.add((name, cid, round(W.get(cid, dw), 2), round(fw, 2)))
    return sorted(bad)


class FontStates:
    """One cache for one `process()` call: build each font's state once, on first use.

    Get-then-insert, NOT `states.setdefault(F.objgen, FontState(F))`: a `setdefault` default is
    evaluated on EVERY call, so that spelling built a whole FontState — a TTFont load plus a full
    `glyf` decompile — once per call and kept only the first (measured: 1,709 constructions for three
    fonts on the one-page invoice, 39,205 for thirteen on the guide). A bad map still raises CMapError
    on the first call, and nothing is stored for it.

    It is a class, not a closure, because `process()` must also reach the built states at the end
    (`finish()` writes the maps back). And it is published here because the writer and every page
    reader take the state through a CALLABLE (`pen_offsets`, `hoist_marks`, `close_gaps`,
    `stream_glyphs`, `page_rows`, `direction_marks`, `join_lines`): a second get-then-insert in a
    caller is a second owner of this rule, and the copies drift — the gate,
    `experiments/f2d/f2d_gap_stats.py` and `f2d_tail_sites.py` each hand-rolled one.
    """

    def __init__(self):
        self._by_objgen = {}

    def __call__(self, F):
        st = self._by_objgen.get(F.objgen)
        if st is None:
            st = FontState(F)
            self._by_objgen[F.objgen] = st
        return st

    def values(self):
        return self._by_objgen.values()


def _marker_graphic_state(ops):
    """Active graphics-state restore ops before every op."""
    def cp(s): return {k: (list(v) if isinstance(v, list) else v) for k, v in s.items()}
    def restore(s):
        ro = []
        for k in ("fill", "stroke"):
            if s[k] is not None: ro.append(s[k])
        ro.extend(s["gs"])
        for k in ("tr", "tc", "tw", "tz", "tl", "ts"):
            if s[k] is not None: ro.append(s[k])
        return ro
    st = {"fill": None, "stroke": None, "gs": [], "tr": None, "tc": None, "tw": None,
          "tz": None, "tl": None, "ts": None}
    stack, out = [], []
    for ins in ops:
        out.append(restore(st)); op = str(ins.operator)
        if op == "q": stack.append(cp(st))
        elif op == "Q":
            if stack: st = stack.pop()
        elif op in ("rg", "g", "k", "sc", "scn"): st["fill"] = ins
        elif op in ("RG", "G", "K", "SC", "SCN"): st["stroke"] = ins
        elif op == "gs": st["gs"].append(ins)
        elif op == "Tr": st["tr"] = ins
        elif op == "Tc": st["tc"] = ins
        elif op == "Tw": st["tw"] = ins
        elif op == "Tz": st["tz"] = ins
        elif op == "TL": st["tl"] = ins
        elif op == "Ts": st["ts"] = ins
    return out


def _marker_geom(ops, start, end):
    """Show origins, last-show baseline, last show x and the active font size inside [start, end]."""
    xs, ys = [], []
    tm = tlm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0); stack = []
    size = None; nth = 0; tf_size = 12.0
    for ins in ops[start:end + 1]:
        o = str(ins.operator)
        if o == "q": stack.append(tm)
        elif o == "Q":
            if stack: tm = stack.pop()
        elif o == "BT": tm = tlm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif o == "Tf" and len(ins.operands) >= 2:
            try: tf_size = float(ins.operands[1])
            except Exception: pass
        elif o == "Tm" and len(ins.operands) >= 6:
            tm = tlm = tuple(float(v) for v in ins.operands[:6])
        elif o in ("Td", "TD") and len(ins.operands) >= 2:
            tlm = (tlm[0], tlm[1], tlm[2], tlm[3], tlm[4] + float(ins.operands[0]),
                   tlm[5] + float(ins.operands[1])); tm = tlm
        elif o in ("Tj", "TJ"):
            nth += 1; xs.append(tm[4]); ys.append(tm[5]); size = tf_size
    return {"n": nth, "xs": xs, "ys": ys, "last_x": xs[-1] if xs else None,
            "last_y": ys[-1] if ys else None, "first_y": ys[0] if ys else None,
            "size": size or tf_size, "min_x": min(xs) if xs else None, "max_x": max(xs) if xs else None}


def merge_raised_short_blocks(src, dst):
    """Fuse a short marked-content text block sitting on a slightly raised/lowered baseline into its line.

    Geometric rule (no class names, no page numbers):
      * a top-level marked-content unit is *short* when it has 1–3 text-show ops;
      * its last-show baseline differs from a neighbour non-short unit's baseline by more than 0.05
        and at most 0.45 × font size (font size read from the unit's Tf), i.e. it lies in the same
        line band but not on the line's baseline;
      * it is horizontally adjacent to that line (gap ≤ 2.5 × font size).
    The short unit and the same-baseline line units it touches (connected by horizontal gaps
    ≤ 2.5 × font size) become one BT in x order, restoring graphics state per unit.  The short
    unit's MCID BDC opens first and wraps the nested line-unit BDCs; the short unit's own glyphs are
    drawn last, so the glyph sequence is the x-order merge that fixes the copy while the badge's
    MCID stays ahead in draw order (the screen-reader draw-order gate compares structure to draw).
    Same-baseline tables (0 offset) are never touched.
    """
    import os, tempfile, shutil
    from stream_ops import unparse_hex_text
    stats = {"pages": 0, "groups_merged": 0, "units": 0}
    pdf = pikepdf.open(src)
    for page in pdf.pages:
        stats["pages"] += 1
        contents = page.obj.get("/Contents")
        if contents is None: continue
        streams = list(contents) if isinstance(contents, pikepdf.Array) else [contents]
        for cs in streams:
            if not isinstance(cs, pikepdf.Stream): continue
            data = cs.read_bytes()
            try:
                ops = list(pikepdf.parse_content_stream(pikepdf.Stream(pdf, data)))
            except Exception:
                continue
            root = {"children": []}; stack = [root]; bt_depth = 0
            for i, ins in enumerate(ops):
                o = str(ins.operator)
                if o == "BT": bt_depth += 1
                elif o == "ET": bt_depth = max(0, bt_depth - 1)
                elif o in ("BDC", "BMC"):
                    node = {"open": i, "close": len(ops)}
                    if bt_depth == 0 and stack[-1] is root: root["children"].append(node)
                    stack.append(node)
                elif o == "EMC" and len(stack) > 1:
                    stack.pop()["close"] = i
            units = []
            for n in root["children"]:
                inner = ops[n["open"] + 1:n["close"]]
                bts = [k for k, x in enumerate(inner) if str(x.operator) == "BT"]
                ets = [k for k, x in enumerate(inner) if str(x.operator) == "ET"]
                if len(bts) != 1 or len(ets) != 1 or bts[0] >= ets[0]: continue
                g = _marker_geom(ops, n["open"], n["close"])
                if g["n"] == 0: continue
                units.append({"n": n, "g": g, "open": n["open"], "close": n["close"]})
            if len(units) < 2: continue
            gsigs = _marker_graphic_state(ops)
            unit_at = {u["open"]: u for u in units}
            merges = []
            used = set()
            for su in units:
                if not (2 <= su["g"]["n"] <= 3) or su["g"]["last_y"] is None: continue
                y_vals = su["g"]["ys"]; yb = su["g"]["last_y"]; sb = su["g"]["size"]
                # geometric mixed-baseline short block: one of its own shows lies on a candidate line's
                # baseline, another sits slightly off it (the pattern Chrome emits for a badge/leading space)
                if max(y_vals) - min(y_vals) <= 0.05: continue
                neigh = []
                for lu in units:
                    if lu is su or lu["g"]["n"] <= 3 or lu["g"]["last_y"] is None: continue
                    dy = abs(yb - lu["g"]["last_y"])
                    if 0.05 < dy <= 0.45 * max(sb, lu["g"]["size"]):
                        gap = abs(su["g"]["last_x"] - min(max(su["g"]["last_x"], lu["g"]["min_x"]), lu["g"]["max_x"]))
                        if gap <= 2.5 * max(sb, lu["g"]["size"]):
                            neigh.append(lu)
                if not neigh: continue
                # grow same-baseline run around the nearest neighbour
                base_y = neigh[0]["g"]["last_y"]; base_sz = neigh[0]["g"]["size"]
                group = {su["open"]: su}
                for lu in units:
                    if lu["g"]["last_y"] is not None and abs(lu["g"]["last_y"] - base_y) <= 0.05:
                        group[lu["open"]] = lu
                # keep only units horizontally connected to the short block via gap <= 2.5*size
                ordered = sorted(group.values(), key=lambda u: u["g"]["min_x"])
                if len(ordered) < 2: continue
                span_x0 = min(u["g"]["min_x"] for u in ordered); span_x1 = max(u["g"]["max_x"] for u in ordered)
                ox = (su["g"]["last_x"] - span_x0) / max(1.0, span_x1 - span_x0)
                # ensure short block is horizontally near the line cluster
                gap_cluster = 0.0 if span_x0 <= su["g"]["last_x"] <= span_x1 else min(
                    abs(su["g"]["last_x"] - span_x0), abs(su["g"]["last_x"] - span_x1))
                if gap_cluster > 2.5 * max(sb, base_sz): continue
                key = tuple(sorted(n["open"] for n in group.values()))
                if key in used: continue
                used.add(key); merges.append({"group": list(group.values()), "short": su})
            if not merges: continue
            new_ops = list(ops); changed = 0
            safe_gap = {"rg", "RG", "g", "G", "k", "K", "sc", "scn", "SC", "SCN", "gs",
                        "Tr", "Tc", "Tw", "Tz", "TL", "Ts"}
            for m in reversed(merges):
                grp = sorted(m["group"], key=lambda u: u["g"]["max_x"])
                by_stream = sorted(grp, key=lambda u: u["open"])
                gap_ok = True
                for a, b in zip(by_stream, by_stream[1:]):
                    for x in ops[a["close"] + 1:b["open"]]:
                        if str(x.operator) not in safe_gap:
                            gap_ok = False; break
                    if not gap_ok: break
                if not gap_ok: continue
                start = min(u["open"] for u in grp); end = max(u["close"] for u in grp)
                # do not swallow any non-grouped unit inside the span
                inside_ids = {id(unit_at[k]) for k in unit_at if start <= k <= end}
                if inside_ids - {id(u) for u in grp}: continue
                def _inner_text(u):
                    inner = ops[u["open"] + 1:u["close"]]
                    bts = [k for k, x in enumerate(inner) if str(x.operator) == "BT"]
                    ets = [k for k, x in enumerate(inner) if str(x.operator) == "ET"]
                    return inner[bts[0] + 1:ets[0]]

                merged = [pikepdf.ContentStreamInstruction([], pikepdf.Operator("BT"))]
                short = m["short"]
                # Open the short unit's marked-content first (its MCID stays ahead in draw order, so the
                # structure tree and the paint order keep the badge before the line it introduces), nest the
                # same-baseline line units inside it, then draw the short unit's own glyphs last — the glyph
                # sequence is the x-order merge that fixes the copy; only the BDC nesting order changes.
                merged.extend(gsigs[short["open"]])
                merged.append(ops[short["open"]])
                for u in grp:
                    if u is short:
                        continue
                    merged.extend(gsigs[u["open"]])
                    merged.append(ops[u["open"]])
                    merged.extend(_inner_text(u))
                    merged.append(ops[u["close"]])
                merged.extend(gsigs[short["open"]])
                merged.extend(_inner_text(short))
                merged.append(ops[short["close"]])
                merged.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("ET")))
                if end + 1 < len(gsigs):
                    merged.extend(gsigs[end + 1])
                new_ops[start:end + 1] = merged
                changed += 1
                stats["groups_merged"] += 1; stats["units"] += len(grp)
            if changed:
                cs.write(unparse_hex_text(new_ops))
    if stats["groups_merged"]:
        d = os.path.dirname(os.path.abspath(dst))
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=d); os.close(fd)
        try:
            pdf.save(tmp); os.replace(tmp, dst)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    else:
        pdf.close()
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copyfile(src, dst)
    return stats


# --- fitting PDFium's two line-layout guesses ------------------------------------------------------------
#
# `conformance/pdfium_layout.py` states the two rules. Both are answered the same way: a glyph's ADVANCE is
# changed (an alias CID over a copy of the outline, so /W and hmtx agree) while every show stays at the same
# position. Nothing moves on the page and nothing moves in the stream, so the other readers see the same file.
LAYOUT_TOK = re.compile(
    rb"(/F\w+)\s+([\d.]+)\s+Tf|((?:-?[\d.]+\s+){6})Tm\b|((?:-?[\d.]+\s+){6})cm\b|(-?[\d.]+) (-?[\d.]+) Td\b"
    rb"|<([0-9A-Fa-f]+)>\s*Tj\b|(?<![/\w.])(BT|ET|q|Q)(?![\w*])")


def _matmul(a, b):
    """`a` then `b`, both PDF matrices [a b c d e f]."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _inked(st, cid):
    """Does the glyph this CID draws have an outline? PDFium skips a text object of no width, and a blank
    glyph's box has none (measured on the guide and the report: the two agree on every one of 24,089 shows)."""
    gid = st.gid.get(cid, cid)
    order = st.tt.getGlyphOrder()
    return gid >= len(order) or st.tt["glyf"][order[gid]].numberOfContours != 0


def layout_shows(data, fontmap, st_of):
    """Every show of one content stream in stream order, in page space: what PDFium's line layout reads."""
    identity = (1, 0, 0, 1, 0, 0)
    ctm, stack, line, pen, size, st, moved, out = identity, [], identity, 0.0, 0.0, None, True, []
    for t in LAYOUT_TOK.finditer(data):
        if t.group(1):
            F = fontmap.get(t.group(1).decode())
            st = st_of(F) if F is not None and F.get("/Subtype") == "/Type0" else None
            size = float(t.group(2))
        elif t.group(3):
            line, pen, moved = tuple(float(v) for v in t.group(3).split()), 0.0, True
        elif t.group(4):
            ctm = _matmul(tuple(float(v) for v in t.group(4).split()), ctm)
        elif t.group(5):
            line, pen, moved = _matmul((1, 0, 0, 1, float(t.group(5)), float(t.group(6))), line), 0.0, True
        elif t.group(7):
            if st is not None:
                codes = [int(t.group(7)[i:i + 4], 16) for i in range(0, len(t.group(7)), 4)]
                units = [st.neww.get(c, st.width.get(c, st.dw)) for c in codes]
                page = _matmul(_matmul((1, 0, 0, 1, pen, 0), line), ctm)
                scale = (page[0] ** 2 + page[1] ** 2) ** 0.5
                out.append({
                    "at": t.start(7) - 1, "hex": t.start(7), "st": st, "codes": codes, "tf": size,
                    "size": abs(size) * scale, "x": page[4], "y": page[5], "first": units[0], "last": units[-1],
                    "pen": pen, "moved": moved, "inked": any(_inked(st, c) for c in codes),
                    "text": "".join(st.map[c] if c in st.map else st.base(c) for c in codes)})
                pen += sum(units) / 1000 * size
            moved = False
        elif t.group(8) == b"BT":
            line, pen, moved = identity, 0.0, True
        elif t.group(8) == b"q":
            stack.append(ctm)
        elif t.group(8) == b"Q" and stack:
            ctm = stack.pop()
    return out


def _same_line(a, b):
    return abs(a["y"] - b["y"]) <= pdfium_layout.LINE_BAND * max(a["size"], b["size"])


def _advance_on_page(show, units=None):
    return (show["last"] if units is None else units) * show["size"] / 1000


def _fit_word_spaces(shows, inked, stats):
    """Where PDFium would not read the space between two words, narrow the wider neighbour's advance.

    The threshold grows with the wider glyph (a merged «صي» of 1426 units asks for 237.7 and the space is 236),
    so the advance that makes PDFium read the space follows from the threshold itself. The narrowed glyph still
    reaches its own hidden letters at its right edge: a gap opened there would be read as a space inside the word.
    """
    changed = {}
    for space in shows:
        if space["inked"] or space["text"] != " ":
            continue
        near = [s for s in inked if _same_line(s, space)]
        left = max((s for s in near if s["x"] < space["x"] - 0.01), key=lambda s: s["x"], default=None)
        right = min((s for s in near if s["x"] >= space["x"] - 0.01), key=lambda s: s["x"], default=None)
        if left is None or right is None:
            continue
        # a space written over a glyph (the one added at a wrapped line's end) separates nothing on this line
        if right["x"] - left["x"] - _advance_on_page(left) < pdfium_layout.WORD_GAP * max(left["size"], right["size"]):
            continue

        def sides(target, units):
            lu = units if target is left else left["last"]
            ru = units if target is right else right["first"]
            return right["x"] - left["x"] - _advance_on_page(left, lu), lu, ru

        gap, lu, ru = sides(None, 0)
        if pdfium_layout.reads_a_space(gap, lu, left["size"], ru, right["size"]):
            continue
        target = left if left["last"] >= right["first"] else right
        width = target["last"] if target is left else target["first"]
        inside = [s for s in near if 0.01 < s["x"] - target["x"] < _advance_on_page(target, width) - 0.01
                  and s["x"] - target["x"] > _advance_on_page(target, width) / 2]
        floor = min((s["x"] - target["x"] for s in inside), default=0.0) * 1000 / target["size"]
        units = pdfium_layout.widest_that_reads(
            lambda u: sides(target, u)[0],
            lambda u: pdfium_layout.space_threshold(sides(target, u)[1], left["size"], sides(target, u)[2],
                                                    right["size"]),
            width, floor)
        if units is None:
            stats["word_space_unfitted"] += 1
            continue
        if target is right:          # its next letter must not now be read as another word
            after = min((s for s in near if s["x"] > target["x"] + 0.01), key=lambda s: s["x"], default=None)
            if after is not None and pdfium_layout.reads_a_space(
                    after["x"] - target["x"] - _advance_on_page(target, units), units, target["size"],
                    after["first"], after["size"]):
                stats["word_space_unfitted"] += 1
                continue
        target["first"] = target["last"] = units
        changed[id(target)] = (target, units)
        stats["word_space_fitted"] += 1
    return changed


def _line_carriers(shows):
    """{id(show): the letter or digit that says which line the show is on}.

    A mark can be drawn most of an em below its baseline (a kasratan under its letter: 9 pt at 12 pt, measured),
    farther than `LINE_BAND`, so its own height does not say its line. Anything that is not a letter or a digit
    takes the line of the letter drawn just before or just after it in the stream, whichever is nearer in height.
    """
    carriers, waiting, last = {}, [], None
    for show in shows:
        if any(unicodedata.category(ch)[0] in "LN" for ch in show["text"]):
            for other in waiting:
                carriers[id(other)] = min((c for c in (last, show) if c is not None),
                                          key=lambda c: abs(c["y"] - other["y"]))
            carriers[id(show)], waiting, last = show, [], show
        else:
            waiting.append(show)
    for other in waiting:
        carriers[id(other)] = last or other
    return carriers


def _fit_line_anchors(inked, stats):
    """Where PDFium would cut a line in two, widen the glyph it measures the line against.

    Every later object is compared with the line's rightmost one: one further above or below than half the wider
    advance starts a new group, and the groups are then joined in the wrong order (a list number pasted inside its
    own sentence, the last letter of a word copied elsewhere). A raised tashkeel mark is enough. The rightmost
    glyph of a line has nothing to its right, so a wider advance there touches no word space; the space on its
    left is checked before the change is made.
    """
    changed, group = {}, []
    carrier = _line_carriers(inked)

    def on_line(a, b):
        return _same_line(carrier[id(a)], carrier[id(b)])

    for show in inked:
        if not group:
            group = [show]
            continue
        anchor = group[-1]
        dy = abs(show["y"] - anchor["y"])
        if pdfium_layout.cuts_line(dy, anchor["last"], anchor["size"], show["first"], show["size"]):
            units = int(2 * dy * 1000 / anchor["size"]) + 2
            usable = (len(anchor["codes"]) == 1 and on_line(show, anchor)
                      and any(unicodedata.category(ch)[0] in "LN" for ch in anchor["text"])
                      and not any(o["x"] > anchor["x"] + 0.01 and on_line(o, anchor) for o in inked))
            if usable:
                left = max((o for o in inked if o["x"] < anchor["x"] - 0.01 and o["last"] > 0 and on_line(o, anchor)),
                           key=lambda o: o["x"], default=None)
                if left is not None:
                    gap = anchor["x"] - left["x"] - _advance_on_page(left)
                    read = [pdfium_layout.reads_a_space(gap, left["last"], left["size"], u, anchor["size"])
                            for u in (anchor["first"], units)]
                    usable = read[1] or not read[0]
            if not usable:
                group = [show]
                continue
            anchor["first"] = anchor["last"] = units
            changed[id(anchor)] = (anchor, units)
            stats["line_anchor_fitted"] += 1
        for i in range(len(group), 0, -1):
            if show["x"] >= group[i - 1]["x"]:
                group.insert(i, show)
                break
        else:
            group.insert(0, show)
    return changed


def _with_advances(data, shows, changed):
    """`data` with the changed shows re-addressed, and every show left exactly where it was.

    A show with no `Td` of its own stands at the pen, and the pen moves by the advance. Where an advance changed,
    such a show gets a `Td` to its old position, and the next `Td` — measured from the line's origin — is
    corrected by the same amount.
    """
    edits, shift, pen_moved = [], 0.0, False          # shift = new line origin − old line origin, text space
    events = sorted([(s["at"], "show", s) for s in shows]
                    + [(t.start(), "td" if t.group(5) else "reset", t) for t in LAYOUT_TOK.finditer(data)
                       if t.group(3) or t.group(5) or t.group(8) == b"BT"], key=lambda e: e[0])
    for at, kind, what in events:
        if kind == "reset":
            shift, pen_moved = 0.0, False
        elif kind == "td":
            if shift:
                edits.append((at, what.end() - at, b"%.6f %s Td" % (float(what.group(5)) - shift, what.group(6))))
            shift, pen_moved = 0.0, False
        else:
            if pen_moved and not what["moved"]:
                edits.append((at, 0, b"%.6f 0 Td " % (what["pen"] - shift)))
                shift, pen_moved = what["pen"], False
            if id(what) in changed:
                units = changed[id(what)][1]
                st, code = what["st"], what["codes"][-1]
                text = st.map[code] if code in st.map else st.base(code)
                advance = -int(-units * st.upem // 1000)          # round UP to a whole font unit
                alias = st.want(code, text, width=advance * 1000 / st.upem)
                edits.append((what["hex"] + 4 * (len(what["codes"]) - 1), 4, b"%04X" % alias))
                pen_moved = True
    out = bytearray(data)
    for at, length, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        out[at:at + length] = new
    return bytes(out)


def fit_pdfium_layout(data, fontmap, st_of, stats):
    """The last pass over a stream: word spaces first, then whole lines (a narrowed glyph is part of the line)."""
    shows = layout_shows(mask_f5_separators(data), fontmap, st_of)
    inked = [s for s in shows if s["inked"]]
    changed = _fit_word_spaces(shows, inked, stats)
    changed.update(_fit_line_anchors(inked, stats))
    return _with_advances(data, shows, changed) if changed else data


def process(src, dst, strict_widths=False, same_baseline=False):
    global STRICT_WIDTHS
    STRICT_WIDTHS = strict_widths
    pdf = pikepdf.open(src)
    stats = collections.Counter()
    states = FontStates()
    st_of = states
    elements = structure_elements(pdf)           # one parent-tree index per document, read once

    for page in pdf.pages:
        fontmap = {str(k): v for k, v in page.Resources.get("/Font", {}).items()}
        streams = [page.Contents] if isinstance(page.Contents, pikepdf.Stream) else list(page.Contents)
        for cs in streams:
            data = cs.read_bytes()
            tfs = [(m.start(), m.group(1).decode(), float(m.group(2))) for m in TF.finditer(data)]
            unmodelled = stats.get("pen_unmodelled", 0)
            pen = pen_offsets(mask_f5_separators(data), fontmap, st_of, stats)   # per show: pen − line origin (see PEN_TOK)
            modes = [(m.start(), int(m.group(1))) for m in TR_MODE.finditer(data)]
            # 0 is the line drawing normally; 3 is a stream that is already a text layer of this module's own
            # making (the parity test re-runs the writer over a shipped file). Anything else — 2 is Chrome's fake
            # bold — would be a mode the passes that add a `3 Tr` copy assume away, so the stream is refused.
            odd = sorted({mode for _, mode in modes} - {0, 3})
            if odd:
                raise RuntimeError("refusing to rewrite a stream that sets text render mode %d: the passes that "
                                   "add an invisible copy restore the line's own mode, and only 0 and 3 are "
                                   "modelled" % odd[0])
            tc = {float(m.group(1)) for m in TC_MODE.finditer(data)} - {0.0}
            tz = {float(m.group(1)) for m in TZ_MODE.finditer(data)} - {100.0}
            if tc or tz:
                raise RuntimeError("refusing to rewrite a stream that sets character spacing %s / horizontal "
                                   "scaling %s: the pen this module computes adds glyph widths only"
                                   % (sorted(tc) or "0", sorted(tz) or "100"))
            if stats.get("pen_unmodelled", 0) > unmodelled:
                raise RuntimeError("refusing to rewrite a stream whose text is shown as a literal string or with "
                                   "the quote operators: the pen pass does not model those, so every invisible "
                                   "copy in it would be off by an unknown amount")

            def font_at(pos):
                cur = (None, 0.0)
                for p, n, s in tfs:
                    if p <= pos: cur = (n, s)
                    else: break
                return cur

            def hexs(cids):
                return b"<" + b"".join(b"%04X" % c for c in cids) + b">"

            def split_in_cluster(st, body, shows, gids, assign, units, size, pen_at, tr0):
                """One Tj holding mark glyphs + ONE glyph that stands for several letters: keep the marks where they are, then
                the letters left to right (lead glyph + hidden companions). Letters come out exact; marks may attach to a neighbour."""
                if len(shows) != 1 or len(gids) < 2 or [i for i in assign if len([c for c in assign[i] if not is_mark(c)]) > 1] != [len(gids) - 1]:
                    return None
                base = pen_at(shows[0].start())                     # the Tj's origin, from the line origin the plan writes from
                wid = [st.width.get(g, st.dw) / 1000 * size for g in gids]
                off = [base + sum(wid[:i]) for i in range(len(gids))]
                vis = units[::-1]                                   # leftmost unit first
                letters = [u[0] for u in vis]; marks = [u[1:] for u in vis]
                if "".join(letters[::-1]) != "".join(c for c in assign[len(gids) - 1] if not is_mark(c)): return None
                mark_glyphs = list(range(len(gids) - 1)); k = 0; pre = []
                for j, u in enumerate(vis):
                    if marks[j]:
                        if k >= len(mark_glyphs) or sorted(assign[mark_glyphs[k]]) != sorted(marks[j]): return None
                        i = mark_glyphs[k]; k += 1
                        pre.append((off[i], st.want(gids[i], WJ), False))
                plan = letters_plan(st, gids[-1], off[-1], letters, marks, size)
                plan = pre + plan            # marks first, then letters left to right: positions never jump backwards
                if k != len(mark_glyphs): return None
                head = body[:shows[0].start()]; cur = 0.0; out = head
                for o, cid, hidden in plan:
                    if out is not head: out += b"%.6f 0 Td " % (o - cur); cur = o   # Td also resets the pen to the line origin
                    elif abs(o) > 1e-9: out += b"%.6f 0 Td " % o; cur = o
                    out += (b"3 Tr " if hidden else b"") + hexs([cid]) + b" Tj" + ((b" %d Tr\n" % tr0) if hidden else (VM + b"\n" if (o, cid, hidden) in pre else b"\n"))
                return out + body[shows[0].end():].lstrip(b"\n") + (b"%%%%ADJ %.6f%%%%\n" % cur if cur else b"")

            def letters_plan(st, g, at, letters, marks, size):
                """One drawn glyph `g` at offset `at` that stands for several letters (leftmost first), each with its
                marks -> [(offset, cid, hidden)], left to right.

                The DRAWN glyph keeps the font's own width (PDF/A 6.2.11.5, PDF/UA 7.21.5: a rendered glyph's width
                must match the font program) and carries the SECOND-TO-LAST letter (the only letter of two = the first).
                Everything before it — earlier letters, and the marks of each — is hidden 0.02 em copies just left of
                the glyph, where a letter's mark copies always sit. The LAST letter and its marks are hidden copies
                against the glyph's right edge, DUP_W short of it: the next glyph may be the same letter (سس، لل) and
                MuPDF drops a repeated character closer than 0.1 em as fake bold. pdf.js starts a new item when x
                jumps back more than 0.2 em, so the jump from the glyph's end to that pack must stay under it:
                0.12 + 0.02 per hidden copy (three letters of «لله» in the pack measured 0.32 and cut the line)."""
                w = st.width.get(g, st.dw); d = MARK_W / 1000 * size; v = max(0, len(letters) - 2); nth = 0

                def hidden(ch, mk, wd):
                    nonlocal nth
                    if mk: return st.want(g, ch, width=wd)
                    nth += 1
                    return st.want(g if nth == 1 else st.other_gid(g, nth), ch, width=wd)
                before = []
                for j in range(v + 1):
                    before += [(mk, True) for mk in reversed(marks[j])] + ([(letters[j], False)] if j < v else [])
                plan = [(at - (len(before) - i) * d, hidden(ch, mk, MARK_W), True) for i, (ch, mk) in enumerate(before)]
                plan.append((at, st.want(g, letters[v]), False))
                after = []
                for j in range(v + 1, len(letters)):
                    after += [(mk, True) for mk in reversed(marks[j])] + [(letters[j], False)]
                x = at + (w - DUP_W - MARK_W * len(after)) / 1000 * size
                for i, (ch, mk) in enumerate(after):
                    # the last copy reaches the glyph's edge: no gap is left for a reader (or close_gaps) to take for a space
                    plan.append((x, hidden(ch, mk, MARK_W + (DUP_W if i == len(after) - 1 else 0)), True)); x += d
                return plan

            def split_multi(st, body, shows, gids, assign, units, size, pen_at, tr0):
                """Mark glyphs drawn on their own (any number of Tj) + a LAST glyph that stands for several letters (لَا لْآ لْأُ لًّا):
                the drawn marks stay where they are (mapped to U+200B, hoisted later); the ligature becomes its letters left to
                right, each preceded by hidden copies of its own marks."""
                lig = len(gids) - 1
                if [i for i in assign if len([c for c in assign[i] if not is_mark(c)]) > 1] != [lig]: return None
                if any(is_mark(c) for c in assign[lig]): return None
                vis = units[::-1]; letters = [u[0] for u in vis]; marks = [u[1:] for u in vis]
                if "".join(letters[::-1]) != assign[lig]: return None
                if sorted("".join(assign[i] for i in range(lig))) != sorted("".join(marks)): return None
                out, pos, k = b"", 0, 0
                for sh in shows[:-1]:
                    n = len(sh.group(1)) // 4
                    out += body[pos:sh.start()] + hexs([st.want(gids[i], WJ) for i in range(k, k + n)]) + b" Tj" + VM
                    pos = sh.end(); k += n
                last = shows[-1]; out += body[pos:last.start()]
                pre = list(range(k, lig)); base = pen_at(last.start()) + sum(st.width.get(gids[i], st.dw) for i in pre) / 1000 * size
                if pre: out += hexs([st.want(gids[i], WJ) for i in pre]) + b" Tj" + VM + b"\n"
                plan = letters_plan(st, gids[lig], base, letters, marks, size)
                cur, first = 0.0, not pre
                for o, cid, hidden in plan:
                    if not first or abs(o) > 1e-9: out += b"%.6f 0 Td " % (o - cur); cur = o
                    first = False
                    out += (b"3 Tr " if hidden else b"") + hexs([cid]) + b" Tj" + ((b" %d Tr\n" % tr0) if hidden else b"\n")
                return out + body[last.end():].lstrip(b"\n") + (b"%%%%ADJ %.6f%%%%\n" % cur if cur else b"")

            def repl(m):
                text = bytes.fromhex(m.group(1).decode()).decode("utf-16-be")
                body = m.group(2)
                gap_at = stats.get("pen_gap_at")
                if gap_at is not None and m.start() > gap_at:
                    raise RuntimeError("the pen after byte %d of this stream is unknown: a show there uses a "
                                       "font with no readable width table, so every offset after it would be a "
                                       "guess" % gap_at)

                def pen_at(pos):
                    """The pen's offset from the line origin at a show in this span.

                    A show the pen pass did not see is NOT at the line origin — that is the geometry this change
                    removes — so a miss is refused by name instead of answered with 0. A miss means this span
                    contains a show `PEN_TOK` does not model (a literal-string `(...) Tj`, a `'`/`"`
                    operator, or a show after a font whose widths could not be read), and the caller has to
                    learn that before an invisible copy is placed at a guessed x.
                    """
                    key = m.start(2) + pos
                    if key not in pen:
                        raise RuntimeError("no pen for the show at byte %d of the span: the pen pass did not "
                                           "model every operator this span uses" % key)
                    return pen[key]

                tr0 = 0                                      # the text render mode this line draws with
                for at_pos, mode in modes:
                    if at_pos >= m.start(): break
                    tr0 = mode

                inner = TF.search(body)
                fname, size = (inner.group(1).decode(), float(inner.group(2))) if inner else font_at(m.start())
                F = fontmap.get(fname)
                if F is None or F.get("/Subtype") != "/Type0":
                    stats["kept_unknown_font"] += 1; return m.group(0)
                st = st_of(F)
                shows = list(TJ.finditer(body))
                gids = [int(s.group(1)[i:i + 4], 16) for s in shows for i in range(0, len(s.group(1)), 4)]
                units = split_units(text)
                # --- one glyph
                if len(gids) == 1:
                    g = gids[0]
                    if len(text) == 1:
                        if text in ("\u200e", "\u200f") and st.is_space_glyph(g):
                            # Chrome wraps its SPACE in /ActualText <U+200E>. Honouring it renames the space glyph to
                            # a direction mark: every space leaves the copy, and the marks change the line's bidi
                            # segments — measured on the seller's address, which lost three spaces and gained an
                            # alef in «الاختبار» from the same cause. A direction mark is zero-width; a glyph that
                            # draws width is a space whatever the span calls it.
                            # An RLM is different: the source wrote `&rlm;` between two isolates that only a drawing
                            # separates (the arrow chain on report p17). The glyph stays a space, and the mark goes
                            # next to it as a zero-width show. Without it PDFKit joins the names into one
                            # left-to-right phrase and copies the chain backwards.
                            rlm = st.mark_cid(RLM) if text == RLM else None
                            text = " "; stats["space_repair"] += 1
                            if rlm is not None:
                                stats["source_marks"] += 1
                                c = st.want(g, text)
                                return TJ.sub(hexs([rlm]) + b" Tj " + hexs([c]) + b" Tj", body)
                        elif text in ("\u200e", "\u200f"):
                            stats["mark_on_drawn_glyph"] += 1      # a letter the span wraps: kept as the span says
                        c = st.want(g, text); stats["single"] += 1
                        return body if c == g else TJ.sub(hexs([c]) + b" Tj", body)
                    chars = list(text)                               # ligature / base+mark in one glyph
                    # The glyph is drawn at the PEN, and the plan's offsets are `Td` — from the line origin.
                    plan = letters_plan(st, g, pen_at(shows[0].start()), chars[::-1], [""] * len(chars), size)   # leftmost = last logical
                    new = b""; cur = 0.0
                    for o, cid, hidden in plan:
                        new += (b"%.6f 0 Td " % (o - cur) if o != cur or new else b"") + (b"3 Tr " if hidden else b"") + hexs([cid]) + b" Tj" + ((b" %d Tr\n" % tr0) if hidden else b"\n"); cur = o
                    stats["ligature_split"] += 1
                    return TJ.sub(lambda _: new.rstrip(b"\n"), body) + (b"%%%%ADJ %.6f%%%%\n" % cur if cur else b"")
                # --- several glyphs (mark cluster): give every glyph its own text
                left = collections.Counter(text); assign = {}
                for i, g in enumerate(gids):
                    b = st.base(g)
                    if b and all(left[ch] > 0 for ch in b):
                        assign[i] = b
                        for ch in b: left[ch] -= 1
                rest = [ch for ch in text if left[ch] > 0 and not left.subtract({ch: 1})]
                unknown = [i for i in range(len(gids)) if i not in assign]
                if unknown:
                    bases = [ch for ch in rest if not is_mark(ch)]; marks = [ch for ch in rest if is_mark(ch)]
                    if len(unknown) == 1:
                        assign[unknown[0]] = "".join(bases + marks)
                    else:                                            # base letter is the last glyph drawn; marks come first
                        assign[unknown[-1]] = "".join(bases)
                        per = [""] * (len(unknown) - 1)
                        for k, ch in enumerate(marks): per[min(k, len(per) - 1)] += ch
                        for i, s in zip(unknown[:-1], per): assign[i] = s
                elif rest:
                    stats["kept_cluster_leftover"] += 1; return m.group(0)
                for i in assign:
                    if len(assign[i]) > 1 and all(is_mark(c) for c in assign[i]):
                        assign[i] = "".join(sorted(assign[i], key=unicodedata.combining))
                multi = [i for i in assign if len([c for c in assign[i] if not is_mark(c)]) > 1]
                if multi:
                    out = split_in_cluster(st, body, shows, gids, assign, units, size, pen_at, tr0)
                    if out is None: out = split_multi(st, body, shows, gids, assign, units, size, pen_at, tr0)
                    if out is None:
                        stats["kept_cluster_ambiguous"] += 1; return m.group(0)
                    stats["cluster_split"] += 1; return out
                for i in assign:                                     # marks in canonical order, so equal sets share one mapping
                    if len(assign[i]) > 1 and all(is_mark(c) for c in assign[i]):
                        assign[i] = "".join(sorted(assign[i], key=unicodedata.combining))
                if any(not assign[i] or (len(assign[i]) > 1 and not all(is_mark(c) for c in assign[i])) for i in assign):
                    stats["kept_cluster_ambiguous"] += 1; return m.group(0)
                base_idx = [i for i in assign if any(not is_mark(c) for c in assign[i])]
                if len(units) == 1 and len(base_idx) == 1 and len(units[0]) > 1:
                    # Marks are drawn above/below the line, where readers take them for separate lines. Keep them
                    # drawn but mapped to an invisible joiner, and give the letter invisible zero-width copies of
                    # its marks on the baseline (stream order = reversed logical order, like the rest of the run).
                    bi = base_idx[0]
                    new = [st.want(g, assign[i] if i == bi else WJ) for i, g in enumerate(gids)]
                    mk_l = units[0][1:]; d = MARK_W / 1000 * size
                    inv = b"%.6f 0 Td 3 Tr " % (-len(mk_l) * d)
                    for mk in reversed(mk_l):
                        inv += hexs([st.want(gids[bi], mk, width=MARK_W)]) + b" Tj %.6f 0 Td " % d
                    inv += b"%d Tr\n" % tr0
                    out, pos, k = b"", 0, 0
                    for sh in shows:
                        n = len(sh.group(1)) // 4; cids = new[k:k + n]
                        out += body[pos:sh.start()]; pos = sh.end()
                        if k <= bi < k + n:
                            if bi > k: out += hexs(cids[:bi - k]) + b" Tj" + VM + b"\n"
                            out += inv + hexs(cids[bi - k:]) + b" Tj"
                        else:
                            out += hexs(cids) + b" Tj" + VM
                        k += n
                    stats["cluster_marks_on_baseline"] += 1
                    return out + body[pos:]
                new = [st.want(g, assign[i]) for i, g in enumerate(gids)]
                it = iter(new)
                out = TJ.sub(lambda s: hexs([next(it) for _ in range(len(s.group(1)) // 4)]) + b" Tj", body)
                stats["cluster"] += 1
                return out

            new = SPAN.sub(repl, data)
            # shift the next relative move after each split so later glyphs stay exactly where they were.
            # `TD` moves the line matrix exactly as `Td` does, so it is compensated the same way; `T*`, `'` and `"`
            # move it too (each is `0 -TL Td`), but they carry no x the compensation could adjust — a run that
            # used one after a split would be shifted for the rest of the line, so it is REFUSED by name rather
            # than silently wrong. Chrome writes none of the three (measured on the corpus).
            pos, out, pending = 0, [], 0.0
            for t in re.finditer(rb"%%ADJ ([\d.]+)%%\n|(-?[\d.]+) (-?[\d.]+) T[dD]\b|" + OP + rb"T\*|\)\s*['\"]|"
                                 + OP + rb"(?:ET|Tm)\b", new):
                if pending and (t.group(0) == b"T*" or t.group(0).rstrip()[-1:] in (b"'", b'"')):
                    raise RuntimeError("refusing to rewrite: a `%s` after a hidden copy would shift the rest of "
                                       "the line (only `Td`/`TD` are compensated)" % t.group(0).decode().strip())
                out.append(new[pos:t.start()]); pos = t.end()
                if t.group(1):
                    pending += float(t.group(1))                     # marker removed from the stream
                elif t.group(2):
                    out.append(b"%.6f %s Td" % (float(t.group(2)) - pending, t.group(3)) if pending else t.group(0)); pending = 0.0
                else:
                    out.append(t.group(0)); pending = 0.0            # ET / Tm reset the line origin
            out.append(new[pos:])
            laid = space_wrapped_lines(join_lines(direction_marks(close_gaps(hoist_marks(b"".join(out), fontmap, st_of, stats), fontmap, st_of, stats), fontmap, st_of, stats), fontmap, st_of, stats), fontmap, st_of, stats, page=page, element=elements,
                                       same_baseline=same_baseline)
            cs.write(fit_pdfium_layout(laid, fontmap, st_of, stats))
    for st in states.values():
        st.finish(pdf)
    pdf.save(dst)
    return dict(stats)


if __name__ == "__main__":
    flags = ("--strict-widths", "--line-end-space-same-baseline")
    args = [a for a in sys.argv[1:] if a not in flags]
    print(process(args[0], args[1], strict_widths="--strict-widths" in sys.argv,
                  same_baseline="--line-end-space-same-baseline" in sys.argv))
