#!/usr/bin/env python3
"""RETIRED — F-5 invisible table separator (deleted 2026-12-19).

The F-5 separator (an invisible ``3 Tr`` U+060C text object after every tagged
cell) was removed from the build by owner decision on 2026-12-19: the owner
listened to VoiceOver in Preview with and without it and the reading was
identical, while deleting it removes 76 invisible characters from copied table
text and changes zero pixels.  ``build.py`` no longer calls this module;
``apply()`` refuses to run.  The active rule is the inverse guard in
``scripts/check_table_separators.py``: fail if any invisible text remains in
the text layer.  See ``docs/layers/CONTRACT.md`` § L4b.

Historical implementation (kept only for reference; not called):
A separator is a real text object, never a ``Tj`` outside ``BT``/``ET``:
``q BT /F 1 Tf 3 Tr 1 0 0 1 x y Tm /ReversedChars BMC <code> Tj EMC ET Q``
(ISO 32000-1 §9.4.1, §9.3.6; /ReversedChars §14.8.2.3.3).  Cells are keyed by
``(page, mcid)``; the target is the cell's last drawn MCID.  The matrix is the
cell's logical end: left of the leftmost ink on the cell's **visually last
line** (the bottom-most baseline of every show the cell owns), one ``GAP``
away, and lowered by a named fraction of that line's font size (``DESCENT_EM``)
so Acrobat's word engine keeps the separator a token of its own instead of
folding it into the neighbouring word.  The descent is per page and
all-or-nothing: the full value is used only when every cell on the page still
leaves ``MIN_ROW_CLEARANCE_PT`` above its drawn row boundary; otherwise the
page keeps the baseline.  A partial descent is not used because it lands in
the band where Acrobat splits words (Adobe PDF Library — Working with Words).

No filename decides the offset: the same rule runs on every document, and the
row guard is geometric (font size + drawn boundary), not a per-document table.

Cells under a structure ``/Span /ActualText`` get a new MCID whose Span is a
sibling of the ActualText Span under the TD (PDF Association — Tagged PDF
Best Practice Guide: Syntax v1.0.1 §5.5; ISO 32000-1 §14.7.4.4); the
ActualText override itself is untouched, so ``actualtext-exact`` still holds.
The denominator printed is the real TH/TD count, not the number of cells this
tool happened to touch.

Declared limit F-5: the separator is invisible but is real text (3 Tr), so
copy from a table cell carries one extra U+060C per cell.  The owner approved
that limit on 2026-12-13 after listening in @Voice; it is documented in
``docs/layers/CONTRACT.md``.  This module does not hide the limit.

Usage:
    python3 scripts/table_separator.py in.pdf out.pdf [--sep comma]

The build calls the same rule through ``apply()`` (step [4d], after
postprocess and before the verify_pdf gate; ``--fast`` also applies it).
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

import pikepdf
import pymupdf

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from fix_text_layer import FontState  # noqa: E402

SEPARATORS = {"comma": "\u060c"}  # the approved feature is the Arabic comma only
# Geometry tolerances.  Every one is a measurement window, not a layout value:
# a line is a cluster of show baselines within 0.75 pt; an ink match accepts a
# char whose origin is within max(0.75, 0.12 em) of the show origin; a thin
# rule is a drawing at most 2.5 pt high, and a row stripe is 15-120 pt high
# (or 4 em, whichever is larger) and spans the cell; a boundary must lie
# 1.0-3.0 em below the baseline, or 1.0-4.0 em for the next drawn element;
# GAP is the writer's 4.0 pt; the checker's own-gap window is 8.0 pt, while the
# smallest neighbour gap in the corpus is >20 pt.  Changing any window is a
# re-measure of the corpus, not a style edit.
GAP = 4.0  # page points between the cell's leftmost ink and the separator

# The measured descent: 0.55 em was tried and failed on the report's 9.79 pt
# cells (5.39 pt: Acrobat split «القارئ» into «ا» + «لقارئ» + «ق»), while the
# same 0.55 em passed on the 10.8 pt cells and on the guide's 9.19 pt cells.
# The clean band starts at 0.57 em (5.58 pt on 9.79) and 0.60 is chosen with
# margin.  The 6.0 pt ceiling is the ear-approved one: +10 text-space units
# (7.5 pt on the report) also cut nothing but the owner rejected it in @Voice.
DESCENT_EM = 0.60
MAX_DESCENT_PT = 6.0
ROW_MARGIN_PT = 0.5
# The descent is all-or-nothing: a partial descent lands in the band Acrobat
# splits words in (0.55 em = 5.39 pt split «القارئ»), so the full value is used
# only when it still leaves this much clear above the drawn row boundary.
# Measured with the conservative depth model (a base-text comma at the cell's
# size, 2.5-2.7 pt): the guide's tightest row leaves 1.94 pt after the full
# 5.5 pt descent (so the guide keeps the 0 the owner approved by ear), the
# report's tightest leaves 5.91 pt (so the report gets the 6.0 pt it needs).
# The painted 1 pt separator's actual ink is only 0.48-0.54 pt, so the real
# clearances are larger; the model is deliberately conservative to preserve
# the owner-approved guide geometry, and is not a measurement of the ink.  4.0 is the
# midpoint of that 1.94-5.91 gap, ~2 pt of margin on each side; a page at 3.99
# gets 0 and at 4.01 the full value, which is the intended all-or-nothing cliff.
MIN_ROW_CLEARANCE_PT = 4.0
# Used only when the page paints no comma glyph to measure; a comma's ink is
# ~0.28-0.30 em below its baseline in the embedded Arabic faces.
FALLBACK_SEP_DEPTH_EM = 0.30


def make(ops, op):
    return pikepdf.ContentStreamInstruction(ops, pikepdf.Operator(op))


# --- affine matrices, PDF convention [a b c d e f] -------------------------
def compose(m, n):
    """Row-vector product m x n — the page-space convention of MuPDF/PDF."""
    a, b, c, d, e, f = m
    big_a, big_b, big_c, big_d, big_e, big_f = n
    return (a * big_a + b * big_c, a * big_b + b * big_d,
            c * big_a + d * big_c, c * big_b + d * big_d,
            e * big_a + f * big_c + big_e, e * big_b + f * big_d + big_f)


def mat_inv(m):
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-12:
        raise ValueError("singular CTM")
    return (
        m[3] / det,
        -m[1] / det,
        -m[2] / det,
        m[0] / det,
        (m[2] * m[5] - m[3] * m[4]) / det,
        (m[1] * m[4] - m[0] * m[5]) / det,
    )


def mat_apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


# --- structure tree --------------------------------------------------------
def page_cells(pdf):
    """({page: {cell_key: {mcids, actual, td}}, denominator})."""
    cells = {}
    counter = 0

    def actual_in(node):
        if isinstance(node, pikepdf.Array):
            return any(actual_in(y) for y in node)
        if not isinstance(node, pikepdf.Dictionary):
            return False
        return "/ActualText" in node or actual_in(node.get("/K"))

    def walk(x, page=None):
        nonlocal counter
        if isinstance(x, pikepdf.Array):
            for y in x:
                walk(y, page)
            return
        if not isinstance(x, pikepdf.Dictionary):
            return
        if "/Pg" in x:
            try:
                page = pdf.pages.index(x.Pg)
            except ValueError:
                pass
        if str(x.get("/S", "")) in ("/TH", "/TD") and page is not None:
            found = []

            def mcids(node):
                if isinstance(node, pikepdf.Array):
                    for y in node:
                        mcids(y)
                elif isinstance(node, pikepdf.Dictionary):
                    if "/MCID" in node:
                        found.append(int(node.MCID))
                    else:
                        mcids(node.get("/K"))
                elif isinstance(node, (int, float)):
                    found.append(int(node))

            mcids(x.get("/K"))
            if found:
                cells.setdefault(page, {})[counter] = {
                    "mcids": found,
                    "actual": actual_in(x),
                    "td": x,
                }
                counter += 1
        walk(x.get("/K"), page)

    walk(pdf.Root.StructTreeRoot["/K"])
    return cells, counter


def font_for(page, sep):
    for name, F in page.obj.Resources.Font.items():
        if str(F.get("/Subtype")) != "/Type0":
            continue
        try:
            state = FontState(F)
        except Exception:
            continue
        rev = {v: k for k, v in state.old.items()}
        code = rev.get(sep)
        if code is not None and 0 <= code <= 0xFFFF:
            return str(name), code
    raise SystemExit(f"no Type0 font maps U+{ord(sep):04X} on this page")


# --- page text geometry ----------------------------------------------------
def page_show_origins(pdf, pno):
    """{mcid: [(x, y, size_pt), ...]} for every text show, in stream order.

    ``page_text.text_origins`` answers "where does this MCID start" and is right
    for its callers; a cell that wraps needs every show, because the line that
    matters is the last one and the first show names the first line.  Coordinates
    are PDF page space (y up); ``size_pt`` already carries the CTM scale.  The
    show text is not decoded: placement needs origins and sizes only.
    """
    page = pdf.pages[pno]
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm, stack, tm, size, leading, rise = identity, [], identity, 12.0, 0.0, 0.0
    mc_stack, out = [], {}

    for ops, op in pikepdf.parse_content_stream(page):
        name = str(op)
        if name == "q":
            stack.append(ctm)
        elif name == "Q":
            ctm = stack.pop() if stack else identity
        elif name == "cm" and len(ops) >= 6:
            ctm = compose(tuple(float(v) for v in ops[:6]), ctm)
        elif name == "BT":
            tm = identity
        elif name == "Tm" and len(ops) >= 6:
            tm = tuple(float(v) for v in ops[:6])
        elif name in ("Td", "TD") and len(ops) >= 2:
            ty = float(ops[1])
            tm = compose((1, 0, 0, 1, float(ops[0]), ty), tm)
            if name == "TD":
                leading = -ty
        elif name == "TL" and len(ops) >= 1:
            leading = float(ops[0])
        elif name == "Ts" and len(ops) >= 1:
            rise = float(ops[0])
        elif name == "T*":
            tm = compose((1, 0, 0, 1, 0, -leading), tm)
        elif name == "Tf" and len(ops) >= 2:
            size = abs(float(ops[1]))
        elif name in ("BMC", "BDC"):
            mcid = None
            if name == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary) and "/MCID" in ops[1]:
                mcid = int(ops[1].MCID)
            mc_stack.append(mcid)
        elif name == "EMC":
            if mc_stack:
                mc_stack.pop()
        elif name in ("Tj", "TJ", "'", '"'):
            if name == "'" or name == chr(34):
                tm = compose((1, 0, 0, 1, 0, -leading), tm)
            mcid = next((m for m in reversed(mc_stack) if m is not None), None)
            if mcid is None:
                continue
            x, y = mat_apply(ctm, *mat_apply(tm, 0.0, rise))
            scale = abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]) ** 0.5 or 1.0
            out.setdefault(mcid, []).append((x, y, size * scale))
    return out


def cell_lines(shows, mcids):
    """The cell's visual lines, top first; each line carries its bottom-most baseline.

    A cell may own several MCIDs (Chrome splits runs); every show of every MCID
    is a candidate, so a wrapped cell is no longer cropped to its first line.
    ``y`` is PDF page space (y up), so the visual last line is ``lines[-1]``.
    """
    picked = [show for mcid in mcids for show in shows.get(mcid, ())]
    if not picked:
        return []
    picked.sort(key=lambda s: s[1], reverse=True)
    groups = []
    for show in picked:
        if groups and abs(show[1] - groups[-1][0]) <= 0.75:
            groups[-1][1].append(show)
        else:
            groups.append([show[1], [show]])
    lines = []
    for y, items in groups:
        lines.append({
            "y": min(item[1] for item in items),
            "x_pen": min(item[0] for item in items),
            "x_pen_max": max(item[0] for item in items),
            "size": max(item[2] for item in items),
            "shows": items,
        })
    lines.sort(key=lambda line: line["y"], reverse=True)
    return lines


def trace_chars(page):
    """[(origin_x, origin_y, bbox_x0, bbox_y1, size, unicode), ...] for every painted char."""
    out = []
    for span in page.get_texttrace():
        size = float(span.get("size", 0))
        for ch in span["chars"]:
            origin, bbox = ch[2], ch[3]
            out.append((float(origin[0]), float(origin[1]), float(bbox[0]),
                        float(bbox[3]), size, int(ch[0])))
    return out


def ink_left(chars, x, y_td, size):
    """Ink x0 of the show whose pen sits at (x, y_td); None when the show paints nothing."""
    tol = max(0.75, 0.12 * size)
    hits = [bbox_x0 for ox, oy, bbox_x0, _bbox_y1, _size, _code in chars
            if abs(ox - x) <= tol and abs(oy - y_td) <= tol]
    return min(hits) if hits else None


def glyph_depth_em(chars, size, sep):
    """How far the separator glyph's ink sits below its baseline, in ems (measured).

    Same-size chars of *this* separator only, and the median: a heading's comma
    at another size carries a different bbox and skews a max into a fake 0.5 em.
    """
    depths = sorted((bbox_y1 - oy) / sz for _ox, oy, _x0, bbox_y1, sz, code in chars
                    if code == ord(sep) and sz > 0
                    and abs(sz - size) <= 0.15 * size)
    depths = [d for d in depths if d >= 0]
    if not depths:
        return FALLBACK_SEP_DEPTH_EM
    return depths[len(depths) // 2]


def row_bottom(page, baseline_td, x0, x1, em):
    """The drawn row boundary just below this cell's last line, or None.

    Two shapes exist in the corpus: a thin horizontal rule under the row
    (report/print) and a filled row stripe whose bottom edge is the boundary
    (guide).  Both are read from the page's own drawings, so the guard is the
    page's geometry, not a per-document constant.
    """
    best = None
    span = max(30.0, (x1 - x0) * 0.5)
    nearest_drawing = None
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if rect.x1 <= x0 + 1 or rect.x0 >= x1 - 1:
            continue
        if rect.height <= 2.5 and rect.width >= span:
            y = float(rect.y0)
            if baseline_td + 1.0 < y <= baseline_td + 3.0 * em:
                best = y if best is None else min(best, y)
        elif 15.0 <= rect.height <= max(120.0, 4.0 * em) and rect.width >= (x1 - x0):
            if float(rect.y0) <= baseline_td <= float(rect.y1):
                y = float(rect.y1)
                if baseline_td + 1.0 < y <= baseline_td + 3.0 * em:
                    best = y if best is None else min(best, y)
        # A last row may carry no bottom rule; the next drawn element's top is
        # then the boundary that keeps the separator out of what follows.
        top = float(rect.y0)
        if baseline_td + 1.0 < top <= baseline_td + 4.0 * em:
            nearest_drawing = top if nearest_drawing is None else min(nearest_drawing, top)
    return best if best is not None else nearest_drawing


# --- content stream --------------------------------------------------------
def last_shows(page):
    """{mcid: index of its last text-show} in content-stream order."""
    last, stack, show = {}, [], 0
    for ins in pikepdf.parse_content_stream(page):
        ops, op = ins.operands, str(ins.operator)
        if op in ("BDC", "BMC"):
            mcid = None
            if op == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary) and "/MCID" in ops[1]:
                mcid = int(ops[1].MCID)
            stack.append(mcid)
        elif op == "EMC":
            if stack:
                stack.pop()
        elif op in ("Tj", "TJ", "'", '\"'):
            show += 1
            active = next((m for m in reversed(stack) if m is not None), None)
            if active is not None:
                last[active] = show
    return last


def all_mcids(page):
    out = []
    for ins in pikepdf.parse_content_stream(page):
        ops, op = ins.operands, str(ins.operator)
        if op == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary) and "/MCID" in ops[1]:
            out.append(int(ops[1].MCID))
    return out


def add_actual_span(pdf, page, td, mcid):
    """A new Span/MCR child of the TD, outside its ActualText Span."""
    mcr = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/MCR"), Pg=page.obj, MCID=mcid))
    span = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"),
        P=td, Pg=page.obj, K=mcr))
    k = td.get("/K")
    if isinstance(k, pikepdf.Array):
        k.append(span)
    elif k is None:
        td["/K"] = span
    else:
        td["/K"] = pikepdf.Array([k, span])

    root = pdf.Root.StructTreeRoot
    nums = root.ParentTree.Nums
    key = int(page.obj.StructParents)
    arr = None
    for i in range(0, len(nums), 2):
        if int(nums[i]) == key:
            arr = nums[i + 1]
            break
    if arr is None:
        arr = pikepdf.Array()
        nums.append(key)
        nums.append(arr)
    while len(arr) <= mcid:
        arr.append(None)
    arr[mcid] = span


def literal_to_hex(data):
    """Rewrite every PDF literal string `(…)` in a content stream to a hex `<…>` string.

    ``pikepdf.unparse_content_stream`` re-serialises a hex string whose bytes happen to be printable as a
    literal: the guide's page-10 `<0a37>` becomes `(\\n7)`.  `fix_text_layer` models hex shows only and refuses
    a literal by name, so the second pass could not run over a document this writer touched.  The two forms are
    the same string (ISO 32000-1 §7.3.4.2); this conversion is byte-level only and does not change a codepoint,
    a glyph position or the visible page.  The parser handles the escapes the unparser emits: n r t b f,
    `\\(` `\\)` `\\\\`, 1-3 octal digits, and a backslash-newline continuation.
    """
    out = bytearray()
    i, n = 0, len(data)
    escapes = {0x6E: 0x0A, 0x72: 0x0D, 0x74: 0x09, 0x62: 0x08, 0x66: 0x0C}
    while i < n:
        if data[i] != 0x28:                       # '('
            out.append(data[i]); i += 1
            continue
        i += 1; depth, buf = 1, bytearray()
        while i < n and depth:
            c = data[i]
            if c == 0x5C:                         # backslash
                i += 1
                if i >= n:
                    break
                e = data[i]
                if e in escapes:
                    buf.append(escapes[e]); i += 1
                elif e in b"()\\":
                    buf.append(e); i += 1
                elif 0x30 <= e <= 0x37:           # 1-3 octal digits
                    val, k = 0, 0
                    while i < n and k < 3 and 0x30 <= data[i] <= 0x37:
                        val = val * 8 + data[i] - 0x30; i += 1; k += 1
                    buf.append(val & 0xFF)
                elif e == 0x0D:                   # backslash + CR(LF) = continuation
                    i += 1
                    if i < n and data[i] == 0x0A:
                        i += 1
                elif e == 0x0A:
                    i += 1
                else:
                    buf.append(e); i += 1
            elif c == 0x28:
                depth += 1; buf.append(c); i += 1
            elif c == 0x29:
                depth -= 1; i += 1
                if depth == 0:
                    break
                buf.append(c)
            else:
                buf.append(c); i += 1
        out += b"<" + buf.hex().encode() + b">"
    return bytes(out)


def separator_object(font, code_bytes):
    return [
        make([], "q"),
        make([], "BT"),
        make([font, 1], "Tf"),
        make([3], "Tr"),
        make([1, 0, 0, 1, 0, 0], "Tm"),
        make([pikepdf.Name("/ReversedChars")], "BMC"),
        make([pikepdf.String(code_bytes)], "Tj"),
        make([], "EMC"),
        make([], "ET"),
        make([], "Q"),
    ]


def cell_end(mu, chars, shows, cell, sep):
    """The cell's last-line end: baseline, left ink, font size, and full descent room."""
    lines = cell_lines(shows, cell["mcids"])
    if not lines:
        return None
    line = lines[-1]  # bottom-most baseline: the visual last line
    baseline = mu.rect.height - line["y"]
    em = line["size"]
    x0 = line["x_pen"]
    for sx, sy, _size in line["shows"]:
        ink = ink_left(chars, sx, mu.rect.height - sy, em)
        if ink is not None:
            x0 = min(x0, ink)
    x1 = line["x_pen_max"] + em
    row_b = row_bottom(mu, baseline, x0, x1, em)
    depth = glyph_depth_em(chars, em, sep)
    full = min(DESCENT_EM * em, MAX_DESCENT_PT)
    clear = (row_b - ROW_MARGIN_PT - (baseline + full + depth * em)) if row_b is not None else None
    return {"baseline": baseline, "x0": x0, "full": full, "clear": clear, "descent": 0.0}


def insert(pdf, doc, cells, denominator, sep):
    touched = skipped = 0
    descents = []
    for pno, numbered in cells.items():
        page = pdf.pages[pno]
        mu = doc[pno]
        shows = page_show_origins(pdf, pno)
        chars = trace_chars(mu)
        last = last_shows(page)
        target = {}
        actual_target = {}
        for key, cell in numbered.items():
            drawn = [m for m in cell["mcids"] if m in last]
            if not drawn:
                skipped += 1
                continue
            chosen = max(drawn, key=lambda m: last[m])
            target[chosen] = key
            if cell["actual"]:
                actual_target[chosen] = key
        if not target:
            continue

        # One geometry per page, so a single page never mixes two separator
        # heights: the full descent is used only if EVERY cell's last line
        # keeps MIN_ROW_CLEARANCE_PT above its drawn row boundary.
        placements = {}
        for key, cell in numbered.items():
            end = cell_end(mu, chars, shows, cell, sep)
            if end is not None:
                placements[key] = end
        allowed = bool(placements) and all(
            end["clear"] is not None and end["clear"] >= MIN_ROW_CLEARANCE_PT
            for end in placements.values())
        for end in placements.values():
            end["descent"] = end["full"] if allowed else 0.0

        name, code = font_for(page, sep)
        font = pikepdf.Name(name)
        code_bytes = int(code).to_bytes(2, "big")

        new_for = {}
        next_mcid = max(all_mcids(page) + [m for c in numbered.values() for m in c["mcids"]], default=-1) + 1
        for mcid, key in actual_target.items():
            new_for[mcid] = next_mcid
            add_actual_span(pdf, page, numbered[key]["td"], next_mcid)
            next_mcid += 1

        out, ctm, gs, mcids = [], (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), [], []
        show = 0
        for ins in pikepdf.parse_content_stream(page):
            ops, op = ins.operands, str(ins.operator)
            if op in ("Tj", "TJ", "'", '\"'):
                show += 1
            if op == "q":
                gs.append(ctm)
                out.append(ins)
            elif op == "Q":
                if gs:
                    ctm = gs.pop()
                out.append(ins)
            elif op == "cm" and len(ops) == 6:
                ctm = compose(tuple(float(v) for v in ops), ctm)
                out.append(ins)
            elif op in ("BDC", "BMC"):
                mcid = None
                if op == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary) and "/MCID" in ops[1]:
                    mcid = int(ops[1].MCID)
                mcids.append(mcid)
                out.append(ins)
            elif op == "EMC":
                closed = mcids.pop() if mcids else None
                if closed in target and show == last.get(closed):
                    end = placements.get(target[closed])
                    if end is not None:
                        descent = end["descent"]
                        px = end["x0"] - GAP
                        py = mu.rect.height - (end["baseline"] + descent)
                        try:
                            x, y = mat_apply(mat_inv(ctm), px, py)
                            obj = separator_object(font, code_bytes)
                            for j, part in enumerate(obj):
                                if str(part.operator) == "Tm":
                                    obj[j] = make([1, 0, 0, 1, round(x, 4), round(y, 4)], "Tm")
                            if closed in actual_target:
                                new = new_for[closed]
                                out.append(ins)
                                out += [make([pikepdf.Name("/Span"), pikepdf.Dictionary(MCID=new)], "BDC")]
                                out += obj
                                out += [make([], "EMC")]
                                touched += 1
                                descents.append(descent)
                                continue
                            out += obj
                            touched += 1
                            descents.append(descent)
                        except Exception:
                            skipped += 1
                out.append(ins)
            else:
                out.append(ins)
        page.obj.Contents = pdf.make_stream(literal_to_hex(pikepdf.unparse_content_stream(out)))
    spread = f", descent {min(descents):.2f}-{max(descents):.2f} pt" if descents else ""
    print(f"{sep}: {touched}/{denominator} cell(s) (skipped {skipped}{spread})")
    return touched, skipped


def apply(in_pdf, out_pdf, sep="comma"):
    """Refuse: F-5 was deleted on 2026-12-19; the build no longer adds invisible text."""
    raise RuntimeError("F-5 table separator is retired (deleted 2026-12-19); apply() is disabled")
    """
    Accept the approved separator; return the number of cells touched.

    ``in_pdf == out_pdf`` is supported (the build's [4d] step writes in
    place): the document is saved to a sibling temp and atomically replaced,
    so a failure never leaves a half-written PDF.  A document with no TH/TD
    (the invoice, najd) is copied unchanged and returns 0 — the build's
    contract is 0/0 and no re-save.
    """
    if sep not in SEPARATORS:
        raise ValueError(f"unsupported separator {sep!r}; the approved feature is {sorted(SEPARATORS)}")
    pdf = pikepdf.open(in_pdf)
    doc = pymupdf.open(in_pdf)
    cells, denominator = page_cells(pdf)
    if denominator == 0:
        if os.path.abspath(in_pdf) != os.path.abspath(out_pdf):
            shutil.copyfile(in_pdf, out_pdf)
        return 0
    touched, _skipped = insert(pdf, doc, cells, denominator, SEPARATORS[sep])
    same = os.path.abspath(in_pdf) == os.path.abspath(out_pdf)
    target = out_pdf + ".sep.tmp" if same else out_pdf
    pdf.save(target)
    if same:
        os.replace(target, out_pdf)
    return touched


def spec_mode(spec_name: str | None) -> int:
    """`--spec NAME` with no input/output: judge the spec's own build against the F-5 rule.

    A document whose structure tree carries no /TH or /TD cell has nothing the rule applies to: the build's
    step [4d] returned 0 cells, and this prints that measured count instead of an empty pass. A document
    with cells is checked the way CI checks it: a fresh base build without the separator in a temporary
    directory, then the independent checker on (base, delivered file).
    """
    import subprocess
    import tempfile
    sys.path.insert(0, str(HERE.parent))
    import spec_loader
    spec = spec_loader.load(spec_name)
    pdf_path = spec_loader.default_pdf(spec)
    if not os.path.exists(pdf_path):
        print(f"FAIL table-separator: {pdf_path} is absent (build it first: build.py --spec {spec.__name__})")
        return 1
    with pikepdf.open(pdf_path) as pdf:
        cells = 0

        def walk(node):
            nonlocal cells
            if isinstance(node, pikepdf.Array):
                for child in node:
                    walk(child)
                return
            if not isinstance(node, pikepdf.Dictionary):
                return
            if str(node.get("/S", "")) in ("/TH", "/TD"):
                cells += 1
            walk(node.get("/K"))

        walk(pdf.Root.StructTreeRoot["/K"])
        pages = len(pdf.pages)
    if cells == 0:
        print(f"PASS table-separator ({spec.__name__}): 0 /TH or /TD cells in {pdf_path} ({pages} pages)"
              " — the F-5 rule is a declared no-op on this document")
        return 0
    with tempfile.TemporaryDirectory(prefix="table-base-") as tmp:
        base = os.path.join(tmp, "base.pdf")
        env = dict(os.environ, PDF_SPEC=spec.__name__)
        build = subprocess.run([sys.executable, str(HERE.parent / "build.py"), str(HERE.parent / spec.SOURCE_HTML),
                                base, "--no-table-separator"], env=env, capture_output=True, text=True)
        if build.returncode != 0 or not os.path.exists(base):
            print(f"FAIL table-separator: the base build (--no-table-separator) failed: {build.stderr[-300:] or build.stdout[-300:]}")
            return 1
        chk = subprocess.run([sys.executable, str(HERE / "check_table_separators.py"), base, pdf_path, "--sep", "comma"])
        return chk.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--sep", choices=sorted(SEPARATORS), default="comma")
    ap.add_argument("--spec", default=os.environ.get("PDF_SPEC"),
                    help="judge the spec's own build (no input/output needed; default: $PDF_SPEC)")
    args = ap.parse_args()
    if args.spec and not args.input and not args.output:
        raise SystemExit(spec_mode(args.spec))
    if not args.input or not args.output:
        ap.error("input and output are required (or pass --spec NAME alone to judge the spec's own build)")
    touched = apply(args.input, args.output, args.sep)
    print(f"wrote {args.output} ({touched} separator(s))")


if __name__ == "__main__":
    main()
