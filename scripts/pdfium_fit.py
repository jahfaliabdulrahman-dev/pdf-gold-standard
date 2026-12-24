"""The writer's last pass: fit glyph advances to PDFium's two line-layout guesses (`conformance/pdfium_layout.py`).

PDFium works on TEXT OBJECTS (one `Tj` each), not on glyphs. A word space is judged between the object that ends
left of it and the one that starts right of it, from the advance of the first one's LAST glyph and of the second
one's FIRST. A line is judged against its rightmost object's last glyph. So the pass reads one record per show
(where it starts, where ALL its advances end it, its first and last advance) and changes only the glyph PDFium
measures — an alias CID over a copy of the outline, so /W and hmtx agree. Every show stays where it was: a glyph
changed at the start of a show splits it, and the rest of the show is put back with its own `Td`. Nothing moves on
the page, so the other readers see the same file.
"""
from __future__ import annotations

import re
import unicodedata

import pikepdf

from conformance import pdfium_layout
from conformance.pdfops import OP

LAYOUT_TOK = re.compile(
    rb"(/F\w+)\s+([\d.]+)\s+Tf|((?:-?[\d.]+\s+){6})Tm\b|((?:-?[\d.]+\s+){6})cm\b|(-?[\d.]+) (-?[\d.]+) Td\b"
    rb"|<([0-9A-Fa-f]+)>\s*Tj\b|" + OP + rb"(BT|ET|q|Q)(?![\w*])")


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


def _text_of(st, cid):
    return st.map[cid] if cid in st.map else st.base(cid)


def _is_anchor(st, codes, units, text):
    """A marks wrapper's anchor (`fix_text_layer.place_mark_anchors`): a blank glyph of no width mapped to
    U+200B. PDFium never sees it (`ProcessTextObject` returns on an empty box), so it is no part of a line here,
    or a second writer pass would fit the glyphs around a neighbour PDFium does not have. Its CID was made by an
    earlier pass, so the glyph is read from the font's /CIDToGIDMap, not from this pass's aliases."""
    if any(units) or not text or text.strip("\u200b"):
        return False
    font = getattr(st, "D", None)                 # the writer's own state; a reader's state maps every CID itself
    stored = font.get("/CIDToGIDMap") if font is not None else None
    table = stored.read_bytes() if isinstance(stored, pikepdf.Stream) else b""
    order = st.tt.getGlyphOrder()
    gids = [st.gid[c] if c in st.gid else int.from_bytes(table[2 * c:2 * c + 2], "big") if table else c
            for c in codes]
    return all(g < len(order) and st.tt["glyf"][order[g]].numberOfContours == 0 for g in gids)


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
                shown = abs(size) * scale
                text = "".join(_text_of(st, c) for c in codes)
                if not _is_anchor(st, codes, units, text):
                    out.append({
                        "at": t.start(7) - 1, "hex": t.start(7), "st": st, "codes": codes, "units": units,
                        "tf": size, "size": shown, "x": page[4], "y": page[5],
                        "end": page[4] + sum(units) * shown / 1000, "first": units[0], "last": units[-1],
                        "pen": pen, "moved": moved, "upright": abs(page[1]) < 1e-6 and abs(page[2]) < 1e-6,
                        "inked": any(_inked(st, c) for c in codes), "text": text})
                pen += sum(units) / 1000 * size
            moved = False
        elif t.group(8) == b"BT":
            line, pen, moved = identity, 0.0, True
        elif t.group(8) == b"q":
            stack.append(ctm)
        elif t.group(8) == b"Q" and stack:
            ctm = stack.pop()
    return out


def same_line(a, b):
    return abs(a["y"] - b["y"]) <= pdfium_layout.LINE_BAND * max(a["size"], b["size"])


def is_word_end(show):
    """Can this show begin or end a word on its line? Not a mark or a direction control (PDFium takes no space
    from one), and not rotated text (its x is not its place along its own line). A drawn glyph whose text sits in
    hidden companions has no text of its own and still counts."""
    if not show["inked"] or not show["upright"]:
        return False
    return not show["text"] or any(unicodedata.category(ch) not in ("Mn", "Mc", "Me", "Cf") for ch in show["text"])


def neighbours(space, ends):
    """(the show that ends left of `space`, the one that starts at or after it) among the word ends of its line."""
    near = [s for s in ends if same_line(s, space)]
    left = max((s for s in near if s["x"] < space["x"] - 0.01), key=lambda s: s["x"], default=None)
    right = min((s for s in near if s["x"] >= space["x"] - 0.01), key=lambda s: s["x"], default=None)
    return left, right, near


def _advance_on_page(show, units):
    return units * show["size"] / 1000


def _word_space(left, right, near):
    """(target show, glyph index, units) that lets PDFium read the space between `left` and `right`, or None."""
    side = "last" if left["last"] >= right["first"] else "first"
    target, index = (left, len(left["codes"]) - 1) if side == "last" else (right, 0)
    width = target[side]
    glyph_x = target["end"] - _advance_on_page(target, width) if side == "last" else target["x"]
    # the narrowed glyph still reaches its own hidden letters: a gap opened there reads as a space inside the word
    inside = [s["x"] - glyph_x for s in near if s is not target
              and _advance_on_page(target, width) / 2 < s["x"] - glyph_x < _advance_on_page(target, width) - 0.01]
    floor = min(inside, default=0.0) * 1000 / target["size"]

    def gap_of(units):
        if target is left:
            return right["x"] - (glyph_x + _advance_on_page(target, units))
        return right["x"] - left["end"]

    def threshold_of(units):
        return pdfium_layout.space_threshold(units if target is left else left["last"], left["size"],
                                             units if target is right else right["first"], right["size"])

    units = pdfium_layout.widest_that_reads(gap_of, threshold_of, width, floor)
    if units is None:
        return None
    if target is right:                  # what follows the narrowed glyph must not now be read as another word
        if len(right["codes"]) > 1:
            after = (glyph_x + _advance_on_page(right, width), right["units"][1], right["size"])
        else:
            later = min((s for s in near if s["x"] > right["x"] + 0.01), key=lambda s: s["x"], default=None)
            after = None if later is None else (later["x"], later["first"], later["size"])
        if after is not None and pdfium_layout.reads_a_space(
                after[0] - glyph_x - _advance_on_page(right, units), units, right["size"], after[1], after[2]):
            return None
    return target, index, units


def _set_advance(show, index, units):
    """Change one glyph. Where the show ENDS is what PDFium judges the next space from: a SPLIT does not move it (the
    rest of the show is put back at its own place with a `Td`), so only the last glyph's change moves the end."""
    show["units"][index] = units
    show["first"], show["last"] = show["units"][0], show["units"][-1]
    if index == len(show["units"]) - 1:
        show["end"] = show["x"] + _advance_on_page(show, sum(show["units"]))


def _fit_word_spaces(shows, ends, changed, stats):
    """Where PDFium would not read the space between two words, narrow the wider neighbour's advance.

    The threshold grows with the wider glyph (a merged «صي» of 1426 units asks for 237.7 and the space is 236),
    so the advance that makes PDFium read the space follows from the threshold itself.
    """
    for space in shows:
        if space["inked"] or space["text"] != " " or not space["upright"]:
            continue
        left, right, near = neighbours(space, ends)
        if left is None or right is None:
            continue
        gap = right["x"] - left["end"]
        # a space written over a glyph (the one added at a wrapped line's end) separates nothing on this line
        if gap < pdfium_layout.WORD_GAP * max(left["size"], right["size"]):
            continue
        if pdfium_layout.reads_a_space(gap, left["last"], left["size"], right["first"], right["size"]):
            continue
        fit = _word_space(left, right, near)
        if fit is None:
            stats["word_space_unfitted"] += 1
            continue
        target, index, units = fit
        _set_advance(target, index, units)
        changed.setdefault(id(target), (target, {}))[1][index] = units
        stats["word_space_fitted"] += 1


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


def _can_carry_line(anchor, units, ends):
    """May the anchor's last glyph be `units` wide without changing how PDFium reads either side of it?

    Only the NEAREST word end on each side matters; text in another column, beyond a wide gap, stays a space away.
    """
    near = [s for s in ends if s is not anchor and same_line(s, anchor)]
    end = anchor["end"] + _advance_on_page(anchor, units - anchor["last"])
    right = min((s for s in near if s["x"] > anchor["x"] + 0.01), key=lambda s: s["x"], default=None)
    if right is not None:
        before = pdfium_layout.reads_a_space(right["x"] - anchor["end"], anchor["last"], anchor["size"],
                                             right["first"], right["size"])
        after = pdfium_layout.reads_a_space(right["x"] - end, units, anchor["size"], right["first"], right["size"])
        if end >= right["x"] or before != after:
            return False
    left = max((s for s in near if s["x"] < anchor["x"] - 0.01), key=lambda s: s["x"], default=None)
    if left is not None and len(anchor["codes"]) == 1:        # its first advance changes with its last
        gap = anchor["x"] - left["end"]
        before, after = [pdfium_layout.reads_a_space(gap, left["last"], left["size"], u, anchor["size"])
                         for u in (anchor["first"], units)]
        if before and not after:
            return False
    return True


def _fit_line_anchors(shows, ends, changed, stats):
    """Where PDFium would cut a line in two, widen the glyph it measures the line against.

    Every later object is compared with the line's rightmost one: one further above or below than half the wider
    advance starts a new group, and the groups are then joined in the wrong order (a list number pasted inside its
    own sentence, the last letter of a word copied elsewhere). A raised tashkeel mark is enough.
    """
    inked = [s for s in shows if s["inked"] and s["upright"]]
    carrier = _line_carriers(inked)
    group = []
    for show in inked:
        if not group:
            group = [show]
            continue
        anchor = group[-1]
        dy = abs(show["y"] - anchor["y"])
        if pdfium_layout.cuts_line(dy, anchor["last"], anchor["size"], show["first"], show["size"]):
            if not same_line(carrier[id(show)], carrier[id(anchor)]):
                group = [show]                                  # a real new line
                continue
            units = int(2 * dy * 1000 / anchor["size"]) + 2
            letter = any(unicodedata.category(ch)[0] in "LN" for ch in anchor["text"])
            # left as PDFium reads it, and not counted: the anchor is punctuation, or the wider glyph would swallow
            # what follows it mid-line. Most such cuts move no word (the list-number and word gates judge the effect).
            if not letter or not _can_carry_line(anchor, units, ends):
                group = [show]
                continue
            index = len(anchor["codes"]) - 1
            _set_advance(anchor, index, units)
            changed.setdefault(id(anchor), (anchor, {}))[1][index] = units
            stats["line_anchor_fitted"] += 1
        for i in range(len(group), 0, -1):
            if show["x"] >= group[i - 1]["x"]:
                group.insert(i, show)
                break
        else:
            group.insert(0, show)


def _with_advances(data, shows, changed):
    """`data` with the changed glyphs re-addressed, and every glyph left exactly where it was.

    The pen moves by each advance, so whatever follows a changed glyph needs its old place given back: the rest of
    its own show (split off with a `Td`), and a later show with no `Td` of its own. A `Td` is measured from the
    line's origin, so the next one is corrected by the same amount.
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
            if id(what) not in changed:
                continue
            st, new, hexes = what["st"], changed[id(what)][1], []
            old = what["was"]
            for index, code in enumerate(what["codes"]):
                if index in new:
                    advance = -int(-new[index] * st.upem // 1000)          # round UP to a whole font unit
                    code = st.want(code, _text_of(st, code), width=advance * 1000 / st.upem)
                hexes.append(b"%04X" % code)
                if index in new and index + 1 < len(what["codes"]):        # put the rest of the show back
                    origin = what["pen"] + sum(old[:index + 1]) / 1000 * what["tf"]
                    hexes.append(b"> Tj %.6f 0 Td <" % (origin - shift))
                    shift = origin
            edits.append((what["hex"], 4 * len(what["codes"]), b"".join(hexes)))
            pen_moved = len(what["codes"]) - 1 in new
    out = bytearray(data)
    for at, length, replacement in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        out[at:at + length] = replacement
    return bytes(out)


def fit_pdfium_layout(data, masked, fontmap, st_of, stats):
    """The last pass over a stream: word spaces first, then whole lines (a narrowed glyph is part of the line).

    `masked` is `data` with the same length and nothing in it that could be mistaken for an operator; it is read,
    `data` is written.
    """
    shows = layout_shows(masked, fontmap, st_of)
    for show in shows:
        show["was"] = list(show["units"])
    ends = [s for s in shows if is_word_end(s)]
    changed = {}
    _fit_word_spaces(shows, ends, changed, stats)
    _fit_line_anchors(shows, ends, changed, stats)
    return _with_advances(data, shows, changed) if changed else data
