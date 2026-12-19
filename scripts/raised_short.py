#!/usr/bin/env python3
"""Geometric guard for the type-4 line split: a short mixed-baseline block left beside its line.

No page numbers and no document words are read. A page stream is scanned for top-level marked-content
units with a single text object. A *short* unit has 2–3 text-show ops and spans more than 0.05 in its
own baselines. If it sits beside a longer unit (more than 3 shows) whose baseline differs by
0.05..0.45×font size and is horizontally adjacent (gap ≤ 2.5×font size), the split is still present —
whether or not any reader happens to expose it in a particular copy.
"""
import pikepdf

Y_EPS = 0.05
MAX_DY_RATIO = 0.45
MAX_GAP_RATIO = 2.5
SHORT_MIN, SHORT_MAX = 2, 3


def _geom(ops, start, end):
    xs, ys = [], []
    tm = tlm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    stack = []
    tf_size = 12.0
    size = None
    for ins in ops[start:end + 1]:
        o = str(ins.operator)
        if o == "q":
            stack.append(tm)
        elif o == "Q":
            if stack:
                tm = stack.pop()
        elif o == "BT":
            tm = tlm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        elif o == "Tf" and len(ins.operands) >= 2:
            try:
                tf_size = float(ins.operands[1])
            except Exception:
                pass
        elif o == "Tm" and len(ins.operands) >= 6:
            tm = tlm = tuple(float(v) for v in ins.operands[:6])
        elif o in ("Td", "TD") and len(ins.operands) >= 2:
            tlm = (tlm[0], tlm[1], tlm[2], tlm[3],
                   tlm[4] + float(ins.operands[0]), tlm[5] + float(ins.operands[1]))
            tm = tlm
        elif o in ("Tj", "TJ"):
            xs.append(tm[4])
            ys.append(tm[5])
            size = tf_size
    return {"n": len(xs), "xs": xs, "ys": ys, "last_y": ys[-1] if ys else None,
            "last_x": xs[-1] if xs else None, "min_x": min(xs) if xs else None,
            "max_x": max(xs) if xs else None, "size": size or tf_size}


def _stream_violations(ops, page_no):
    root = {"children": []}
    stack = [root]
    bt_depth = 0
    for i, ins in enumerate(ops):
        o = str(ins.operator)
        if o == "BT":
            bt_depth += 1
        elif o == "ET":
            bt_depth = max(0, bt_depth - 1)
        elif o in ("BDC", "BMC"):
            node = {"open": i, "close": len(ops)}
            if bt_depth == 0 and stack[-1] is root:
                root["children"].append(node)
            stack.append(node)
        elif o == "EMC" and len(stack) > 1:
            stack.pop()["close"] = i
    units = []
    for n in root["children"]:
        inner = ops[n["open"] + 1:n["close"]]
        bts = [k for k, x in enumerate(inner) if str(x.operator) == "BT"]
        ets = [k for k, x in enumerate(inner) if str(x.operator) == "ET"]
        if len(bts) != 1 or len(ets) != 1 or bts[0] >= ets[0]:
            continue
        g = _geom(ops, n["open"], n["close"])
        if g["n"]:
            units.append({"open": n["open"], "g": g})
    out = []
    for su in units:
        g = su["g"]
        if not (SHORT_MIN <= g["n"] <= SHORT_MAX) or g["last_y"] is None:
            continue
        if max(g["ys"]) - min(g["ys"]) <= Y_EPS:
            continue
        for lu in units:
            lg = lu["g"]
            if lu is su or lg["n"] <= SHORT_MAX or lg["last_y"] is None:
                continue
            dy = abs(g["last_y"] - lg["last_y"])
            limit = MAX_DY_RATIO * max(g["size"], lg["size"])
            if not (Y_EPS < dy <= limit):
                continue
            span_lo, span_hi = lg["min_x"], lg["max_x"]
            x = g["last_x"]
            x_in = min(max(x, span_lo), span_hi)
            gap = abs(x - x_in)
            if gap <= MAX_GAP_RATIO * max(g["size"], lg["size"]):
                out.append(f"p{page_no}: short mixed-baseline block at x={x:.1f} y={g['last_y']:.1f} "
                           f"beside line y={lg['last_y']:.1f} (dy={dy:.2f}, gap={gap:.1f})")
                break
    return out


def raised_short_violations(pdf):
    """List every unmerged raised/lowered short block found in a pikepdf document."""
    bad = []
    for pi, page in enumerate(pdf.pages, 1):
        contents = page.obj.get("/Contents")
        if contents is None:
            continue
        streams = list(contents) if isinstance(contents, pikepdf.Array) else [contents]
        for cs in streams:
            if not isinstance(cs, pikepdf.Stream):
                continue
            try:
                ops = list(pikepdf.parse_content_stream(pikepdf.Stream(pdf, cs.read_bytes())))
            except Exception:
                continue
            bad.extend(_stream_violations(ops, pi))
    return bad
