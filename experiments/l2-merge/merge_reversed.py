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
import sys

import pikepdf

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

WS = b"\x00\t\n\x0c\r "
DELIM = b"()<>[]{}/%"
SAFE_BETWEEN = {b"Tf", b"Tm", b"Td", b"TD", b"T*", b"Tr", b"Tc", b"Tw", b"Tz", b"TL", b"Ts"}
NON_OPERATORS = {b"true", b"false", b"null"}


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
            word = data[i:j]
            i = j
            if word == b"BI":
                raise ValueError("inline image (BI) — this experiment does not tokenize binary streams")
            kind = "op" if (word.isalpha() or word in (b"'", b'"', b"*")) and word not in NON_OPERATORS else "num"
            yield Token(kind, word, start, i)


class Region:
    __slots__ = ("open_start", "open_end", "close_start", "close_end", "depth", "mcid", "y", "show_chars", "font")

    def __init__(self):
        self.open_start = self.open_end = self.close_start = self.close_end = -1
        self.depth = 0
        self.mcid = None
        self.y = None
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
    text_show_depth = None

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
                                    mcid = int(float(operands[k + 1].value))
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
            if cur is not None and op in SAFE_BETWEEN and len(mc_stack) == cur.depth:
                # text-state operator inside the region
                pass
            if op == b"Tm" and len(operands) >= 6:
                try:
                    vals = [float(x.value) for x in operands[-6:]]
                    tm = tuple(vals)
                except ValueError:
                    pass
                if cur is not None and cur.y is None:
                    cur.y = tm[5]
            elif op in (b"Td", b"TD") and len(operands) >= 2:
                try:
                    tx, ty = float(operands[-2].value), float(operands[-1].value)
                    a, b, c, d, e, f = tm
                    tm = (a, b, c, d, e + tx * a + ty * c, f + tx * b + ty * d)
                except ValueError:
                    pass
            elif op == b"T*":
                a, b, c, d, e, f = tm
                tm = (a, b, c, d, e - tl * c, f - tl * d)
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
        if r.mcid is None or r.y is None:
            continue
        if groups and groups[-1][-1].mcid == r.mcid:
            prev = groups[-1][-1]
            between = data[prev.close_end:r.open_start]
            other = [op for op in ops_since_close_between(data, prev.close_end, r.open_start) if op not in SAFE_BETWEEN]
            if not other and abs((r.y or 0) - (prev.y or 0)) <= 1e-3:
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
    """Decode the group's glyphs and reverse the concatenation — what the candidate expects Acrobat to read."""
    out = []
    for r in group:
        seg = data[r.open_end:r.close_start]
        operands = []
        font = None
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
                        out.append(m.get(cid, "\ufffd"))
                operands = []
            else:
                operands.append(tok)
    return "".join(reversed(out))


def map_page_fonts(page):
    """{/Fname: {cid: str}} from each font's own /ToUnicode (alias CIDs differ per font)."""
    fonts = pikepdf.Page(page).resources.get("/Font", {}) if pikepdf.Page(page).resources else {}
    out = {}
    for name, f in fonts.items():
        if "/ToUnicode" in f:
            try:
                from conformance.cmap import parse_tu
                out[str(name)] = parse_tu(f["/ToUnicode"].read_bytes().decode("latin-1"))
            except Exception:
                out[str(name)] = {}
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf", nargs="?")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--verify", nargs=2, metavar=("BASE", "CAND"),
                    help="prove CAND's page streams are BASE's streams with exactly the planned marker bytes removed")
    ap.add_argument("--pages", help="comma-separated 1-based pages to process (default: all)")
    args = ap.parse_args()
    pages = ({int(x) for x in args.pages.split(",")} if args.pages else None)

    if args.verify:
        base = pikepdf.open(args.verify[0])
        cand = pikepdf.open(args.verify[1])
        if len(base.pages) != len(cand.pages):
            raise SystemExit(f"page count differs: {len(base.pages)} vs {len(cand.pages)}")
        bad = 0
        for pno, (pb, pc) in enumerate(zip(base.pages, cand.pages), 1):
            data = page_data(pb)
            _regions, groups = analyse(data)
            cuts = []
            for g in groups:
                for r in g[1:]:
                    cuts.append((r.open_start, r.open_end))
                for r in g[:-1]:
                    cuts.append((r.close_start, r.close_end))
            cuts.sort()
            expected, pos = [], 0
            for s, e in cuts:
                expected.append(data[pos:s])
                pos = e
            expected.append(data[pos:])
            expected = b"".join(expected)
            got = page_data(pc)
            if got != expected:
                bad += 1
                print(f"page {pno}: DIFFERS ({len(got)} vs {len(expected)} bytes)")
        print(f"VERIFY {'FAILED' if bad else 'PASSED'} — {len(base.pages)} page(s), {bad} differing")
        return 1 if bad else 0
    if not args.pdf:
        raise SystemExit("give a PDF (or --verify BASE CAND)")

    pdf = pikepdf.open(args.pdf)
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
                txt = logical_text(data, g, tu)
                print(f"  MCID {g[0].mcid} y={g[0].y} n={len(g)} chars={sum(r.show_chars for r in g)} "
                      f"font={[r.font for r in g]} -> {txt[:70]!r}")
    print(f"TOTAL {total_groups} group(s), {total_regions} region(s)")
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
