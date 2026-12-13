#!/usr/bin/env python3
"""Mutation controls for check_cells.py: each rule must be able to fail.

The round-four review asked for end-to-end controls, not only the 491e1fc
earlier-line case.  This script builds nine variants and requires the checker
to exit 1 with the intended FAIL line for each:

  * overlap      — the separator is painted inside the cell's text (GAP 0);
  * duplicate    — two separators are painted in the same cell gap;
  * gap          — every separator is pushed 7.5 pt left of the cell (GAP 7.5);
  * descent      — every separator is painted 6.7 pt below the baseline;
  * row          — a thin rule at baseline + 4 pt is crossed by the ink;
  * order        — the separator block is moved before the cell's own BDC;
  * earlier      — a second separator is painted on a two-line cell's first line;
  * missing-mcid — the first cell's MCID is removed from the structure tree.

Run it on the report (the guide's 0 pt descent makes the row control
unreachable: its 1 pt ink is only 0.48 pt below the baseline, above any rule
at +1 pt).  The earlier-line control also runs on the 491e1fc writer output.

    python experiments/table-separator/test_check_cells_mutations.py \
        report.pdf report-table-comma.pdf --sep comma
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pikepdf
import pymupdf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))

import add_separator as A  # noqa: E402
import check_cells as C  # noqa: E402


def run_checker(base, variant, sep):
    proc = subprocess.run(
        [sys.executable, str(HERE / "check_cells.py"), base, variant, "--sep", sep],
        capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def generate_writer_variant(base, out, sep_name, mutate):
    pdf = pikepdf.open(base)
    doc = pymupdf.open(base)
    cells, denominator = A.page_cells(pdf)
    original = A.separator_object
    constants = (A.GAP, A.DESCENT_EM, A.MAX_DESCENT_PT, A.MIN_ROW_CLEARANCE_PT)
    try:
        mutate()
        A.insert(pdf, doc, cells, denominator, A.SEPARATORS[sep_name])
    finally:
        A.separator_object = original
        A.GAP, A.DESCENT_EM, A.MAX_DESCENT_PT, A.MIN_ROW_CLEARANCE_PT = constants
    pdf.save(out)


def first_cell(base_pdf, separated_pdf, sep):
    """(page, key, last baseline, x0, x1, first MCID) of the first cell with a separator."""
    pdf = pikepdf.open(base_pdf)
    doc = pymupdf.open(base_pdf)
    outdoc = pymupdf.open(separated_pdf)
    cells, _denominator = C.page_cells(pdf)
    for pno, numbered in cells.items():
        shows = C.show_origins(pdf, pno)
        chars = C.trace_chars(doc[pno])
        traces = C.trace_spans(outdoc[pno])
        height = outdoc[pno].rect.height
        for key, info in numbered.items():
            lines = C.cell_lines(shows, info["mcids"])
            if not lines:
                continue
            line = lines[-1]
            baseline = height - line["y"]
            em = line["size"]
            x0 = line["x_pen"]
            for sx, sy, _size in line["shows"]:
                ink = C.ink_left(chars, sx, height - sy, em)
                if ink is not None:
                    x0 = min(x0, ink)
            x1 = line["x_pen_max"] + em
            band = []
            for tr in traces:
                if tr.get("type") != 3 or tr["size"] >= 2.0:
                    continue
                for code, _ox, oy, bbox in tr["chars"]:
                    if code == ord(sep):
                        band.append({"bbox": bbox, "baseline": oy})
            if any(tr["bbox"][2] <= x0 + 0.6 and tr["bbox"][2] >= x0 - C.OWN_WINDOW_PT for tr in band):
                return pno, key, baseline, x0, x1, info["mcids"][0]
    raise SystemExit("no cell with a separator found")


def add_row_rule(base_pdf, separated_pdf, out, sep):
    pno, _key, baseline, x0, x1, _first = first_cell(base_pdf, separated_pdf, sep)
    doc = pymupdf.open(separated_pdf)
    page = doc[pno]
    page.draw_line(pymupdf.Point(x0 - 10, baseline + 4.0),
                   pymupdf.Point(x1 + 10, baseline + 4.0), color=(0, 0, 0), width=0.5)
    doc.save(out)


def move_separator_before_text(base_pdf, separated_pdf, out, sep):
    pno, _key, _baseline, _x0, _x1, first_mcid = first_cell(base_pdf, separated_pdf, sep)
    pdf = pikepdf.open(separated_pdf)
    page = pdf.pages[pno]
    instructions = list(pikepdf.parse_content_stream(page))
    # The separator block is q BT /F 1 Tf 3 Tr Tm /ReversedChars BMC <sep> Tj EMC ET Q.
    for start in range(len(instructions) - 9):
        window = instructions[start:start + 10]
        if (str(window[0].operator) == "q" and str(window[1].operator) == "BT"
                and str(window[2].operator) == "Tf" and float(window[2].operands[1]) == 1
                and str(window[3].operator) == "Tr" and int(window[3].operands[0]) == 3
                and str(window[4].operator) == "Tm" and str(window[9].operator) == "Q"):
            block = window
            break
    else:
        raise SystemExit("separator block not found")
    rest = instructions[:start] + instructions[start + 10:]
    target = None
    for index, ins in enumerate(rest):
        if str(ins.operator) == "BDC" and len(ins.operands) > 1 \
                and isinstance(ins.operands[1], pikepdf.Dictionary) \
                and int(ins.operands[1].get("/MCID", -1)) == first_mcid:
            target = index
            break
    if target is None:
        raise SystemExit(f"cell BDC for MCID {first_mcid} not found")
    rest[target:target] = block
    page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(rest))
    pdf.save(out)


def add_earlier_stray(base_pdf, separated_pdf, out, sep):
    """Paint one extra 1 pt invisible separator on a multi-line cell's first line."""
    base = pikepdf.open(base_pdf)
    doc = pymupdf.open(base_pdf)
    pdf = pikepdf.open(separated_pdf)
    outdoc = pymupdf.open(separated_pdf)
    cells, _denominator = C.page_cells(base)
    for pno, numbered in cells.items():
        shows = C.show_origins(base, pno)
        height = outdoc[pno].rect.height
        for key, info in numbered.items():
            lines = C.cell_lines(shows, info["mcids"])
            if len(lines) < 2:
                continue
            first = lines[0]
            px = first["x_pen"]
            py = first["y"]
            page = pdf.pages[pno]
            ctm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            stack = []
            for ops, op in pikepdf.parse_content_stream(page):
                name = str(op)
                if name == "q":
                    stack.append(ctm)
                elif name == "Q":
                    ctm = stack.pop() if stack else (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
                elif name == "cm" and len(ops) >= 6:
                    ctm = A.compose(tuple(float(v) for v in ops[:6]), ctm)
            ux, uy = A.mat_apply(A.mat_inv(ctm), px, py)
            font, code = A.font_for(page, sep)
            obj = A.separator_object(pikepdf.Name(font), int(code).to_bytes(2, "big"))
            for index, part in enumerate(obj):
                if str(part.operator) == "Tm":
                    obj[index] = A.make([1, 0, 0, 1, round(ux, 4), round(uy, 4)], "Tm")
            instructions = list(pikepdf.parse_content_stream(page)) + obj
            page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(instructions))
            pdf.save(out)
            print(f"earlier-stray: p{pno + 1} cell {key} at ({px:.2f}, {py:.2f})")
            return
    raise SystemExit("no multi-line cell found")


def strip_first_mcid(base, out):
    """Remove the first TH/TD's MCID from the structure tree (base copy)."""
    pdf = pikepdf.open(base)
    cells, _denominator = C.page_cells(pdf)
    first = next(iter(next(iter(cells.values())).values()))
    mcids = set(first["mcids"])

    def walk(node):
        changed = False
        if isinstance(node, pikepdf.Dictionary):
            if "/MCID" in node and int(node.MCID) in mcids:
                del node["/MCID"]
                changed = True
            child = node.get("/K")
            if isinstance(child, (int, float)) and int(child) in mcids:
                del node["/K"]
                changed = True
            elif child is not None and walk(child):
                changed = True
        elif isinstance(node, pikepdf.Array):
            for child in node:
                if walk(child):
                    changed = True
        return changed

    if not walk(pdf.Root.StructTreeRoot["/K"]):
        raise SystemExit(f"MCIDs {sorted(mcids)} not found in the structure tree")
    pdf.save(out)
    return mcids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("separated")
    ap.add_argument("--sep", choices=("comma", "semicolon"), default="comma")
    args = ap.parse_args()
    sep = A.SEPARATORS[args.sep]
    tmp = tempfile.mkdtemp(prefix="tsep-mutations-")
    failures = []

    def check(name, variant, expect_reason, expect_cell=None, base=None):
        code, output = run_checker(base or args.base, variant, args.sep)
        reason = next((line for line in output.splitlines() if line.startswith("FAIL ")), "")
        ok = (code == 1 and reason.startswith("FAIL ") and expect_reason in reason
              and (expect_cell is None or expect_cell in reason))
        print(f"{'PASS' if ok else 'MISSED'} {name}: exit {code} · {reason or '(no FAIL line)'}")
        if not ok:
            failures.append(name)

    variant = os.path.join(tmp, "overlap.pdf")
    def overlap():
        A.GAP = 0.0
    generate_writer_variant(args.base, variant, args.sep, overlap)
    check("overlap", variant, "inside the cell's text", "p6 cell 0")

    variant = os.path.join(tmp, "duplicate.pdf")
    def duplicate():
        original = A.separator_object
        def twice(font, code_bytes):
            obj = original(font, code_bytes)
            out = []
            for part in obj:
                out.append(part)
                if str(part.operator) == "Tj":
                    out.append(A.make([-3.5, 0], "Td"))
                    out.append(A.make([pikepdf.String(code_bytes)], "Tj"))
            return out
        A.separator_object = twice
    generate_writer_variant(args.base, variant, args.sep, duplicate)
    check("duplicate", variant, "separators in the cell's gap", "p6 cell 0")

    variant = os.path.join(tmp, "gap.pdf")
    def gap():
        A.GAP = 7.5
    generate_writer_variant(args.base, variant, args.sep, gap)
    check("gap", variant, "more than 5.0 pt left", "p6 cell 0")

    variant = os.path.join(tmp, "descent.pdf")
    def descent():
        A.DESCENT_EM = 1.0
        A.MAX_DESCENT_PT = 6.7
        A.MIN_ROW_CLEARANCE_PT = -100.0
    generate_writer_variant(args.base, variant, args.sep, descent)
    check("descent", variant, "no separator in the cell's gap", "p6 cell 0")

    variant = os.path.join(tmp, "row.pdf")
    add_row_rule(args.base, args.separated, variant, sep)
    check("row", variant, "crosses the thin rule", "p6 cell 0")

    variant = os.path.join(tmp, "order.pdf")
    move_separator_before_text(args.base, args.separated, variant, sep)
    check("order", variant, "precedes the cell's last line", "p6 cell 0")

    variant = os.path.join(tmp, "earlier.pdf")
    cell = add_earlier_stray(args.base, args.separated, variant, sep)
    check("earlier", variant, "above the last line", cell)

    variant_base = os.path.join(tmp, "missing-base.pdf")
    variant = os.path.join(tmp, "missing.pdf")
    strip_first_mcid(args.base, variant_base)
    pdf = pikepdf.open(variant_base)
    doc = pymupdf.open(variant_base)
    cells, denominator = A.page_cells(pdf)
    A.insert(pdf, doc, cells, denominator, A.SEPARATORS[args.sep])
    pdf.save(variant)
    check("missing-mcid", variant, "no drawn text or MCID", base=variant_base)

    print(f"mutations: {8 - len(failures)}/8 caught · {tmp}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
