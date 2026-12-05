#!/usr/bin/env python3
"""F2D Phase A2 · the one mutator the three probes share (+ the four gates each must pass).

WHY A MUTATOR AND NOT A PRODUCTION PATCH: the question this phase answers is "does a text-layer
fix exist that leaves the pixels alone and keeps every consumer green?" — so the fix must be applied
to an already-built PDF on the side, measured, and thrown away. Nothing here writes to
`pdf_gold/` or `scripts/`.

THE MARK IS A GLYPH, NOT A CHARACTER. A PDF content stream carries glyph codes, not Unicode, so
"insert U+200F" cannot be done by writing U+200F into the stream. The repository already solved
this in `experiments/f2c/f2c_common.py`: clone the font, point a blank zero-width CID at the mark in
the clone's ToUnicode, and show that CID. It paints nothing (empty outline, zero advance), so the
150 dpi pixels cannot move, while the extracted text carries a real strong-direction mark. This
module reuses that lever (`clone_anchor_font`) instead of re-deriving it.

EVERY APPLIED MUTATION MUST PASS FOUR GATES BEFORE ITS TEXT IS BELIEVED:
  1. pixels      — the 150 dpi page hashes are byte-identical to the input;
  2. determinism  — the mutation is applied to a copy, never to the measured original;
  3. consumers    — all six readers in the declared matrix run and are recorded (a reader that
                    throws is recorded as a failure, never dropped);
  4. conformance  — veraPDF 3b/ua1 gain no new failing rule, and the tagged text (mcid) still
                    contains the line.

Run: not directly — imported by `f2d_probe_a2.py`.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from decimal import Decimal

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts"), os.path.join(PROJ, "experiments", "f2c")]

import pikepdf  # noqa: E402

from f2c_common import (ANCHOR_FONT, PageFonts, choose_anchor_code,  # noqa: E402
                        clone_anchor_font, content_bytes, render_sha, write_content)

BLOCK = re.compile(rb"BT\b.*?\bET\b", re.S)


def glyphs_tolerant(pdf, block: bytes, fonts) -> list[dict]:
    """Every drawn glyph in one `BT..ET`, tolerant of TAGGED markup inside the block.

    `f2c_common.glyphs_in_block` REFUSES a block containing `BDC`/`EMC` — correct for F2C, whose
    subject was an untagged probe page, and wrong here: Chrome tags every span, so refusing markup
    would leave this probe with an empty map. The two therefore differ on purpose, and this one
    still refuses every operator it does not model rather than skipping it.
    """
    stream = pikepdf.Stream(pdf, block)
    out: list[dict] = []
    x = y = 0.0
    line_x = line_y = 0.0
    font = None
    size = 0.0
    for ins in pikepdf.parse_content_stream(stream):
        op = str(ins.operator)
        args = ins.operands
        if op in ("BT", "ET", "BDC", "BMC", "EMC"):
            continue
        if op == "Tf":
            font, size = str(args[0]), float(args[1])
        elif op == "Tr":
            render_mode = int(args[0])            # 3 = invisible; the probe still reads the glyphs
        elif op == "Tm":
            if tuple(float(args[i]) for i in range(4)) != (1.0, 0.0, 0.0, -1.0):
                raise RuntimeError(f"unexpected text matrix in block: {[float(a) for a in args[:4]]}")
            x, y = float(args[4]), float(args[5])
            line_x, line_y = x, y
        elif op == "Td":
            line_x += float(args[0])
            line_y += float(args[1])
            x, y = line_x, line_y
        elif op in ("Tj", "TJ"):
            if font is None:
                raise RuntimeError("a show operator before any Tf")
            w, dw = fonts.widths(font)
            umap = fonts.unicode(font)
            items = [args[0]] if op == "Tj" else list(args[0])
            for item in items:
                if isinstance(item, (int, float, Decimal)):
                    x -= float(item) * size / 1000.0
                    continue
                raw = bytes(item)
                if len(raw) % 2:
                    raise RuntimeError(f"odd-length Identity-H string: {len(raw)} bytes")
                for i in range(0, len(raw), 2):
                    code = int.from_bytes(raw[i:i + 2], "big")
                    out.append({"x": x, "y": y, "code": code, "font": font, "size": size,
                                "ch": umap.get(code, "")})
                    x += w.get(code, dw) * size / 1000.0
        else:
            raise RuntimeError(f"unhandled operator in block: {op!r}")
    return out


def block_text(glyphs: list[dict]) -> str:            # noqa: F811 — tolerant glyph shape
    return "".join(g["ch"] for g in glyphs)


class PageBlocks:
    """The page's BT..ET blocks with their glyphs and their byte span — the probe's map."""

    def __init__(self, pdf, page):
        self.pdf, self.page = pdf, page
        self.fonts = PageFonts(page)
        self.raw = content_bytes(page)
        self.rows: list[dict] = []
        for index, match in enumerate(BLOCK.finditer(self.raw)):
            try:
                glyphs = glyphs_tolerant(pdf, match.group(0), self.fonts)
            except Exception as exc:                      # an unmodelled block is not a target
                self.rows.append({"index": index, "match": match, "glyphs": [], "error": str(exc)[:120]})
                continue
            # EVERY match gets a row, even an empty one: the row index is the block's ordinal, and
            # `drop_actualtext` maps that ordinal onto the BT operator position. Dropping empty
            # rows here would silently shift every later ordinal by one.
            self.rows.append({"index": index, "match": match, "glyphs": glyphs, "error": None})

    def errors(self) -> list[dict]:
        """The blocks this probe could not model — counted, never silently dropped.

        They still occupy an ordinal (see the note in `__init__`), so a silent drop here would
        shift the `drop_actualtext` map; a silent *ignore* would hide a parser gap. Both are
        written into the probe's JSON by the caller.
        """
        return [{"index": row["index"], "error": row["error"]} for row in self.rows if row["error"]]

    def used_codes(self) -> dict[str, set[int]]:
        out: dict[str, set[int]] = {}
        for row in self.rows:
            for glyph in row["glyphs"]:
                out.setdefault(glyph["font"], set()).add(glyph["code"])
        return out

    def line_at(self, y: float, tolerance: float = 1.5) -> list[dict]:
        return [row for row in self.rows if row["glyphs"]
                and abs(min(g["y"] for g in row["glyphs"]) - y) <= tolerance]

    def nearest(self, x: float, y: float, tolerance: float = 6.0) -> dict | None:
        best, distance = None, None
        for row in self.line_at(y, tolerance):
            left = min(g["x"] for g in row["glyphs"])
            right = max(g["x"] for g in row["glyphs"])
            gap = 0.0 if left <= x <= right else min(abs(x - left), abs(x - right))
            if distance is None or gap < distance:
                best, distance = row, gap
        return best

    def find(self, needle: str) -> list[dict]:
        return [row for row in self.rows if row["glyphs"] and block_text(row["glyphs"]) == needle]


def anchor_block(size: float, x: float, y: float, code: int, tagged: bool = True,
                 bare: bool = False) -> bytes:
    """One text object that paints an invisible mark at (x, y).

    `bare` emits only `Tf/Tm/Tj`, for insertion INSIDE an existing `BT..ET` — a text object cannot
    be nested, and a separate block at the same baseline did not join the line in PDFKit or PDFium
    (measured: the mark arrived as a line of its own, so it could not affect that line's bidi).
    The host's own state is not restored because nothing follows the insertion point but `EMC`/`ET`.
    """
    body = (f"{ANCHOR_FONT} {size:g} Tf\n1 0 0 -1 {x:.4f} {y:.4f} Tm\n"
            f"<{code:04X}> Tj\n").encode("latin-1")
    if bare:
        return body
    body = b"BT\n" + body + b"ET\n"
    if not tagged:
        return body
    return b"/Span <<>> BDC\n" + body + b"EMC\n"


def add_marks(pdf_in: str, pdf_out: str, marks: list[tuple[float, float, float]],
              mark: str, inside: bool = True) -> dict:
    """Append one invisible mark per (x, y, size) to page 1. Returns the anchor's identity.

    `inside=True` (default) splices the mark into the host block that owns the nearest glyph, which
    is the only placement measured to land in the same line; `inside=False` appends a separate
    tagged text object at the end of the page, kept because its failure is itself the finding.

    The anchor font is cloned ONCE per file: all marks share one blank CID, so the file grows by one
    font object and one glyph per mark, never by a font per mark.
    """
    pdf = pikepdf.open(pdf_in)
    try:
        page = pdf.pages[0]
        blocks = PageBlocks(pdf, page)
        hosts = []
        for x, y, size in marks:
            host = blocks.nearest(x, y)
            if host is None:
                raise RuntimeError(f"no block near x={x} y={y}: the probe cannot anchor")
            hosts.append((host, x, y, size))
        source = hosts[0][0]["glyphs"][0]["font"]
        used = blocks.used_codes().get(source, set())
        code = choose_anchor_code(blocks.fonts.font(source), used)
        clone_anchor_font(pdf, page, source, code, used_codes=used, mark=mark)
        raw = blocks.raw
        if inside:
            # Splice from the end so earlier byte offsets stay valid.
            for host, x, y, size in sorted(hosts, key=lambda row: row[0]["match"].end(), reverse=True):
                end = host["match"].end()
                et = raw.rfind(b"ET", 0, end)
                if et < 0:
                    raise RuntimeError("the host block has no ET: refusing")
                raw = raw[:et] + anchor_block(size, x, y, code, bare=True) + raw[et:]
        else:
            if not raw.rstrip().endswith(b"ET"):
                raw = raw.rstrip() + b"\n"
            raw = raw.rstrip() + b"\n" + b"".join(anchor_block(size, x, y, code) for _h, x, y, size in hosts)
        write_content(page, raw)
        pdf.save(pdf_out, linearize=False)
    finally:
        pdf.close()
    return {"source_font": source, "cid": code, "mark": f"U+{ord(mark):04X}",
            "count": len(marks), "inside": inside}


def strip_actualtext(pdf_in: str, pdf_out: str, chars: str) -> dict:
    """Remove `/ActualText` from every span whose declared text is one of `chars`.

    The span itself stays (BDC/EMC balance and the tag are untouched): only the declaration that a
    reader is told to PREFER over the glyphs is removed, so a reader falls back to the font's
    ToUnicode — exactly the A/B this probe needs. Nothing is re-encoded, so pixels cannot move.
    """
    pdf = pikepdf.open(pdf_in)
    try:
        page = pdf.pages[0]
        instructions = list(pikepdf.parse_content_stream(page))
        changed = 0
        seen: list[str] = []
        rebuilt = []
        for ins in instructions:
            if str(ins.operator) == "BDC" and len(ins.operands) >= 2:
                props = ins.operands[-1]
                actual = None
                if isinstance(props, pikepdf.Dictionary) and "/ActualText" in props:
                    actual = str(props["/ActualText"])
                if actual is not None and actual in chars:
                    seen.append(actual)
                    props = pikepdf.Dictionary({k: v for k, v in props.items() if k != "/ActualText"})
                    ins = pikepdf.ContentStreamInstruction(
                        [ins.operands[0], props], pikepdf.Operator("BDC"))
                    changed += 1
            rebuilt.append(ins)
        if changed == 0:
            raise RuntimeError(f"no span declared any of {chars!r}: the probe would measure nothing")
        write_content(page, pikepdf.unparse_content_stream(rebuilt))
        pdf.save(pdf_out, linearize=False)
    finally:
        pdf.close()
    return {"spans_changed": changed, "declared": seen}


def drop_actualtext(pdf_in: str, pdf_out: str, needles: tuple[str, ...]) -> dict:
    """Remove the `/Span <</ActualText …>>` wrapper around blocks whose painted text is a needle.

    The glyphs and their `/ReversedChars` region stay exactly as Chrome wrote them; only the
    declaration that a reader is told to prefer is removed. Nothing is re-encoded, so the pixels
    cannot move — the gate confirms rather than assumes that.

    A block is located by its ordinal `BT`, which is the same ordinal the byte-level scan assigns,
    because every `BT` opens exactly one `BT..ET` and the regex is non-greedy.
    """
    pdf = pikepdf.open(pdf_in)
    try:
        page = pdf.pages[0]
        blocks = PageBlocks(pdf, page)
        ordinals = []
        for needle in needles:
            hit = blocks.find(needle)
            if len(hit) != 1:
                raise RuntimeError(f"{needle!r}: expected exactly one block, found {len(hit)}")
            ordinals.append(hit[0]["index"])

        instructions = list(pikepdf.parse_content_stream(page))
        bt_positions = [i for i, ins in enumerate(instructions) if str(ins.operator) == "BT"]
        if len(bt_positions) != len(blocks.rows):
            raise RuntimeError(f"{len(bt_positions)} BT operators vs {len(blocks.rows)} parsed blocks: "
                               f"the ordinal map would be a guess")

        drop: set[int] = set()
        for ordinal in ordinals:
            start = bt_positions[ordinal]
            end = start + 1
            while end < len(instructions) and str(instructions[end].operator) != "ET":
                end += 1
            if end >= len(instructions):
                raise RuntimeError("no ET closes the target block: refusing")
            before = start - 1
            if before < 0 or str(instructions[before].operator) != "BDC":
                raise RuntimeError("the instruction before the target block is not a BDC: refusing")
            props = instructions[before].operands[-1] if instructions[before].operands else None
            if props is None or "/ActualText" not in str(props):
                raise RuntimeError("the BDC before the target block carries no /ActualText: refusing")
            after = end + 1
            if after >= len(instructions) or str(instructions[after].operator) != "EMC":
                raise RuntimeError("no EMC follows the target block: refusing to unbalance the span")
            drop.update({before, after})

        kept = [ins for index, ins in enumerate(instructions) if index not in drop]
        write_content(page, pikepdf.unparse_content_stream(kept))
        pdf.save(pdf_out, linearize=False)
    finally:
        pdf.close()
    return {"removed": len(drop) // 2, "instructions_dropped": sorted(drop)}


def sha150(path: str) -> list[str]:
    return render_sha(path)


def pixel_gate(before: str, after: str) -> dict:
    a, b = sha150(before), sha150(after)
    return {"before": a, "after": b, "identical": a == b}


def readers_text(path: str) -> dict:
    from conformance.readers import load

    out: dict = {}
    for name in ("pdfium", "pdfkit", "poppler", "mupdf", "pdfminer", "pdfjs"):
        try:
            out[name] = {"ran": True, "text": load(name).text(path)}
        except Exception as exc:                            # noqa: BLE001
            out[name] = {"ran": False, "why": f"{type(exc).__name__}: {exc}"[:200]}
    return out


def mcid_contains(path: str, needle: str) -> dict:
    """Is the line still inside a tagged content item, and does it still read?"""
    from conformance.checks import mcid_text

    scan = mcid_text.scan(path)
    joined = "\n".join(scan.get("text", {}).values())
    return {"needle": needle, "in_tagged_text": needle in joined,
            "stats": {k: v for k, v in scan.items() if k != "text"}}


def verapdf_rules(path: str, flavours: tuple[str, ...] = ("3b", "ua1")) -> dict:
    """The failing-rule SET per flavour, read with the repository's one veraPDF reader.

    `scripts/verapdf_gate.py` is baseline-relative, and the baseline names the production artifact:
    measured here, it reports «0 failing rules (baseline 1) · DEAD» for the UNMUTATED scratch builds
    too, so its exit code cannot distinguish "the mutation regressed" from "the baseline is stale".
    Comparing rule SETS before and after the mutation answers the question the gate cannot.
    """
    sys.path.insert(0, os.path.join(PROJ, "scripts"))
    from verapdf_json import guard, failing_rules

    out: dict = {}
    for flavour in flavours:
        try:
            out[flavour] = sorted(failing_rules(path, flavour))
        except SystemExit as exc:                        # the reader refuses rather than returns {}
            out[flavour] = [f"REFUSED: {exc}"]
    return out


def line_of(blocks: PageBlocks, y: float) -> str:
    """The painted text of one line, left to right, blocks joined by their own order."""
    rows = sorted(blocks.line_at(y), key=lambda row: min(g["x"] for g in row["glyphs"]))
    return "".join(block_text(row["glyphs"]) for row in rows)
