#!/usr/bin/env python3
"""Read a built PDF twice — once as glyphs, once as structure — for the reading audit.

WHY THIS MODULE EXISTS
The reading copy is built from the rendered HTML, not from the PDF text layer, so the generator no longer
reads PDF glyphs. The two PDF-facing tools today are `reading_audit.py` (the calibrated defect detector),
which imports this module, and `check_reading_copy.py` (the independent checker), which deliberately does NOT
import it and re-derives what it needs from the finished EPUB and the source PDF. So the glyph reading and
the structure walk live here once: wherever a line starts, what its font is, which tagged element owns it,
and whether it was painted visibly answer the same geometric questions instead of two drifting readers.

WHAT THE PDF ACTUALLY CONTAINS (measured on `guide-pr75-aae54b0.pdf` and `report-pr75-aae54b0.pdf`)
  · Chrome writes the text matrix scaled by 0.75, so `FPDFText_GetFontSize` reports 4/3 of the typographic
    size. The reading copy needs relative sizes only, but the audit's calibration is stated in points, so
    `Char.size` is normalised to real points here (× 0.75) and that normalisation is asserted in
    `scripts/test_reading_copy.py`.
  · PDFium returns pure-Arabic text in logical order and pure-Latin words correctly, but a token that mixes
    digits and Latin punctuation (`#09211B`) comes back reversed (`B#09211`). Within one tagged element the
    glyph order is therefore kept for Arabic runs and re-sorted left-to-right for runs with no Arabic letter.
  · The F-5 table separator is a real `3 Tr` text object with its own MCID whose whole text is U+060C. The
    reading copy no longer reads PDF glyphs at all (it is built from the rendered HTML), so the separator is
    never imported there; this module still reports the separator's geometry so the audit can prove the
    shipped PDF keeps it invisible instead of painting it — and the text-layer repair still keeps the hidden
    copies of ligature letters that carry real content.
  · A rotated run (`الحرف المقلوب`, `التشخيص`, `الإصلاح والإثبات`) is reported by `FPDFText_GetMatrix` with a
    6° angle. Ignoring that matrix is how a reader loses the word; the read below keeps it.

The module returns plain dictionaries: no EPUB vocabulary and no CLI live here.
"""
import bisect
import ctypes
import math
import re

import pikepdf
import pypdfium2 as pdfium
import pypdfium2.raw as raw

ARABIC_LETTER = range(0x0621, 0x064B)          # the Arabic letters proper (not digits, not diacritics)
ARABIC_EXTRA = ((0x066E, 0x06D3), (0x06FA, 0x06FF), (0x0750, 0x077F),
                (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFE))
BIDI_MARKS = "\u200e\u200f\u061c"
SEPARATOR = "\u060c"


def has_arabic(text: str) -> bool:
    for ch in text:
        code = ord(ch)
        if code in ARABIC_LETTER or any(lo <= code <= hi for lo, hi in ARABIC_EXTRA):
            return True
    return False


def _mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
            e * A + f * C + E, e * B + f * D + F)


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def _text_shows(page):
    """[(mcid, render_mode, x, y, size)] — the origin of every text-show operation on the page.

    The matrix follows `q/Q/cm`, `BT/ET`, `Tm`, `Td/TD`, `T*` and `TL` because the show origin is what ties a
    glyph to its marked-content block. Text painted inside a Form XObject (`Do`) is walked too, under the MCID of
    the surrounding marked-content block and under the form's matrix: on the cover the eyebrow, the version line
    and the title are all inside `/X9`, so a page-stream-only reader returns them with no MCID and they leak into
    whichever block is nearest (measured: MCIDs 1–5 and 20–23 carried zero glyphs).
    """
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    out = []

    def walk(stream, base_ctm, inherited_mcid, inherited_mode, depth):
        ctm, stack, tm, tlm = base_ctm, [], identity, identity
        size, leading, mode = 12.0, inherited_mode, inherited_mode
        mc_stack = [inherited_mcid]

        def current():
            return next((m for m in reversed(mc_stack) if m is not None), None)

        for operands, operator in pikepdf.parse_content_stream(stream):
            op = str(operator)
            if op == "q":
                stack.append((ctm, mode))
            elif op == "Q":
                if stack:
                    ctm, mode = stack.pop()
            elif op == "cm" and len(operands) >= 6:
                ctm = _mul(tuple(float(v) for v in operands[:6]), ctm)
            elif op == "BT":
                tm = tlm = identity
            elif op == "Tm" and len(operands) >= 6:
                tm = tlm = tuple(float(v) for v in operands[:6])
            elif op in ("Td", "TD") and len(operands) >= 2:
                tx, ty = float(operands[0]), float(operands[1])
                if op == "TD":
                    leading = -ty
                tlm = _mul((1, 0, 0, 1, tx, ty), tlm)
                tm = tlm
            elif op == "T*":
                tlm = _mul((1, 0, 0, 1, 0, -leading), tlm)
                tm = tlm
            elif op == "TL" and operands:
                leading = float(operands[0])
            elif op == "Tf" and len(operands) >= 2:
                size = abs(float(operands[1]))
            elif op == "Tr" and operands:
                mode = int(operands[0])
            elif op in ("BMC", "BDC"):
                mcid = None
                if op == "BDC" and len(operands) > 1 and isinstance(operands[1], pikepdf.Dictionary):
                    if "/MCID" in operands[1]:
                        mcid = int(operands[1]["/MCID"])
                mc_stack.append(mcid)
            elif op == "EMC":
                if len(mc_stack) > 1:
                    mc_stack.pop()
            elif op == "Do" and depth < 6 and operands:
                name = str(operands[0])
                if isinstance(stream, pikepdf.Page):
                    resources = stream.obj.get("/Resources")
                elif isinstance(stream, pikepdf.Stream):
                    resources = stream.stream_dict.get("/Resources")
                else:
                    resources = stream.get("/Resources") if hasattr(stream, "get") else None
                xobjects = resources.get("/XObject") if isinstance(resources, pikepdf.Dictionary) else None
                if xobjects is not None and name in xobjects:
                    xobj = xobjects[name]
                    if str(xobj.get("/Subtype", "")) == "/Form":
                        matrix = tuple(float(v) for v in xobj.get("/Matrix", [1, 0, 0, 1, 0, 0]))
                        walk(xobj, _mul(matrix, ctm), current(), mode, depth + 1)
            elif op in ("Tj", "TJ", "'", '"'):
                x, y = _apply(ctm, *_apply(tm, 0.0, 0.0))
                out.append((current(), mode, round(x, 2), round(y, 2), size))

    walk(page, identity, None, 0, 0)
    return out


def _font_name(tp, index):
    buf = ctypes.create_string_buffer(256)
    flags = ctypes.c_int(0)
    n = raw.FPDFText_GetFontInfo(tp.raw, index, buf, 256, ctypes.byref(flags))
    if not n:
        return ""
    return buf.value.decode("latin-1")


def _matrix(tp, index):
    m = raw.struct__FS_MATRIX_()
    if not raw.FPDFText_GetMatrix(tp.raw, index, ctypes.byref(m)):
        return (0.75, 0.0, 0.0, 0.75, 0.0, 0.0)
    return (m.a, m.b, m.c, m.d, m.e, m.f)


def read_pages(pdf_path, page_count=None):
    """[{chars, page_width, page_height}] — one glyph record per painted character.

    A character record is `{text, x, y, x0, x1, bottom, top, size, font, mcid, mode, angle, index}`.
    `x/y` are the text-show origin (baseline start); `angle` is the run's rotation in degrees.
    """
    doc = pdfium.PdfDocument(pdf_path)
    pages = []
    pdf = pikepdf.open(pdf_path)
    try:
        count = page_count if page_count is not None else len(doc)
        for pno in range(count):
            page = doc[pno]
            tp = page.get_textpage()
            width, height = page.get_size()
            shows = _text_shows(pdf.pages[pno])
            # A shaped Arabic glyph does not always start a show: one show can paint several glyphs and the
            # PDFium char origin is the glyph box, not the pen. Exact-origin matching therefore lets a label
            # inherit its neighbour's MCID (measured: «ذهب» bled into the hex card's block). Match each char to
            # the NEAREST show on its baseline instead; cards/cells are tens of points apart, so the nearest
            # show is the one that painted it.
            buckets = {}
            for mcid, mode, x, y, size in shows:
                if mcid is None:
                    continue
                buckets.setdefault(round(y * 2) / 2.0, []).append((x, mcid, mode))
            for key in buckets:
                buckets[key].sort()
            keys = sorted(buckets)

            def nearest_show(x, y, size):
                tolerance = max(1.2, 0.35 * size)
                low, high = y - tolerance, y + tolerance
                best = None
                start = bisect.bisect_left(keys, low)
                stop = bisect.bisect_right(keys, high)
                near_keys = keys[start:stop]
                if not near_keys:
                    near_keys = [min(keys, key=lambda k: abs(k - y))] if keys else []
                for key in near_keys:
                    bucket = buckets[key]
                    i = bisect.bisect_left(bucket, (x,))
                    for j in (i - 1, i, i + 1):
                        if 0 <= j < len(bucket):
                            sx, mcid, mode = bucket[j]
                            distance = abs(sx - x) + 4.0 * abs(key - y)
                            if best is None or distance < best[0]:
                                best = (distance, mcid, mode)
                if best is not None and best[0] <= max(24.0, 2.0 * size):
                    return best[1], best[2]
                return None

            chars = []
            previous = (None, 0)
            ox, oy = ctypes.c_double(), ctypes.c_double()
            for i in range(tp.count_chars()):
                text = tp.get_text_range(i, 1)
                if text in ("\r", "\n"):
                    continue
                raw.FPDFText_GetCharOrigin(tp.raw, i, ctypes.byref(ox), ctypes.byref(oy))
                x0, bottom, x1, top = tp.get_charbox(i)
                size = raw.FPDFText_GetFontSize(tp.raw, i) * 0.75
                found = nearest_show(ox.value, oy.value, size)
                mcid, mode = found if found is not None else previous
                previous = (mcid, mode)
                matrix = _matrix(tp, i)
                angle = math.degrees(math.atan2(matrix[1], matrix[0])) if (matrix[0] or matrix[1]) else 0.0
                chars.append({
                    "text": text, "x": ox.value, "y": oy.value,
                    "x0": x0, "x1": x1, "bottom": bottom, "top": top,
                    "size": size,
                    "font": _font_name(tp, i), "mcid": mcid, "mode": mode,
                    "angle": angle, "index": i,
                })
            pages.append({"chars": chars, "page_width": width, "page_height": height})
    finally:
        pdf.close()
    return pages


def _collect_mcids(node, found=None):
    """The MCIDs under a structure element, in tree order (ints, /MCR dicts and nested dicts)."""
    if found is None:
        found = []
    if isinstance(node, pikepdf.Array):
        for child in node:
            _collect_mcids(child, found)
    elif isinstance(node, pikepdf.Dictionary):
        if "/MCID" in node:
            found.append(int(node.MCID))
        else:
            _collect_mcids(node.get("/K"), found)
    elif isinstance(node, (int, float)):
        found.append(int(node))
    return found


def structure(pdf_path):
    """([{role, page, mcids, children}], page_count) — the tagged tree with inherited /Pg.

    Chrome wraps each page in an untagged `/NonStruct`; its children are the real blocks. The walk keeps that
    container as `role == "/NonStruct"` so the renderer can flatten it without losing the page's order.
    """
    with pikepdf.open(pdf_path) as pdf:
        page_count = len(pdf.pages)
        root = pdf.Root.get("/StructTreeRoot")
        if root is None:
            return [], page_count

        def walk(node, page, depth=0):
            if isinstance(node, pikepdf.Array):
                return [walk(child, page, depth) for child in node]
            if not isinstance(node, pikepdf.Dictionary):
                return None
            local_page = page
            if "/Pg" in node:
                try:
                    local_page = pdf.pages.index(node.Pg)
                except ValueError:
                    pass
            role = str(node.get("/S", ""))
            element = {"role": role, "page": local_page, "mcids": _collect_mcids(node.get("/K")),
                       "children": [], "depth": depth}
            kids = node.get("/K")
            if isinstance(kids, pikepdf.Array):
                for child in kids:
                    built = walk(child, local_page, depth + 1)
                    if isinstance(built, list):
                        element["children"].extend([b for b in built if b])
                    elif built:
                        element["children"].append(built)
            elif isinstance(kids, pikepdf.Dictionary):
                built = walk(kids, local_page, depth + 1)
                if isinstance(built, list):
                    element["children"].extend([b for b in built if b])
                elif built:
                    element["children"].append(built)
            return element

        tree = walk(root.get("/K"), None)
        if isinstance(tree, list):
            tree = [t for t in tree if t]
        else:
            tree = [tree] if tree else []
        return tree, page_count


def page_blocks(tree, page):
    """The top-level block elements the page container owns, in tree order."""
    blocks = []

    def find(nodes):
        for node in nodes:
            if node["page"] == page and node["role"] in ("/NonStruct", "/Document", "/Part", "/Sect", "/Div"):
                blocks.extend(node["children"])
            else:
                find(node["children"])

    find(tree)
    return blocks


def element_chars(element, chars):
    """The glyph records an element owns, in the MCID order the structure tree declares."""
    by_mcid = {}
    for ch in chars:
        if ch["mcid"] is None:
            continue
        by_mcid.setdefault(ch["mcid"], []).append(ch)
    found = []
    for mcid in element["mcids"]:
        found.extend(by_mcid.get(mcid, []))
    return found


def line_groups(chars):
    """Group glyphs into visual lines, top line first.

    An upright glyph joins the previous upright line when its baseline is within 0.35 em. A rotated run is kept
    whole and per marked-content block: at 6° a word's y changes by ~12 pt across its own letters, which a plain
    y-band cuts into pieces (measured: «التشخيص» became «التشخي ص», and the cover title reordered to
    «الم الحرف قلوب»). Rotated runs and upright runs are separate lines, ordered by their mean baseline.
    """
    rotated = [c for c in chars if abs(c["angle"]) > 0.5]
    upright = [c for c in chars if abs(c["angle"]) <= 0.5]
    lines = []
    for ch in sorted(upright, key=lambda c: (-c["y"], c["index"])):
        if lines:
            line = lines[-1]
            size = max(ch["size"], line[0]["size"], 1.0)
            if abs(line[0]["y"] - ch["y"]) <= 0.35 * size:
                line.append(ch)
                continue
        lines.append([ch])
    by_mcid = {}
    for ch in rotated:
        by_mcid.setdefault(ch["mcid"], []).append(ch)
    rotated_lines = [sorted(group, key=lambda c: c["index"]) for group in by_mcid.values()]
    rotated_lines.sort(key=lambda group: -sum(c["y"] for c in group) / len(group))
    lines.extend(rotated_lines)
    lines.sort(key=lambda group: -sum(c["y"] for c in group) / len(group))
    return lines


def _segment_text(chars):
    """One run's logical text: Arabic keeps glyph order; a run with no Arabic letter is read left→right."""
    if not chars:
        return ""
    text = "".join(c["text"] for c in chars)
    if has_arabic(text):
        return text
    return "".join(c["text"] for c in sorted(chars, key=lambda c: (c["x0"], c["index"])))


def _repair_parenthetical(text):
    """Move a closer that landed after the dash back before it: `(Skia — )` -> `(Skia) — `.

    The report's page 5 parenthetical is split across two line groups by the glyph reader, so the per-line
    balance cannot see both brackets; the assembled page needs the same repair once more.
    """
    return re.sub(r"\(([^()]*?)\s+—\s+\)(?=\s*[\u0600-\u06FF]|$)", r"(\1) — ", text)


def _balance_brackets(text):
    """Turn a mirror-mapped closing bracket back into an opener in an RTL line.

    Chrome paints the *glyph* of a mirrored bracket; PDFium's ToUnicode maps both glyphs to `)`, so the logical
    string of an RTL line reads `... أبل) PDFKit)` instead of `... أبل (PDFKit)`. Walking the logical string and
    treating a closer with no opener as an opener restores the pair; a genuinely unmatched closer in running
    prose is rare enough that this repair is the lesser error and is declared in the report.

    Two measured repairs on top, both from the same mirroring cause:
    - Guillemets `U+00AB`/`U+00BB` are painted as glyphs and come back swapped on every RTL line: the source
      `«الأتمتة»` is extracted `»الأتمتة«` (13/13 pairs across the guide and report). Swapping them is the
      correction; a split quote (`»لام` / `ألف«`) is fixed on both lines by the same swap.
    - The closer of an embedded Latin parenthetical can land after the dash: the source `سكيا (Skia) — محرك`
      is extracted `سكيا( Skia — )محرك`. When a parenthetical ends with ` — ` and the closer follows it, the
      closer belongs before the dash; this is the one shape measured in the report (page 5).
    """
    if not has_arabic(text):
        return text
    text = text.translate(str.maketrans({"\u00ab": "\u00bb", "\u00bb": "\u00ab"}))
    text = _repair_parenthetical(text)
    pairs = {")": "(", "]": "[", "}": "{"}
    depth = {"(": 0, "[": 0, "{": 0}
    out = []
    for index, ch in enumerate(text):
        if ch in depth:
            # A mirrored closer can come back as an opener: `(لأ، لا، في(` has two openers and no closer. If this
            # opener sits inside an open group and no closer remains in the line, it is the closer.
            if depth[ch] > 0 and not any(closer in text[index + 1:] for closer in pairs):
                depth[ch] -= 1
                out.append(")" if ch == "(" else ("]" if ch == "[" else "}"))
            else:
                depth[ch] += 1
                out.append(ch)
        elif ch in pairs:
            opener = pairs[ch]
            if depth[opener] > 0:
                depth[opener] -= 1
                out.append(ch)
            else:
                depth[opener] += 1
                out.append(opener)
        else:
            out.append(ch)
    return "".join(out)


def assemble_text(chars, drop_separators=False):
    """Logical text for a set of glyphs, lines joined by a space.

    Within a line the structure order is not trusted blindly: segments are placed right-to-left for an
    Arabic-bearing line (the document's base direction) and left-to-right for a pure-Latin line. Two segments
    are joined without a space when their glyph boxes touch, which is what keeps a styled word from being split.
    """
    if not chars:
        return ""
    if drop_separators:
        # The F-5 separator is a `3 Tr` U+060C painted at the cell's logical end. Drop exactly that character —
        # not the whole MCID (Chrome often paints the separator inside the cell's own marked-content block).
        chars = [c for c in chars if not (c["text"] == SEPARATOR and c["mode"] == 3)]

    out_lines = []
    for line in line_groups(chars):
        segments = {}
        for ch in line:
            if ch["mcid"] is None:
                segments.setdefault(("?", ch["index"]), []).append(ch)
            else:
                segments.setdefault(ch["mcid"], []).append(ch)
        pieces = []
        for key, group in segments.items():
            pieces.append((min(c["x0"] for c in group), max(c["x1"] for c in group), group))
        rtl = has_arabic("".join(c["text"] for c in line))
        pieces.sort(key=lambda p: (p[0] if not rtl else -p[1]))
        built = ""
        previous = None
        for left, right, group in pieces:
            text = _segment_text(group).strip()
            if not text:
                continue
            if built and previous is not None:
                gap = previous[0] - right if rtl else left - previous[1]
                junction = 0.12 * max(c["size"] for c in group)
                script_break = (has_arabic(built[-1]) and text[0].isascii() and text[0].isalpha()) or \
                               (built[-1].isascii() and built[-1].isalpha() and has_arabic(text[0]))
                if gap > junction or script_break or (text[0] in "([{" and has_arabic(built[-1])):
                    built += " "
            built += text
            previous = (left, right)
        out_lines.append(_balance_brackets(built.strip()))
    text = " ".join(part for part in out_lines if part)
    text = _repair_parenthetical(text)
    for mark in BIDI_MARKS:
        text = text.replace(mark, "")
    return " ".join(text.split())
