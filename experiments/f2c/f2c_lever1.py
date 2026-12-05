"""Lever 1: zero-ink anchor inside the same show + logical unit order + LRM anchors.

Design (measured against PDFium chromium/8149):
  · one BT...ET per logical unit (Arabic word / separator / Latin run), so every unit is ONE
    CPDF_TextObject and its GetPos() is the text position at its show;
  · the first string of each unit is a blank zero-width GID of a cloned font, mapped to U+200E.
    The glyph is empty and its /W is 0, so it draws nothing and does not advance the pen;
  · the anchor x is the line's right edge for the first logical unit, then +0.5 em per unit.
    The x-sort therefore yields logical order even though the visible glyphs are at visual x;
  · each visible glyph is placed at its original x by a TJ number. A backward (leftward) jump
    yields negative spacing inside the object, so ProcessTextObjectItems adds no space
    (cpdf_textpage.cpp:1406-1429); the space between units comes from ProcessInsertObject's
    geometric rule (1221-1347) and is the only separator;
  · hidden 3 Tr copies stay at their natural x and keep their 3 Tr mode (the task's hard rule).

`side="left"` is a diagnostic only: it places the anchors left of the line as the assignment's
wording says, and measures what the hidden copy does when it sorts after every anchor.
"""
from __future__ import annotations

import pikepdf

from f2c_common import (ANCHOR_EM, ANCHOR_FONT, BLOCK_RE, PageFonts, choose_anchor_code,
                        clone_anchor_font, content_bytes, find_seller_blocks, glyphs_in_block,
                        write_content)


class Lever1Error(RuntimeError):
    pass


def _is_space(g) -> bool:
    return g.ch == " " or g.code == 0x0003


def _is_pipe(g) -> bool:
    return g.ch == "|" or g.code == 0x007B


def _arabic(g) -> bool:
    return bool(g.ch) and "\u0600" <= g.ch <= "\u06FF"


def _tokens(glyphs):
    """Visual tokens inside /ReversedChars: split at spaces; the pipe is its own token."""
    tokens: list[list] = []
    cur: list = []
    for g in glyphs:
        if _is_space(g):
            if cur:
                tokens.append(cur)
                cur = []
        elif _is_pipe(g):
            if cur:
                tokens.append(cur)
                cur = []
            tokens.append([g])
        else:
            cur.append(g)
    if cur:
        tokens.append(cur)
    return tokens


def _attach_hidden(tokens, hidden):
    """A hidden copy belongs to the nearest visible token on its left (its word)."""
    for h in hidden:
        best = None
        for token in tokens:
            if max(g.x for g in token) <= h.x + 1e-6:
                if best is None or max(g.x for g in best) < max(g.x for g in token):
                    best = token
        if best is None:
            raise Lever1Error(f"hidden glyph at x={h.x:.2f} has no visible token on its left")
        best.append(h)


def _tj(unit, ax: float, w: dict[int, float], dw: float, size: float, anchor_code: int) -> bytes:
    parts = [f"<{anchor_code:04X}>".encode()]
    pen = ax
    for g in unit:
        if g.tr == 3:
            continue
        num = -(g.x - pen) * 1000.0 / size
        if abs(num) > 1e-4:
            parts.append(("%.4f" % num).encode())
        parts.append(("<%04X>" % g.code).encode())
        pen = g.x + w.get(g.code, dw) * size / 1000.0
    return b"[" + b" ".join(parts) + b"] TJ\n"


def _rebuild_block(pdf, block: bytes, fonts: PageFonts, anchor_code: int,
                   font_name: str, side: str = "right") -> bytes:
    glyphs = glyphs_in_block(pdf, block, fonts)
    if not glyphs:
        raise Lever1Error("empty seller block")
    sizes = {g.size for g in glyphs}
    ys = {round(g.y, 4) for g in glyphs}
    fonts_in_block = {g.font for g in glyphs}
    if len(sizes) != 1 or len(ys) != 1:
        raise Lever1Error(f"the seller block is not one line: sizes={sizes} ys={ys}")
    if fonts_in_block != {font_name}:
        raise Lever1Error(f"the seller block uses {fonts_in_block}, not the single {font_name} face")
    modes = {g.tr for g in glyphs}
    if not modes <= {0, 3}:
        raise Lever1Error(f"unhandled text render modes in the seller block: {modes}")
    if glyphs[0].tr != 0:
        raise Lever1Error("the seller block does not start in 0 Tr: the mode is inherited, not measured")
    size = sizes.pop()
    y = ys.pop()

    rev_start = next((i for i, g in enumerate(glyphs) if g.rev), None)
    if rev_start is None:
        raise Lever1Error("no /ReversedChars run in the seller block")
    latin = glyphs[:rev_start]
    inside = glyphs[rev_start:]
    hidden = [g for g in inside if g.tr == 3]
    visible = [g for g in inside if g.tr == 0]

    tokens = _tokens(visible)
    _attach_hidden(tokens, hidden)
    word_tokens = [t for t in tokens if any(_arabic(g) for g in t)]
    pipe_tokens = [t for t in tokens if any(_is_pipe(g) for g in t)]
    if not word_tokens:
        raise Lever1Error("no Arabic word tokens")
    units = list(reversed(word_tokens)) + pipe_tokens + [latin]
    units = [[g for g in u if not _is_space(g)] if u is not latin else u for u in units]
    units = [u for u in units if u]
    if not units or units[-1] != latin:
        raise Lever1Error("the Latin run did not stay the last unit")

    w, dw = fonts.widths(font_name)
    eps = ANCHOR_EM * size
    if side == "right":
        first = max(g.x for g in glyphs)
        anchor_at = lambda k: first + k * eps  # noqa: E731
    elif side == "left":
        first = min(g.x for g in glyphs) - eps
        anchor_at = lambda k: first + k * eps  # noqa: E731
    else:
        raise Lever1Error(f"unknown anchor side {side!r}")
    out: list[bytes] = []

    def emit_unit(unit, ax):
        out.append(b"BT\n" + ANCHOR_FONT.encode() + b" %.6f Tf\n" % size)
        out.append(b"1 0 0 -1 %.4f %.4f Tm\n" % (ax, y))
        if any(_arabic(g) for g in unit):
            out.append(b"/ReversedChars BMC\n")
        out.append(_tj(unit, ax, w, dw, size, anchor_code))
        if any(_arabic(g) for g in unit):
            out.append(b"EMC\n")
        out.append(b"ET\n")

    emit_unit(units[0], anchor_at(0))
    # Hidden copies belong to the first logical unit after the reversal. They are emitted after
    # its TJ at their natural x, in 3 Tr, so the x-sort keeps them next to their word (x_max),
    # before the next anchor at x_max + eps. With side="left" they are left to sort after every
    # anchor; that is exactly the failure the diagnostic measures.
    for g in [g for g in units[0] if g.tr == 3]:
        out.append(b"BT\n" + ANCHOR_FONT.encode() + b" %.6f Tf\n1 0 0 -1 %.4f %.4f Tm\n/ReversedChars BMC\n3 Tr\n<%04X> Tj\n0 Tr\nEMC\nET\n"
                   % (size, g.x, g.y, g.code))
    for k, unit in enumerate(units[1:], 1):
        if any(g.tr == 3 for g in unit):
            raise Lever1Error("a hidden copy outside the first logical unit is outside this probe's scope")
        emit_unit(unit, anchor_at(k))
    return b"".join(out)


def apply(pdf, page, fonts: PageFonts, side: str = "right") -> list[dict]:
    """Rewrite both seller-name blocks in place; return one row per block."""
    blocks = find_seller_blocks(pdf, page, fonts)
    font_names = {g.font for _i, _m, glyphs in blocks for g in glyphs}
    if len(font_names) != 1:
        raise Lever1Error(f"the two seller blocks use different fonts: {font_names}")
    font_name = font_names.pop()
    used = {g.code for _i, _m, glyphs in blocks for g in glyphs}
    anchor_code = choose_anchor_code(fonts.font(font_name), used)
    clone_anchor_font(pdf, page, source=font_name, code=anchor_code, resources=fonts.resources,
                       used_codes=used)
    raw = content_bytes(page)
    replacements = {m.start(): _rebuild_block(pdf, m.group(0), fonts, anchor_code, font_name, side)
                    for _i, m, _g in blocks}
    chunks: list[bytes] = []
    pos = 0
    for m in BLOCK_RE.finditer(raw):
        chunks.append(raw[pos:m.start()])
        chunks.append(replacements.get(m.start(), m.group(0)))
        pos = m.end()
    chunks.append(raw[pos:])
    write_content(page, b"".join(chunks))
    return [{"block": i, "y": round(min(g.y for g in glyphs), 2), "size": glyphs[0].size,
             "font": font_name, "anchor_code": anchor_code, "side": side}
            for i, _m, glyphs in blocks]


def run(src: str, dst: str, side: str = "right") -> list[dict]:
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    fonts = PageFonts(page)
    rows = apply(pdf, page, fonts, side=side)
    pdf.save(dst)
    return rows
