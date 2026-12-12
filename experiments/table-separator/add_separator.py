#!/usr/bin/env python3
"""Add an invisible separator after every tagged table cell, for the P2-1 experiment.

This is an experiment, not a production writer.  It leaves the source and the
Chrome build untouched: it reads the built PDF, finds the structure tree's
`/TH` and `/TD` cells, and inserts a `q /Fxx 1 Tf 3 Tr <code> Tj Q` block just
before each cell's closing `EMC`.  Render mode 3 paints nothing (ISO 32000-1
§9.3.6, Table 106), so the pixels must stay identical; the glyph is real text
and is copied by text extractors.

Usage:
    python experiments/table-separator/add_separator.py in.pdf out.pdf --sep comma
    python experiments/table-separator/add_separator.py in.pdf out.pdf --sep period

The caller chooses the separator from the experiment's two candidates; an
unsupported separator or a page without a font that maps it fails by name.
"""
import argparse
import sys
from pathlib import Path

import pikepdf

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from fix_text_layer import FontState  # noqa: E402

SEPARATORS = {"comma": "،", "period": ".", "semicolon": "؛"}


def make(ops, op):
    return pikepdf.ContentStreamInstruction(ops, pikepdf.Operator(op))


def page_cells(pdf):
    """{page_index: set(last_mcid_per_cell)} for every /TH or /TD in the tree."""
    cells = {}
    skip = set()

    def has_actual(node):
        if isinstance(node, pikepdf.Array):
            return any(has_actual(y) for y in node)
        if not isinstance(node, pikepdf.Dictionary):
            return False
        return "/ActualText" in node or has_actual(node.get("/K"))

    def walk(x, page=None):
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
        role = str(x.get("/S", ""))
        if role in ("/TH", "/TD") and page is not None:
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
                cells.setdefault(page, set()).add(found[-1])
                if has_actual(x):
                    skip.add(found[-1])
        walk(x.get("/K"), page)

    walk(pdf.Root.StructTreeRoot["/K"])
    return cells, skip


def font_for(page, sep):
    """(resource name, 2-byte code) for the first Type0 font that maps `sep`."""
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
            return str(name), code
    raise SystemExit(f"no Type0 font maps U+{ord(sep):04X} on this page")


def add(pdf, sep):
    cells, skip = page_cells(pdf)
    touched = 0
    for pno, targets in cells.items():
        page = pdf.pages[pno]
        name, code = font_for(page, sep)
        font = pikepdf.Name(name)
        code_bytes = int(code).to_bytes(2, "big")
        out = []
        stack = []
        for ins in pikepdf.parse_content_stream(page):
            ops, op = ins.operands, str(ins.operator)
            if op in ("BDC", "BMC"):
                mcid = None
                if op == "BDC" and len(ops) > 1 and isinstance(ops[1], pikepdf.Dictionary):
                    if "/MCID" in ops[1]:
                        mcid = int(ops[1].MCID)
                stack.append(mcid)
            elif op == "EMC":
                closed = stack.pop() if stack else None
                if closed in targets and closed not in skip:
                    out += [
                        make([], "q"),
                        make([font, 1], "Tf"),
                        make([3], "Tr"),
                        make([pikepdf.String(code_bytes)], "Tj"),
                        make([], "Q"),
                    ]
                    touched += 1
            out.append(ins)
        page.obj.Contents = pdf.make_stream(pikepdf.unparse_content_stream(out))
    if not touched:
        raise SystemExit("no tagged table cell found")
    return touched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--sep", choices=sorted(SEPARATORS), required=True)
    args = ap.parse_args()
    pdf = pikepdf.open(args.input)
    touched = add(pdf, SEPARATORS[args.sep])
    pdf.save(args.output)
    print(f"{args.sep}: {touched} table cell(s) -> {args.output}")


if __name__ == "__main__":
    main()
