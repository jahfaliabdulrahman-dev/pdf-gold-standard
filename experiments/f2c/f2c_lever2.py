"""Lever 2: /Span << /ActualText <FEFF...>>> — the logical replacement, glyphs untouched.

Measured structure fact (PDFium chromium/8149: cpdf_textpage.cpp:962-1067, 1096-1148):
  · PreMarkedContent returns kDone only when the previous object has the SAME mark count and
    the SAME innermost parameter pointer. A /ReversedChars BMC inside the Span changes the
    count at the Latin->Arabic boundary, so the replacement is emitted a second time.
  · One emission therefore requires a uniform mark chain. This module exposes:
      plain       — the task's literal lever (Span around BT, inner /ReversedChars untouched).
      plain-lrm   — plain + U+200E first in the ActualText (direction declaration).
      uniform     — exploratory only, outside the gated run: /ReversedChars moved outside the
                    Span to cover the whole line; one emission; the tag is false for Latin.
      no-rev      — exploratory only, outside the gated run: /ReversedChars removed; one
                    emission; violates the task's "visual Arabic must be tagged" rule.
"""
from __future__ import annotations

import re

import pikepdf

from f2c_common import BLOCK_RE, PageFonts, content_bytes, find_seller_blocks, write_content

SPAN_OPEN = b"/Span << /ActualText <"
SPAN_CLOSE = b"> >> BDC\n"
REV_OPEN = b"/ReversedChars BMC\n"
REV_RE = rb"/ReversedChars BMC\r?\n"
REV_CLOSE_RE = rb"0 Tr\r?\nEMC\r?\n"


def _payload(text: str) -> bytes:
    return (b"\xfe\xff" + text.encode("utf-16-be")).hex().upper().encode()


def _strip_rev(body: bytes) -> bytes:
    found = len(re.findall(REV_RE, body))
    if found != 1:
        raise RuntimeError(f"expected one /ReversedChars BMC, found {found}")
    stripped = re.sub(REV_RE, b"", body, count=1)
    if len(re.findall(REV_CLOSE_RE, stripped)) != 1:
        raise RuntimeError("the ReversedChars close is not the expected `0 Tr / EMC` pair")
    stripped = re.sub(REV_CLOSE_RE, b"0 Tr\n", stripped, count=1)
    return stripped


def _wrap(body: bytes, text: str, variant: str) -> bytes:
    span = SPAN_OPEN + _payload(text) + SPAN_CLOSE
    if variant == "plain":
        return span + body + b"EMC\n"
    if variant == "plain-lrm":
        return SPAN_OPEN + _payload("\u200e" + text) + SPAN_CLOSE + body + b"EMC\n"
    if variant == "uniform":
        return REV_OPEN + SPAN_OPEN + _payload("\u200e" + text) + SPAN_CLOSE + _strip_rev(body) + b"EMC\nEMC\n"
    if variant == "no-rev":
        return SPAN_OPEN + _payload("\u200e" + text) + SPAN_CLOSE + _strip_rev(body) + b"EMC\n"
    raise ValueError(variant)


def apply(pdf, page, fonts: PageFonts, text: str, variant: str) -> list[dict]:
    blocks = find_seller_blocks(pdf, page, fonts)
    raw = content_bytes(page)
    replacements = {m.start(): _wrap(m.group(0), text, variant) for _i, m, _g in blocks}
    chunks: list[bytes] = []
    pos = 0
    for m in BLOCK_RE.finditer(raw):
        chunks.append(raw[pos:m.start()])
        chunks.append(replacements.get(m.start(), m.group(0)))
        pos = m.end()
    chunks.append(raw[pos:])
    write_content(page, b"".join(chunks))
    return [{"block": i, "y": round(min(g.y for g in glyphs), 2), "size": glyphs[0].size}
            for i, _m, glyphs in blocks]


def run(src: str, dst: str, text: str, variant: str) -> list[dict]:
    pdf = pikepdf.open(src)
    page = pdf.pages[0]
    fonts = PageFonts(page)
    rows = apply(pdf, page, fonts, text, variant)
    pdf.save(dst)
    return rows
