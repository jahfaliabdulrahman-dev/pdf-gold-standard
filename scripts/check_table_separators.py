#!/usr/bin/env python3
"""Independent check of the F-5 table separators on built PDFs.

This checker imports **nothing** from ``table_separator.py``: it reads the
base PDF's structure tree, content stream and trace itself, so a regression in
the writer cannot hide behind a shared helper.  (The geometry is a deliberate
mirror, not a different algorithm; the independent oracle is the writer
output of the previous round, kept in the review report.)

For every /TH and /TD cell it re-derives the visually last line (the
bottom-most baseline of every show the cell owns) and demands, in the
separated PDF:

  * exactly one separator in the cell's left gap, at that last line; a
    duplicate or a stray on an earlier line fails;
  * no separator inside the cell's text and no overlap with it;
  * the separator's ink inside the drawn row boundary and above the next
    row's text top;
  * the separator painted after the cell's own last-line text in trace order.

The denominator is the real TH/TD count; a cell with no drawn text or MCID
fails by name instead of shrinking the denominator.  The separator is
identified by 3 Tr (invisible) and 1 pt, not by size alone (ISO 32000-1
§9.3.6, §14.8.2.3.3).

Usage:
    python3 scripts/check_table_separators.py base.pdf separated.pdf [--sep comma]
"""
import argparse

import pikepdf
import pymupdf

SEPARATORS = {"comma": "\u060c"}
GAP = 4.0                 # the writer's horizontal gap; the checker's own copy
MAX_DESCENT_PT = 6.0      # the ear-approved ceiling the writer may use
LINE_BAND = 0.6           # a separator may sit at the baseline + this below
OWN_WINDOW_PT = 8.0       # nearest neighbour gap is >20 pt; this cannot reach it


# --- structure tree (independent of the writer) ----------------------------
def page_cells(pdf):
    """({page: {cell_key: {mcids, row}}}, denominator) — own structure walk."""
    cells, counter, row_counter = {}, 0, 0

    def walk(node, page=None, row=None):
        nonlocal counter, row_counter
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page, row)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if str(node.get("/S", "")) == "/TR":
            row = row_counter
            row_counter += 1
        if "/Pg" in node:
            try:
                page = pdf.pages.index(node.Pg)
            except ValueError:
                pass
        if str(node.get("/S", "")) in ("/TH", "/TD") and page is not None:
            found = []

            def collect(child):
                if isinstance(child, pikepdf.Array):
                    for grandchild in child:
                        collect(grandchild)
                elif isinstance(child, pikepdf.Dictionary):
                    if "/MCID" in child:
                        found.append(int(child.MCID))
                    else:
                        collect(child.get("/K"))
                elif isinstance(child, (int, float)):
                    found.append(int(child))

            collect(node.get("/K"))
            cells.setdefault(page, {})[counter] = {"mcids": found, "row": row}
            counter += 1
        walk(node.get("/K"), page, row)

    walk(pdf.Root.StructTreeRoot["/K"])
    return cells, counter


# --- content stream: every show of every MCID (no text decoding needed) ----
def compose(m, n):
    """Row-vector product m x n — the page-space convention of MuPDF/PDF."""
    a, b, c, d, e, f = m
    big_a, big_b, big_c, big_d, big_e, big_f = n
    return (a * big_a + b * big_c, a * big_b + b * big_d,
            c * big_a + d * big_c, c * big_b + d * big_d,
            e * big_a + f * big_c + big_e, e * big_b + f * big_d + big_f)


def show_origins(pdf, pno):
    """{mcid: [(x, y, size_pt), ...]} for every text show, in stream order."""
    page = pdf.pages[pno]
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm, stack, tm, size, leading, rise = identity, [], identity, 12.0, 0.0, 0.0
    mc_stack, out = [], {}

    def apply(matrix, x, y):
        return matrix[0] * x + matrix[2] * y + matrix[4], matrix[1] * x + matrix[3] * y + matrix[5]

    for ops, operator in pikepdf.parse_content_stream(page):
        op = str(operator)
        if op == "q":
            stack.append(ctm)
        elif op == "Q":
            ctm = stack.pop() if stack else identity
        elif op == "cm" and len(ops) >= 6:
            ctm = compose(tuple(float(v) for v in ops[:6]), ctm)
        elif op == "BT":
            tm = identity
        elif op == "Tm" and len(ops) >= 6:
            tm = tuple(float(v) for v in ops[:6])
        elif op in ("Td", "TD") and len(ops) >= 2:
            ty = float(ops[1])
            tm = compose((1, 0, 0, 1, float(ops[0]), ty), tm)
            if op == "TD":
                leading = -ty
        elif op == "TL" and len(ops) >= 1:
            leading = float(ops[0])
        elif op == "Ts" and len(ops) >= 1:
            rise = float(ops[0])
        elif op == "T*":
            tm = compose((1, 0, 0, 1, 0, -leading), tm)
        elif op == "Tf" and len(ops) >= 2:
            size = abs(float(ops[1]))
        elif op in ("BMC", "BDC"):
            mcid = None
            if op == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary) and "/MCID" in ops[1]:
                mcid = int(ops[1].MCID)
            mc_stack.append(mcid)
        elif op == "EMC":
            if mc_stack:
                mc_stack.pop()
        elif op in ("Tj", "TJ", "'", '"'):
            if op in ("'", '"'):
                tm = compose((1, 0, 0, 1, 0, -leading), tm)
            mcid = next((m for m in reversed(mc_stack) if m is not None), None)
            if mcid is None:
                continue
            x, y = apply(ctm, *apply(tm, 0.0, rise))
            scale = abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]) ** 0.5 or 1.0
            out.setdefault(mcid, []).append((x, y, size * scale))
    return out


def cell_lines(shows, mcids):
    """The cell's visual lines, top first; ``lines[-1]`` is the visual last line."""
    picked = [show for mcid in mcids for show in shows.get(mcid, ())]
    if not picked:
        return []
    picked.sort(key=lambda show: show[1], reverse=True)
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


# --- trace: spans, chars, ink and order -------------------------------------
def trace_spans(page):
    rows = []
    for index, span in enumerate(page.get_texttrace()):
        chars = span["chars"]
        rows.append({
            "i": index,
            "bbox": span["bbox"],
            "size": float(span.get("size", 0)),
            "type": span.get("type"),
            "baseline": float(chars[0][2][1]) if chars else None,
            "chars": [(int(char[0]), float(char[2][0]), float(char[2][1]),
                       (float(char[3][0]), float(char[3][1]), float(char[3][2]), float(char[3][3])))
                      for char in chars],
        })
    return rows


def trace_chars(page):
    rows = []
    for span in page.get_texttrace():
        size = float(span.get("size", 0))
        for char in span["chars"]:
            origin, bbox = char[2], char[3]
            rows.append((float(origin[0]), float(origin[1]), float(bbox[0]), float(bbox[3]), size))
    return rows


def ink_left(chars, x, y, size):
    tol = max(0.75, 0.12 * size)
    hits = [bbox_x0 for ox, oy, bbox_x0, _bbox_y1, _size in chars
            if abs(ox - x) <= tol and abs(oy - y) <= tol]
    return min(hits) if hits else None


def span_index_at(traces, x, y, size):
    tol = max(0.75, 0.12 * size)
    for span in traces:
        for _code, ox, oy, _bbox in span["chars"]:
            if abs(ox - x) <= tol and abs(oy - y) <= tol:
                return span["i"]
    return None


def row_boundary(page, baseline, x0, x1, em):
    """(y, kind) of the drawn boundary just below the cell, or a lower bound."""
    best, kind, nearest = None, None, None
    span = max(30.0, (x1 - x0) * 0.5)
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if rect.x1 <= x0 + 1 or rect.x0 >= x1 - 1:
            continue
        if rect.height <= 2.5 and rect.width >= span:
            y = float(rect.y0)
            if baseline + 1.0 < y <= baseline + 3.0 * em:
                if best is None or y < best:
                    best, kind = y, "thin rule"
        elif 15.0 <= rect.height <= max(120.0, 4.0 * em) and rect.width >= (x1 - x0):
            if float(rect.y0) <= baseline <= float(rect.y1):
                y = float(rect.y1)
                if baseline + 1.0 < y <= baseline + 3.0 * em:
                    if best is None or y < best:
                        best, kind = y, "row stripe"
        top = float(rect.y0)
        if baseline + 1.0 < top <= baseline + 4.0 * em:
            if nearest is None or top < nearest:
                nearest = top
    if best is not None:
        return best, kind
    if nearest is not None:
        return nearest, "next drawn element"
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("separated")
    ap.add_argument("--sep", choices=sorted(SEPARATORS), default="comma")
    args = ap.parse_args()
    sep = SEPARATORS[args.sep]
    pdf = pikepdf.open(args.base)
    doc = pymupdf.open(args.base)
    outdoc = pymupdf.open(args.separated)
    cells, denominator = page_cells(pdf)

    touched = 0
    problems = []
    for pno, numbered in cells.items():
        shows = show_origins(pdf, pno)
        chars = trace_chars(doc[pno])
        traces = trace_spans(outdoc[pno])
        sep_glyphs = []
        for tr in traces:
            if tr.get("type") != 3 or tr["size"] >= 2.0:
                continue
            for code, _ox, oy, bbox in tr["chars"]:
                if code == ord(sep):
                    sep_glyphs.append({"i": tr["i"], "bbox": bbox, "size": tr["size"],
                                       "baseline": oy})
        height = outdoc[pno].rect.height
        used = {}
        rows = {}
        for info in numbered.values():
            lines = cell_lines(shows, info["mcids"])
            if lines:
                top = height - lines[0]["y"]
                if info["row"] not in rows or top < rows[info["row"]][0]:
                    rows[info["row"]] = (top, lines[0]["size"])
        row_order = sorted(rows.items(), key=lambda item: item[1][0])
        row_index = {row: index for index, (row, _value) in enumerate(row_order)}

        for key, info in numbered.items():
            mcids = info["mcids"]
            lines = cell_lines(shows, mcids)
            if not lines:
                problems.append(f"p{pno + 1} cell {key}: no drawn text or MCID")
                continue
            line = lines[-1]
            baseline = height - line["y"]
            em = line["size"]
            x0 = line["x_pen"]
            for sx, sy, _size in line["shows"]:
                ink = ink_left(chars, sx, height - sy, em)
                if ink is not None:
                    x0 = min(x0, ink)
            x1 = line["x_pen_max"] + em
            cell_left = min(other["x_pen"] for other in lines)
            cell_right = max(other["x_pen_max"] + em for other in lines)

            first_baseline = height - lines[0]["y"]
            earlier = ([glyph for glyph in sep_glyphs
                        if glyph["baseline"] is not None
                        and first_baseline - LINE_BAND <= glyph["baseline"] < baseline - LINE_BAND
                        and glyph["bbox"][0] <= cell_right and glyph["bbox"][2] >= cell_left]
                       if len(lines) > 1 else [])
            if earlier:
                problems.append(f"p{pno + 1} cell {key}: a separator sits "
                                f"{baseline - earlier[0]['baseline']:.1f} pt above the last line")
                continue

            band = [glyph for glyph in sep_glyphs
                    if glyph["baseline"] is not None
                    and baseline - LINE_BAND <= glyph["baseline"] <= baseline + MAX_DESCENT_PT + 0.1]
            nearby = [glyph for glyph in band
                      if glyph["bbox"][2] <= x0 + 0.6
                      and glyph["bbox"][2] >= x0 - OWN_WINDOW_PT]
            contract = [glyph for glyph in nearby if glyph["bbox"][2] >= x0 - GAP - 1.0]
            if not contract:
                if nearby:
                    problems.append(f"p{pno + 1} cell {key}: separator is more than "
                                    f"{GAP + 1.0:.1f} pt left of the cell")
                else:
                    problems.append(f"p{pno + 1} cell {key}: no separator in the cell's gap at "
                                    f"{baseline:.2f}")
                continue
            if len(nearby) != 1:
                problems.append(f"p{pno + 1} cell {key}: {len(nearby)} separators in the cell's gap "
                                f"(one expected)")
                continue
            near = contract[0]
            if near["i"] in used:
                problems.append(f"p{pno + 1} cell {key}: separator already used by cell {used[near['i']]}")
                continue
            used[near["i"]] = key

            inside = [glyph for glyph in band
                      if glyph["bbox"][0] >= x0 - 0.5 and glyph["bbox"][0] <= x1 + 0.5]
            if inside:
                problems.append(f"p{pno + 1} cell {key}: separator inside the cell's text")
                continue

            boundary, boundary_kind = row_boundary(outdoc[pno], baseline, x0, x1, em)
            if boundary is not None and near["bbox"][3] > boundary - 0.1:
                problems.append(f"p{pno + 1} cell {key}: separator ink {near['bbox'][3]:.2f} "
                                f"crosses the {boundary_kind} {boundary:.2f}")
                continue
            index = row_index.get(info["row"])
            next_top = None
            if index is not None and index + 1 < len(row_order):
                top, next_size = row_order[index + 1][1]
                next_tops = [tr["bbox"][1] for tr in traces
                             if tr.get("type") != 3 and tr["baseline"] is not None
                             and abs(tr["baseline"] - top) <= 0.75
                             and tr["size"] >= 0.5 * next_size]
                next_top = min(next_tops) if next_tops else top - 0.9 * next_size
            if next_top is not None and near["bbox"][3] > next_top - 0.1:
                problems.append(f"p{pno + 1} cell {key}: separator ink {near['bbox'][3]:.2f} "
                                f"reaches the next row's text top {next_top:.2f}")
                continue

            cell_spans = [span_index_at(traces, sx, height - sy, em) for sx, sy, _size in line["shows"]]
            cell_spans = [index for index in cell_spans if index is not None]
            if not cell_spans:
                problems.append(f"p{pno + 1} cell {key}: cell text not found in trace (order rule)")
                continue
            if near["i"] <= max(cell_spans):
                problems.append(f"p{pno + 1} cell {key}: separator precedes the cell's last line")
                continue
            touched += 1

    print(f"{args.separated}: {touched}/{denominator} real cell(s)")
    for problem in problems[:20]:
        print("FAIL " + problem)
    if touched != denominator or problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
