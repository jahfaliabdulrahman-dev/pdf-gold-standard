"""Merge adjacent `/ReversedChars` runs on one baseline inside one MCID (L-2, P-1).

The rule is the measured experiment's rule, not a second one: a run is mergeable only when
it names an MCID, all its text-positioning operators land on one y, and every operator
between it and the next `/ReversedChars` run is in SAFE_BETWEEN (no Tj, no q/Q, no nested
marked content).  Only `EMC` and `/ReversedChars BMC` boundaries are removed; every show
string and every positioning operator stays byte-identical.

`postprocess.merge_reversed_regions()` calls `merge_page()` once per page, after every
content rewriter and before `pdf.save()`.  `experiments/l2-merge/merge_reversed.py` remains
the external counter-check: `--verify` proves the marker-only edit, and `--report` must say
zero groups on the writer's output.
"""
from __future__ import annotations

import re

WS = b"\x00\t\n\x0c\r "
DELIM = b"()<>[]{}/%"
SAFE_BETWEEN = {b"Tf", b"Tm", b"Td", b"TD", b"T*", b"Tr", b"Tc", b"Tw", b"Tz", b"TL", b"Ts"}
NON_OPERATORS = {b"true", b"false", b"null"}
NUMBER = re.compile(rb"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


class Token:
    __slots__ = ("kind", "value", "start", "end")

    def __init__(self, kind, value, start, end):
        self.kind, self.value, self.start, self.end = kind, value, start, end


def tokenize(data: bytes):
    """Yield the PDF content-stream subset used by the writer. Raises on an inline image."""
    i, n = 0, len(data)
    while i < n:
        c = data[i]
        if c in WS:
            i += 1
            continue
        if c == ord("%"):
            j = data.find(b"\n", i)
            i = n if j < 0 else j + 1
            continue
        start = i
        if c == ord("/"):
            i += 1
            j = i
            while j < n and data[j] not in WS and data[j] not in DELIM:
                j += 1
            raw = data[i:j]
            out, k = bytearray(), 0
            while k < len(raw):
                if raw[k:k + 1] == b"#" and k + 2 <= len(raw):
                    try:
                        out.append(int(raw[k + 1:k + 3], 16))
                        k += 3
                        continue
                    except ValueError:
                        pass
                out += raw[k:k + 1]
                k += 1
            i = j
            yield Token("name", bytes(out), start, i)
        elif c == ord("("):
            depth, i = 1, i + 1
            while i < n and depth:
                ch = data[i]
                if ch == ord("\\"):
                    i += 2
                    continue
                if ch == ord("("):
                    depth += 1
                elif ch == ord(")"):
                    depth -= 1
                i += 1
            yield Token("string", data[start + 1:i - 1], start, i)
        elif c == ord("<") and data[i:i + 2] == b"<<":
            i += 2
            yield Token("dict_start", b"<<", start, i)
        elif c == ord(">") and data[i:i + 2] == b">>":
            i += 2
            yield Token("dict_end", b">>", start, i)
        elif c == ord("<"):
            j = data.find(b">", i + 1)
            if j < 0:
                raise ValueError("unterminated hex string")
            i = j + 1
            yield Token("hex", data[start + 1:i - 1], start, i)
        elif c in b"[]{}":
            i += 1
            yield Token("delim", bytes([c]), start, i)
        else:
            j = i
            while j < n and data[j] not in WS and data[j] not in DELIM:
                j += 1
            if j == i:
                raise ValueError(f"unexpected delimiter {data[i:i + 1]!r} at offset {i}")
            word = data[i:j]
            i = j
            if word == b"BI":
                raise ValueError("inline image (BI) — the writer does not tokenize binary streams")
            kind = "num" if NUMBER.match(word) or word in NON_OPERATORS else "op"
            yield Token(kind, word, start, i)


class Region:
    __slots__ = ("open_start", "open_end", "close_start", "close_end", "depth", "mcid", "y", "ys")

    def __init__(self):
        self.open_start = self.open_end = self.close_start = self.close_end = -1
        self.depth = 0
        self.mcid = None
        self.y = None
        self.ys = set()


def can_merge(prev: Region, nxt: Region, between_ops) -> bool:
    """The whole rule in one place: same MCID, one baseline each, same y, SAFE_BETWEEN only.

    Kept separate from `analyse()` so each condition can be exercised without fabricating a
    PDF page, and so deleting one condition breaks a test by name rather than passing silently.
    """
    if prev.mcid is None or nxt.mcid != prev.mcid:
        return False
    if prev.y is None or nxt.y is None:
        return False
    if len(prev.ys) != 1 or len(nxt.ys) != 1:
        return False
    if abs(nxt.y - prev.y) > 1e-3:
        return False
    return not any(op not in SAFE_BETWEEN for op in between_ops)


def analyse(data: bytes):
    """Return (regions, groups); groups are 2+ regions the rule would merge."""
    regions: list[Region] = []
    mc_stack: list[dict] = []
    cur: Region | None = None
    operands: list[Token] = []
    tm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    tl = 0.0

    for tok in tokenize(data):
        if tok.kind == "op":
            op = tok.value
            if op in (b"BMC", b"BDC"):
                tag = operands[0].value if operands and operands[0].kind == "name" else b""
                mcid = None
                if op == b"BDC":
                    for k, t in enumerate(operands):
                        if t.kind == "name" and t.value == b"MCID":
                            if k + 1 < len(operands) and operands[k + 1].kind == "num":
                                try:
                                    mcid = int(operands[k + 1].value)
                                except ValueError:
                                    mcid = None
                            break
                mc_stack.append({"tag": tag, "mcid": mcid})
                if tag == b"ReversedChars" and op == b"BMC" and cur is None:
                    cur = Region()
                    cur.open_start = operands[0].start if operands and operands[0].kind == "name" else tok.start
                    cur.open_end = tok.end
                    cur.depth = len(mc_stack)
                    cur.mcid = next((e["mcid"] for e in reversed(mc_stack) if e["mcid"] is not None), None)
                operands = []
                continue
            if op == b"EMC":
                if cur is not None and len(mc_stack) == cur.depth:
                    cur.close_start, cur.close_end = tok.start, tok.end
                    regions.append(cur)
                    cur = None
                if mc_stack:
                    mc_stack.pop()
                operands = []
                continue
            if op == b"Tm":
                if len(operands) != 6:
                    raise ValueError(f"malformed Tm at offset {tok.start}: expected 6 operands")
                try:
                    vals = [float(x.value) for x in operands]
                except ValueError as exc:
                    raise ValueError(f"malformed Tm at offset {tok.start}") from exc
                tm = tuple(vals)
                if cur is not None:
                    cur.ys.add(tm[5])
                    if cur.y is None:
                        cur.y = tm[5]
            elif op in (b"Td", b"TD"):
                if len(operands) != 2:
                    raise ValueError(f"malformed {op.decode()} at offset {tok.start}: expected 2 operands")
                try:
                    tx, ty = float(operands[0].value), float(operands[1].value)
                except ValueError as exc:
                    raise ValueError(f"malformed {op.decode()} at offset {tok.start}") from exc
                a, b, c, d, e, f = tm
                tm = (a, b, c, d, e + tx * a + ty * c, f + tx * b + ty * d)
                if op == b"TD":
                    tl = -ty
                if cur is not None:
                    cur.ys.add(tm[5])
                    if cur.y is None:
                        cur.y = tm[5]
            elif op == b"T*":
                a, b, c, d, e, f = tm
                tm = (a, b, c, d, e - tl * c, f - tl * d)
                if cur is not None:
                    cur.ys.add(tm[5])
                    if cur.y is None:
                        cur.y = tm[5]
            elif op == b"TL" and operands:
                try:
                    tl = float(operands[-1].value)
                except ValueError:
                    pass
            operands = []
        else:
            operands.append(tok)

    groups: list[list[Region]] = []
    for r in regions:
        if r.mcid is None or r.y is None or len(r.ys) != 1:
            continue
        if groups:
            prev = groups[-1][-1]
            between = ops_since_close_between(data, prev.close_end, r.open_start)
            if can_merge(prev, r, between):
                groups[-1].append(r)
                continue
        groups.append([r])
    return regions, [g for g in groups if len(g) > 1]


def ops_since_close_between(data: bytes, start: int, end: int):
    for tok in tokenize(data[start:end]):
        if tok.kind == "op":
            yield tok.value


def _assert_marker_span(data: bytes, start: int, end: int, expected: list[bytes]) -> None:
    """The cut must cover exactly a marker token, not a byte range that merely ends near it."""
    values = [tok.value for tok in tokenize(data[start:end])]
    if values != expected:
        raise ValueError(f"marker span {start}:{end} tokenizes to {values!r}, expected {expected!r}")


def merge_page(data: bytes) -> tuple[bytes, int]:
    """Remove the boundary markers of every merge group; return (bytes, boundaries removed).

    A page whose stream carries an inline image is left untouched by name: the tokenizer refuses
    binary streams, and the writer's documents carry images as XObjects. The skip is declared in
    CONTRACT R8 rather than guessed at inside a half-parsed stream.
    """
    try:
        _regions, groups = analyse(data)
    except ValueError as exc:
        if "inline image" in str(exc):
            return data, 0
        raise
    spans: list[tuple[int, int, list[bytes]]] = []
    for group in groups:
        for prev, nxt in zip(group, group[1:]):
            spans.append((prev.close_start, prev.close_end, [b"EMC"]))
            spans.append((nxt.open_start, nxt.open_end, [b"ReversedChars", b"BMC"]))
    if not spans:
        return data, 0
    for start, end, expected in spans:
        _assert_marker_span(data, start, end, expected)
    out = bytearray(data)
    for start, end, _expected in sorted(spans, reverse=True):
        out[start:end] = b""
    return bytes(out), len(spans) // 2
