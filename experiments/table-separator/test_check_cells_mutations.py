#!/usr/bin/env python3
"""Mutation controls for check_cells.py: each rule must be able to fail.

The round-four review asked for end-to-end controls, not only the 491e1fc
earlier-line case.  This script builds four variants of one separated PDF and
requires the checker to exit 1 for each:

  * overlap    — the separator is painted inside the cell's text (GAP negated);
  * duplicate  — two separators are painted in the same cell gap;
  * row        — a thin rule is drawn just below the separator, so the ink
                 crosses the row boundary (the writer's guard prevents this in
                 production; the control proves the checker sees it);
  * order      — the separator block is moved before the cell's first text, so
                 the trace order is wrong.

The earlier-line control is the 491e1fc writer output, run separately.

    python experiments/table-separator/test_check_cells_mutations.py \
        guide-v2-ar.pdf guide-table-comma.pdf --sep comma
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
    try:
        mutate()
        A.insert(pdf, doc, cells, denominator, A.SEPARATORS[sep_name])
    finally:
        A.separator_object = original
        A.GAP = 4.0
    pdf.save(out)


def first_cell(base_pdf, separated_pdf, sep):
    """(page, last baseline, x0, x1) of the first cell with a separator."""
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
                if tr["size"] >= 2.0:
                    continue
                for code, _ox, oy, bbox in tr["chars"]:
                    if code == ord(sep):
                        band.append({"bbox": bbox, "baseline": oy})
            if any(tr["bbox"][2] <= x0 + 0.6 and tr["bbox"][2] >= x0 - C.OWN_WINDOW_PT for tr in band):
                return pno, baseline, x0, x1
    raise SystemExit("no cell with a separator found")


def add_row_rule(base_pdf, separated_pdf, out, sep):
    pno, baseline, x0, x1 = first_cell(base_pdf, separated_pdf, sep)
    doc = pymupdf.open(separated_pdf)
    page = doc[pno]
    page.draw_line(pymupdf.Point(x0 - 10, baseline + 4.0),
                   pymupdf.Point(x1 + 10, baseline + 4.0), color=(0, 0, 0), width=0.5)
    doc.save(out)


def move_separator_before_text(base_pdf, separated_pdf, out, sep):
    pno, _baseline, _x0, _x1 = first_cell(base_pdf, separated_pdf, sep)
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
    # Find the first show after the first/original cell's BDC, and insert there.
    target = None
    for index, ins in enumerate(rest):
        if str(ins.operator) == "BDC" and len(ins.operands) > 1 and isinstance(ins.operands[1], pikepdf.Dictionary) \
                and "/MCID" in ins.operands[1]:
            target = index
            break
    if target is None:
        raise SystemExit("cell BDC not found")
    for index in range(target + 1, len(rest)):
        if str(rest[index].operator) in ("Tj", "TJ"):
            rest[index:index] = block
            break
    page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(rest))
    pdf.save(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("separated")
    ap.add_argument("--sep", choices=("comma", "semicolon"), default="comma")
    args = ap.parse_args()
    sep = A.SEPARATORS[args.sep]
    tmp = tempfile.mkdtemp(prefix="tsep-mutations-")
    failures = []

    def check(name, variant, expect_reason):
        code, output = run_checker(args.base, variant, args.sep)
        reason = next((line for line in output.splitlines() if line.startswith("FAIL ")), "")
        ok = code != 0 and (not expect_reason or expect_reason in output)
        print(f"{'PASS' if ok else 'MISSED'} {name}: exit {code} · {reason or '(no FAIL line)'}")
        if not ok:
            failures.append(name)

    variant = os.path.join(tmp, "overlap.pdf")
    def overlap():
        A.GAP = 0.0
    generate_writer_variant(args.base, variant, args.sep, overlap)
    check("overlap", variant, "inside")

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
    check("duplicate", variant, "separators in the cell's gap")

    variant = os.path.join(tmp, "row.pdf")
    add_row_rule(args.base, args.separated, variant, sep)
    check("row", variant, "crosses the thin rule")

    variant = os.path.join(tmp, "order.pdf")
    move_separator_before_text(args.base, args.separated, variant, sep)
    check("order", variant, "precedes the cell's last line")

    print(f"mutations: {4 - len(failures)}/4 caught · {tmp}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
