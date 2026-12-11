#!/usr/bin/env python3
"""L-2 experiment: merge adjacent `/ReversedChars` marked-content runs on one line.

The candidate reviewed by Claude (2026-12-12): inside ONE tagged MCID, on ONE visual line
(same baseline y), if consecutive `/ReversedChars` regions have no non-reversed content
between them, drop the boundary markers so the whole line is one sequence.  Only the
`/ReversedChars BMC` (two tokens) and the closing `EMC` (one token) are removed; every
positioning/painting operator and every byte of text is untouched.

    python experiments/l2-merge/merge_reversed.py --report guide-v2-ar.pdf
    python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf -o guide.merged.pdf

`--report` writes nothing; it prints every merge group with its MCID, baseline, size and
the logical text the group would produce, so the rule's reach is visible before it is
applied.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import pikepdf

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

WS = b"\x00\t\n\x0c\r "
DELIM = b"()<>[]{}/%"
SAFE_BETWEEN = {b"Tf", b"Tm", b"Td", b"TD", b"T*", b"Tr", b"Tc", b"Tw", b"Tz", b"TL", b"Ts"}
NON_OPERATORS = {b"true", b"false", b"null"}
NUMBER = re.compile(rb"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


class Token:
    __slots__ = ("kind", "value", "start", "end")

    def __init__(self, kind, value, start, end):
        self.kind, self.value, self.start, self.end = kind, value, start, end

    def __repr__(self):
        return f"{self.kind}:{self.value!r}@{self.start}"


def tokenize(data: bytes):
    """Yield Token for the PDF content-stream subset.  Raises on an inline image."""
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
            # PDF name escapes `#xx` — only needed for /MCID and /ReversedChars
            out, k = bytearray(), 0
            while k < len(raw):
                if raw[k:k + 1] == b"#" and k + 2 < len(raw):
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
                raise ValueError("inline image (BI) — this experiment does not tokenize binary streams")
            kind = "num" if NUMBER.match(word) or word in NON_OPERATORS else "op"
            yield Token(kind, word, start, i)


class Region:
    __slots__ = ("open_start", "open_end", "close_start", "close_end", "depth", "mcid", "y", "ys", "show_chars", "font")

    def __init__(self):
        self.open_start = self.open_end = self.close_start = self.close_end = -1
        self.depth = 0
        self.mcid = None
        self.y = None
        self.ys = set()
        self.show_chars = 0
        self.font = None

    def __repr__(self):
        return f"Region(mcid={self.mcid}, y={self.y}, chars={self.show_chars}, font={self.font})"


def analyse(data: bytes):
    """Return (regions, groups) for one content stream.

    groups: list of lists of Region — each list is 2+ regions the candidate would merge.
    """
    regions: list[Region] = []
    mc_stack: list[dict] = []
    cur: Region | None = None
    operands: list[Token] = []
    tm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    tl = 0.0
    font = None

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
                    cur.y = None
                    cur.font = font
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
            elif op == b"Tf" and len(operands) >= 2:
                font = operands[-2].value if operands[-2].kind == "name" else font
                if cur is not None:
                    cur.font = font
            elif op == b"Tj" and operands and cur is not None:
                cur.show_chars += len(operands[-1].value) // 4 if operands[-1].kind == "hex" else len(operands[-1].value)
            elif op == b"TJ" and cur is not None:
                for t in operands:
                    if t.kind == "hex":
                        cur.show_chars += len(t.value) // 4
                    elif t.kind == "string":
                        cur.show_chars += len(t.value)
            operands = []
        else:
            operands.append(tok)

    # group consecutive regions that the rule lets merge
    groups: list[list[Region]] = []
    for r in regions:
        if r.mcid is None or r.y is None or len(r.ys) != 1:
            continue
        if groups and groups[-1][-1].mcid == r.mcid:
            prev = groups[-1][-1]
            other = [op for op in ops_since_close_between(data, prev.close_end, r.open_start) if op not in SAFE_BETWEEN]
            if not other and len(prev.ys) == 1 and abs((r.y or 0) - (prev.y or 0)) <= 1e-3:
                groups[-1].append(r)
                continue
        groups.append([r])
    return regions, [g for g in groups if len(g) > 1]


def ops_since_close_between(data: bytes, start: int, end: int):
    """Operators in the byte gap between two regions (comments/whitespace ignored)."""
    for tok in tokenize(data[start:end]):
        if tok.kind == "op":
            yield tok.value


def logical_text(data: bytes, group: list[Region], fonts):
    """Preview the candidate's hypothesis: reverse the whole concatenation.

    This is what we expect Acrobat to read after the merge, NOT the ISO reading (characters reversed
    within each show string, strings in natural order).  Unmapped CIDs print as `<font:0xCID>` and are
    counted, never silently replaced.
    """
    out = []
    unmapped = 0
    for r in group:
        seg = data[r.open_end:r.close_start]
        operands = []
        font = "/" + r.font.decode("latin-1") if r.font else None
        for tok in tokenize(seg):
            if tok.kind == "op":
                if tok.value == b"Tf" and len(operands) >= 2 and operands[-2].kind == "name":
                    font = "/" + operands[-2].value.decode("latin-1")
                elif tok.value == b"Tj" and operands and operands[-1].kind == "hex":
                    m = fonts.get(font or "", {})
                    h = operands[-1].value.decode("latin-1")
                    for k in range(0, len(h), 4):
                        try:
                            cid = int(h[k:k + 4], 16)
                        except ValueError:
                            continue
                        ch = m.get(cid)
                        if ch is None:
                            unmapped += 1
                            ch = f"<{font or '?'}:0x{cid:04X}>"
                        out.append(ch)
                operands = []
            else:
                operands.append(tok)
    return "".join(reversed(out)), unmapped


def map_page_fonts(page):
    """{/Fname: {cid: str}} from each font's own /ToUnicode (alias CIDs differ per font)."""
    from conformance.cmap import parse_tu
    fonts = pikepdf.Page(page).resources.get("/Font", {}) if pikepdf.Page(page).resources else {}
    out = {}
    for name, f in fonts.items():
        if "/ToUnicode" in f:
            try:
                out[str(name)] = parse_tu(f["/ToUnicode"].read_bytes().decode("latin-1"))
            except Exception as exc:
                raise SystemExit(f"{name}: ToUnicode parse failed: {type(exc).__name__}: {exc}")
    return out


def page_data(page):
    c = page.obj.get("/Contents")
    if c is None:
        return b""
    if isinstance(c, pikepdf.Array):
        return b"".join(s.read_bytes() + b"\n" for s in c)
    return c.read_bytes()


def token_pairs(data: bytes):
    return [(t.kind, t.value) for t in tokenize(data)]


def check_cuts(data: bytes, cuts: list[tuple[int, int]]):
    """Every cut must be whole tokens: `/ReversedChars BMC` or a lone `EMC`."""
    toks = list(tokenize(data))
    for s, e in cuts:
        inside = [t for t in toks if t.start >= s and t.end <= e]
        if not inside or inside[0].start != s or inside[-1].end != e:
            raise SystemExit(f"cut {s}:{e} does not align with token boundaries")
        if len(inside) == 2 and inside[0].kind == "name" and inside[0].value == b"ReversedChars" \
                and inside[1].kind == "op" and inside[1].value == b"BMC":
            continue
        if len(inside) == 1 and inside[0].kind == "op" and inside[0].value == b"EMC":
            continue
        raise SystemExit(f"cut {s}:{e} removes unexpected tokens {inside}")


def marker_only_spans(base: list, cand: list):
    """Return (spans, boundaries, why): CAND is BASE with only `/ReversedChars BMC` / `EMC` tokens removed.

    `spans` are the removed byte ranges (one `EMC` or one `/ReversedChars BMC` pair each);
    `boundaries` counts the `/ReversedChars BMC` opens (one per merged boundary).
    Independent of `analyse`: it aligns the two token streams and accepts a mismatch only when the
    BASE token is exactly a removable marker.  The spans are then cut out of BASE's own bytes and
    compared byte-for-byte with CAND, so the proof does not reuse the planner.
    """
    spans: list[tuple[int, int]] = []
    boundaries = 0
    i = j = 0

    def marker_at(tokens, idx):
        t = tokens[idx]
        if t.kind == "op" and t.value == b"EMC":
            return 1
        if t.kind == "name" and t.value == b"ReversedChars" and idx + 1 < len(tokens) \
                and tokens[idx + 1].kind == "op" and tokens[idx + 1].value == b"BMC":
            return 2
        return 0

    while i < len(base) and j < len(cand):
        b, c = base[i], cand[j]
        if (b.kind, b.value) == (c.kind, c.value):
            i += 1
            j += 1
            continue
        n = marker_at(base, i)
        if not n:
            return None, 0, f"base token {b!r} has no candidate match"
        spans.append((b.start, base[i + n - 1].end))
        boundaries += n == 2
        i += n
    while i < len(base):
        n = marker_at(base, i)
        if not n:
            return None, 0, f"unmatched base token {base[i]!r}"
        spans.append((base[i].start, base[i + n - 1].end))
        boundaries += n == 2
        i += n
    if j != len(cand):
        return None, 0, f"candidate has {len(cand) - j} extra token(s)"
    return spans, boundaries, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--verify", nargs=2, metavar=("BASE", "CAND"),
                    help="prove CAND's page streams are BASE's streams with exactly marker edits removed")
    ap.add_argument("--expect", type=int,
                    help="require exactly N merge groups (or N removed marker pairs with --verify)")
    ap.add_argument("--pages", help="comma-separated 1-based pages to process (default: all)")
    args = ap.parse_args()
    pages = ({int(x) for x in args.pages.split(",")} if args.pages else None)

    if args.verify:
        base = pikepdf.open(args.verify[0])
        cand = pikepdf.open(args.verify[1])
        if len(base.pages) != len(cand.pages):
            raise SystemExit(f"page count differs: {len(base.pages)} vs {len(cand.pages)}")
        if pages is not None and (not pages or min(pages) < 1 or max(pages) > len(base.pages)):
            raise SystemExit(f"--pages out of range 1..{len(base.pages)}: {sorted(pages)}")
        bad = 0
        total_removed = 0
        total_boundaries = 0
        checked = 0
        for pno, (pb, pc) in enumerate(zip(base.pages, cand.pages), 1):
            if pages is not None and pno not in pages:
                continue
            checked += 1
            data, got = page_data(pb), page_data(pc)
            spans, boundaries, why = marker_only_spans(list(tokenize(data)), list(tokenize(got)))
            if spans is None:
                bad += 1
                print(f"page {pno}: DIFFERS — {why}")
                continue
            expected, pos = [], 0
            for s, e in spans:
                expected.append(data[pos:s])
                pos = e
            expected.append(data[pos:])
            expected = b"".join(expected)
            if got != expected:
                bad += 1
                print(f"page {pno}: DIFFERS ({len(got)} vs {len(expected)} bytes)")
            total_removed += len(spans)
            total_boundaries += boundaries
        if args.expect is not None and total_boundaries != args.expect:
            print(f"VERIFY FAILED — removed {total_boundaries} boundary pair(s), expected {args.expect}")
            return 1
        if args.expect is None and total_boundaries == 0:
            print("VERIFY FAILED — no boundary pair was removed (not a vacuous pass)")
            return 1
        print(f"VERIFY {'FAILED' if bad else 'PASSED'} — {checked} page(s), {bad} differing, "
              f"{total_boundaries} boundary pair(s) / {total_removed} marker edit(s) removed")
        return 1 if bad else 0
    if not args.pdf:
        raise SystemExit("give a PDF (or --verify BASE CAND)")

    pdf = pikepdf.open(args.pdf)
    if pages is not None and (not pages or min(pages) < 1 or max(pages) > len(pdf.pages)):
        raise SystemExit(f"--pages out of range 1..{len(pdf.pages)}: {sorted(pages)}")
    if args.out and os.path.abspath(args.out) == os.path.abspath(args.pdf):
        raise SystemExit("--out must differ from the input")
    total_groups = total_regions = 0
    for pno, page in enumerate(pdf.pages, 1):
        if pages and pno not in pages:
            continue
        data = page_data(page)
        regions, groups = analyse(data)
        tu = map_page_fonts(page)
        if groups:
            print(f"page {pno}: {len(regions)} regions · {len(groups)} merge group(s)")
            for g in groups:
                total_groups += 1
                total_regions += len(g)
                txt, unmapped = logical_text(data, g, tu)
                print(f"  MCID {g[0].mcid} y={g[0].y} n={len(g)} chars={sum(r.show_chars for r in g)} "
                      f"font={[r.font for r in g]} unmapped={unmapped} -> {txt[:70]!r}")
    print(f"TOTAL {total_groups} group(s), {total_regions} region(s)")
    if args.expect is not None and total_groups != args.expect:
        print(f"EXPECTED {args.expect} group(s), found {total_groups}", file=sys.stderr)
        return 1
    if args.report:
        return 0
    if not args.out:
        print("no --out: report only", file=sys.stderr)
        return 1
    # apply marker deletions
    for pno, page in enumerate(pdf.pages, 1):
        if pages and pno not in pages:
            continue
        data = page_data(page)
        _regions, groups = analyse(data)
        cuts: list[tuple[int, int]] = []
        for g in groups:
            for r in g[1:]:
                cuts.append((r.open_start, r.open_end))       # /ReversedChars BMC
            for r in g[:-1]:
                cuts.append((r.close_start, r.close_end))     # EMC
        if not cuts:
            continue
        # remove the longest first, and refuse overlapping cuts
        cuts.sort(reverse=True)
        last = None
        for s, e in cuts:
            if last is not None and e > last:
                raise SystemExit(f"page {pno}: overlapping cuts {s}:{e} vs {last}")
            last = s
        check_cuts(data, cuts)
        out = bytearray(data)
        for s, e in cuts:
            del out[s:e]
        new = bytes(out)
        kept = [(t.kind, t.value) for t in tokenize(data)
                if not any(s <= t.start and t.end <= e for s, e in cuts)]
        if token_pairs(new) != kept:
            raise SystemExit(f"page {pno}: the edit changed a non-marker token")
        c = page.obj.get("/Contents")
        if c is None:
            raise SystemExit(f"page {pno}: no content stream")
        if isinstance(c, pikepdf.Array):
            if len(c) != 1:
                raise SystemExit(f"page {pno}: content is an array of {len(c)} streams; this experiment writes one")
            c[0].write(new)
        else:
            c.write(new)
    pdf.save(args.out, linearize=False)
    print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
