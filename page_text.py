"""One reader for a painted page: draw order, text-bearing MCIDs, MCID texts, artifact texts.

The producer (header identification, ActualText windows) and the screen-reader gate both ask what a marked
content stream says. Two decoders disagree here in measurably different ways — the gate honours a
marked-content `/ActualText` written by the text-layer repair, a second decoder sees only the painted
glyphs (17 MCIDs differed on the 2e guide) — so this module is the only product implementation of that
question; `reports/screen-reader-2026-12-10/measure_structure.py` keeps an independent one for the report.
"""
import os
import sys
from collections import defaultdict

import pikepdf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))


def text_origins(pdf):
    """{page: {mcid: (x, y, font_size)}} — the page-space origin of each text MCID's first show operation.

    The gate needs glyph positions, not a text search: a search anchor for a common word ("في", "لا") lands
    on another line and turns a correct RTL line into a false "vertical" inversion. This follows the text
    matrix and the graphics CTM through the page stream, so the position belongs to the MCID itself.

    A drawn-marks wrapper (`/ActualText` of one tab) is not where the element's text starts: it holds marks
    that stand off their letters and, for MuPDF, a blank anchor that may stand on a line of its own
    (`fix_text_layer.place_mark_anchors`). Its shows are not read here.
    """
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    def mul(m, n):
        a, b, c, d, e, f = m
        A, B, C, D, E, F = n
        return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
                e * A + f * C + E, e * B + f * D + F)

    def apply(m, x, y):
        a, b, c, d, e, f = m
        return a * x + c * y + e, b * x + d * y + f

    out = {}
    for pno, page in enumerate(pdf.pages):
        ctm, stack, tm, size = identity, [], identity, 12.0
        mc_stack, seen, wrappers = [], {}, []
        for ops, op in pikepdf.parse_content_stream(page):
            name = str(op)
            if name == "q":
                stack.append(ctm)
            elif name == "Q":
                ctm = stack.pop() if stack else identity
            elif name == "cm" and len(ops) >= 6:
                ctm = mul(tuple(float(v) for v in ops[:6]), ctm)
            elif name == "BT":
                tm = identity
            elif name == "Tm" and len(ops) >= 6:
                tm = tuple(float(v) for v in ops[:6])
            elif name in ("Td", "TD") and len(ops) >= 2:
                tm = mul((1, 0, 0, 1, float(ops[0]), float(ops[1])), tm)
            elif name == "T*":
                tm = mul((1, 0, 0, 1, 0, -size), tm)
            elif name == "Tf" and len(ops) >= 2:
                size = abs(float(ops[1]))
            elif name in ("BMC", "BDC"):
                mcid = None
                if name == "BDC" and ops:
                    props = ops[-1]
                    if isinstance(props, pikepdf.Dictionary) and "/MCID" in props:
                        mcid = int(props.MCID)
                mc_stack.append(mcid)
                wrappers.append(name == "BDC" and bool(ops) and isinstance(ops[-1], pikepdf.Dictionary)
                                and str(ops[-1].get("/ActualText", "")) == "\t")
            elif name == "EMC":
                if mc_stack:
                    mc_stack.pop()
                    wrappers.pop()
            elif name in ("Tj", "TJ", "'", '"'):
                current = next((m for m in reversed(mc_stack) if m is not None), None)
                if current is not None and current not in seen and not any(wrappers):
                    x, y = apply(ctm, *apply(tm, 0.0, 0.0))
                    seen[current] = (x, y, size)
        out[pno] = seen
    return out


def edge_mcids(draw, spoken, lead: int = 3, trail: int = 2) -> dict:
    """{page: {first `lead` and last `trail` text MCIDs}} — the one page-edge rule for the header producer,
    the header check and the roles detector. Raw draw order includes untagged MCIDs, so filter to text first."""
    edges = {}
    for page, order in draw.items():
        text = [mcid for mcid in order if mcid in spoken.get(page, ())]
        if text:
            edges[page] = set(text[:lead] + text[-trail:])
    return edges


def read_pages(pdf):
    """(draw order of MCIDs, MCIDs that carry text, texts, artifact texts) per page — one parse, four answers.

    A marked-content `/ActualText` replaces the glyph text of its MCID; the artifact list holds
    `(subtype, type, text)` for every `/Artifact` block, so a check can read back the painted text of the
    block it claims is furniture instead of trusting the tag.
    """
    draw, spoken, texts, artifacts = {}, {}, {}, {}
    for page_no, page in enumerate(pdf.pages):
        order, with_text, per_mcid, per_artifact = [], set(), defaultdict(str), []
        current_font = None
        fonts = {}
        stack = [{"mcid": None, "actual": None, "art": None}]

        def font_state(name):
            from fix_text_layer import FontState
            font = page.obj.Resources.Font[name]
            key = font.objgen
            if key not in fonts:
                fonts[key] = FontState(font)
            return fonts[key]

        def decode(value):
            if current_font is None:
                raise RuntimeError("text show before any /Tf")
            state = font_state(current_font)
            hexed = bytes(value).hex()
            return "".join(state.old.get(int(hexed[i:i + 4], 16), "") for i in range(0, len(hexed), 4))

        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "Tf":
                current_font = str(operands[0])
            elif op == "BDC":
                parent = stack[-1]
                entry = {"mcid": parent["mcid"], "actual": None, "art": parent["art"]}
                try:
                    if len(operands) > 1 and "/MCID" in operands[1]:
                        entry["mcid"] = int(operands[1]["/MCID"])
                        order.append(entry["mcid"])
                    if len(operands) > 1 and "/ActualText" in operands[1]:
                        entry["actual"] = str(operands[1]["/ActualText"])
                    if str(operands[0]) == "/Artifact":
                        subtype, kind = "", ""
                        if len(operands) > 1 and hasattr(operands[1], "get"):
                            subtype = str(operands[1].get("/Subtype", "")).lstrip("/")
                            kind = str(operands[1].get("/Type", "")).lstrip("/")
                        per_artifact.append([subtype or "artifact", "", kind])
                        entry["art"] = len(per_artifact) - 1
                except Exception:
                    pass
                stack.append(entry)
            elif op == "BMC":
                parent = stack[-1]
                entry = {"mcid": parent["mcid"], "actual": None, "art": parent["art"]}
                if str(operands[0]) == "/Artifact":
                    per_artifact.append(["artifact", "", ""])
                    entry["art"] = len(per_artifact) - 1
                stack.append(entry)
            elif op == "EMC":
                if len(stack) > 1:
                    closed = stack.pop()
                    parent = stack[-1]
                    if closed["actual"] is not None:
                        target = closed["mcid"] if closed["mcid"] is not None else parent["mcid"]
                        per_mcid[target] += closed["actual"]
            elif op in ("Tj", "TJ"):
                entry = stack[-1]
                if entry["art"] is not None:
                    try:
                        if op == "Tj":
                            per_artifact[entry["art"]][1] += decode(operands[0])
                        else:
                            for element in operands[0]:
                                if isinstance(element, (bytes, pikepdf.String)):
                                    per_artifact[entry["art"]][1] += decode(element)
                    except Exception:
                        pass
                    continue
                if entry["mcid"] is None:
                    continue
                with_text.add(entry["mcid"])          # a glyph is painted even inside an ActualText span
                if entry["actual"] is not None:
                    continue                          # its text is the ActualText, appended at close
                try:
                    if op == "Tj":
                        per_mcid[entry["mcid"]] += decode(operands[0])
                    else:
                        for element in operands[0]:
                            if isinstance(element, (bytes, pikepdf.String)):
                                per_mcid[entry["mcid"]] += decode(element)
                except Exception:
                    pass
        draw[page_no] = order
        spoken[page_no] = with_text
        texts[page_no] = dict(per_mcid)
        artifacts[page_no] = [(subtype, kind, text) for subtype, text, kind in per_artifact if text.strip()]
    return draw, spoken, texts, artifacts
