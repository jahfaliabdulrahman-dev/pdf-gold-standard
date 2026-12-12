#!/usr/bin/env python3
"""Invisible, valid separator after every tagged table cell (P2-1 experiment).

A separator is a real text object, never a ``Tj`` outside ``BT``/``ET``:
``q BT /F 1 Tf 3 Tr 1 0 0 1 x y Tm <code> Tj ET Q`` (ISO 32000-1 §9.4.1).
Cells are keyed by ``(page, mcid)``; the target is the cell's last drawn MCID;
the matrix is the cell's logical end (left of the bottom line, one gap away).
Cells under a structure ``/Span /ActualText`` get a new MCID whose Span is a
sibling of the ActualText Span under the TD; the ActualText override itself is
untouched, so ``actualtext-exact`` still holds. The denominator printed is the
real TH/TD count, not the number of cells this tool happened to touch.

Usage:
    python experiments/table-separator/add_separator.py in.pdf out.pdf --sep comma
    python experiments/table-separator/add_separator.py in.pdf out.pdf --sep semicolon
"""
import argparse
import re
import sys
import unicodedata
from pathlib import Path

import pikepdf
import pymupdf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from fix_text_layer import FontState  # noqa: E402
import page_text  # noqa: E402

SEPARATORS = {"comma": "،", "semicolon": "؛"}
BIDI = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c]")
GAP = 4.0  # page points between the last cell glyph and the separator


def make(ops, op):
    return pikepdf.ContentStreamInstruction(ops, pikepdf.Operator(op))


# --- affine matrices, PDF convention [a b c d e f] -------------------------
def mat_mul(a, b):
    return (
        a[0] * b[0] + a[2] * b[1],
        a[1] * b[0] + a[3] * b[1],
        a[0] * b[2] + a[2] * b[3],
        a[1] * b[2] + a[3] * b[3],
        a[0] * b[4] + a[2] * b[5] + a[4],
        a[1] * b[4] + a[3] * b[5] + a[5],
    )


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
    """({page: {cell_key: {mcids, actual}}}, denominator)."""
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
            return str(name), code, rev.get(" ")
    raise SystemExit(f"no Type0 font maps U+{ord(sep):04X} on this page")


# --- page text geometry ----------------------------------------------------
def norm(s):
    return unicodedata.normalize("NFC", BIDI.sub("", s))


def trace_spans(page):
    out = []
    for s in page.get_texttrace():
        text = norm("".join(chr(c[0]) for c in s["chars"]))
        if text.strip():
            out.append((text, s["bbox"]))
    return out


def cell_bbox(page, text, spans, origin=None):
    """(left, right, bottom) of one cell's last line, MuPDF page coordinates."""
    tokens = [norm(t) for t in re.findall(r"\S+", text) if norm(t)]
    if not tokens:
        return None
    hits = []
    for token in tokens:
        found = [bbox for s, bbox in spans if s == token]
        if not found:
            found = [bbox for s, bbox in spans if token in s]
        if not found:
            for rect in page.search_for(token):
                found.append((rect.x0, rect.y0, rect.x1, rect.y1))
        if not found:
            for rect in page.search_for(token[::-1]):
                found.append((rect.x0, rect.y0, rect.x1, rect.y1))
        if not found:
            # One cell token can be split into trace spans (`٪` + `٥٩`).
            for s, bbox in spans:
                if s and all(ch in token for ch in s):
                    found.append(bbox)
        hits.extend(found)
    if not hits:
        return None
    # The target MCID's origin names the row; the x window keeps a repeated
    # word in the adjacent cell from widening this cell's bbox.
    if origin is not None:
        oy = page.rect.height - float(origin[1])
        ox = float(origin[0])
        near = [b for b in hits
                if abs((b[1] + b[3]) / 2 - oy) <= 12
                and abs((b[0] + b[2]) / 2 - ox) <= 60]
        if near:
            hits = near
    groups = {}
    for x0, y0, x1, y1 in hits:
        groups.setdefault(round(y1, 0), []).append((x0, y0, x1, y1))
    line = groups[max(groups)]
    return min(b[0] for b in line), max(b[2] for b in line), max(b[3] for b in line)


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
        elif op in ("Tj", "TJ", "'", '"'):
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


def separator_object(font, code_bytes, space_bytes=None):
    body = []
    if space_bytes:
        body.append(make([pikepdf.String(space_bytes)], "Tj"))
    body.append(make([pikepdf.String(code_bytes)], "Tj"))
    if space_bytes:
        body.append(make([pikepdf.String(space_bytes)], "Tj"))
    return [
        make([], "q"),
        make([], "BT"),
        make([font, 1], "Tf"),
        make([3], "Tr"),
        make([1, 0, 0, 1, 0, 0], "Tm"),
        make([pikepdf.Name("/ReversedChars")], "BMC"),
        *body,
        make([], "EMC"),
        make([], "ET"),
        make([], "Q"),
    ]


def insert(pdf, doc, texts, cells, denominator, sep, origins):
    touched = skipped = 0
    for pno, numbered in cells.items():
        page = pdf.pages[pno]
        mu = doc[pno]
        spans = trace_spans(mu)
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
        name, code, space_code = font_for(page, sep)
        font = pikepdf.Name(name)
        code_bytes = int(code).to_bytes(2, "big")
        space_bytes = None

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
            if op in ("Tj", "TJ", "'", '"'):
                show += 1
            if op == "q":
                gs.append(ctm)
                out.append(ins)
            elif op == "Q":
                if gs:
                    ctm = gs.pop()
                out.append(ins)
            elif op == "cm" and len(ops) == 6:
                ctm = mat_mul(ctm, tuple(float(v) for v in ops))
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
                    cell = numbered[target[closed]]
                    cell_text = " ".join(texts.get(pno, {}).get(m, "") for m in cell["mcids"])
                    bbox = cell_bbox(mu, cell_text, spans, origins.get(pno, {}).get(closed))
                    if bbox is not None:
                        x0, x1, y1 = bbox
                        px = x0 - GAP
                        py = mu.rect.height - (y1 - 2.0)
                        try:
                            x, y = mat_apply(mat_inv(ctm), px, py)
                            obj = separator_object(font, code_bytes, space_bytes)
                            for j, part in enumerate(obj):
                                if str(part.operator) == "Tm":
                                    obj[j] = make([1, 0, 0, 1, round(x, 4), round(y, 4)], "Tm")
                            if closed in actual_target:
                                new = new_for[closed]
                                out.append(ins)
                                # ActualText cells get a new tagged MCID under
                                # the TD, outside the ActualText Span.
                                out += [make([pikepdf.Name("/Span"), pikepdf.Dictionary(MCID=new)], "BDC")]
                                out += obj
                                out += [make([], "EMC")]
                                touched += 1
                                continue
                            out += obj
                            touched += 1
                        except Exception:
                            skipped += 1
                out.append(ins)
            else:
                out.append(ins)
        page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
    print(f"{sep}: {touched}/{denominator} cell(s) (skipped {skipped})")
    return touched, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--sep", choices=sorted(SEPARATORS), required=True)
    args = ap.parse_args()
    pdf = pikepdf.open(args.input)
    doc = pymupdf.open(args.input)
    cells, denominator = page_cells(pdf)
    texts = page_text.read_pages(pdf)[2]
    origins = page_text.text_origins(pdf)
    insert(pdf, doc, texts, cells, denominator, SEPARATORS[args.sep], origins)
    pdf.save(args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
