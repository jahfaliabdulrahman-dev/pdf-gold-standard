#!/usr/bin/env python3
"""Inverse guard: fail if a text object paints only invisible characters (no visible glyph).

After the F-5 separator was deleted (2026-12-19), no BT block may consist solely of text painted in
invisible render mode 3/7.  Inline invisible glyphs inside a line that also has visible glyphs are
the pipeline's own ligature/mark contract and remain allowed; an invisible-only text object is the
old separator shape (or any other hidden copy) and is rejected.

Usage: python3 scripts/check_table_separators.py PDF [PDF ...]
Independent of table_separator.py: only pikepdf is used.
"""
import os
import sys

import pikepdf

SHOW_OPS = ("Tj", "TJ", "'", '"')


def _invisible_bt_blocks(ops):
    """Return list of (show_count) for every BT..ET whose shows are all invisible (Tr 3/7)."""
    tr = 0
    qstack = []
    bt_stack = []          # each: list of tr values per show inside that BT
    bad = []
    for ins in ops:
        o = str(ins.operator)
        if o == "q":
            qstack.append(tr)
        elif o == "Q":
            if qstack:
                tr = qstack.pop()
        elif o == "Tr" and ins.operands:
            try:
                tr = int(ins.operands[0])
            except Exception:
                pass
        elif o == "BT":
            bt_stack.append([])
        elif o == "ET":
            if bt_stack:
                shows = bt_stack.pop()
                if shows and all(t in (3, 7) for t in shows):
                    bad.append(len(shows))
        elif o in SHOW_OPS and bt_stack:
            bt_stack[-1].append(tr)
    return bad


def _form_streams(resources, seen):
    xo = None
    try:
        xo = resources.get("/XObject") if resources is not None else None
    except Exception:
        xo = None
    if xo is None:
        return []
    out = []
    for name, obj in xo.items():
        if str(obj.get("/Subtype")) != "/Form":
            continue
        key = obj.objgen
        if key in seen:
            continue
        seen.add(key)
        out.append((str(name), obj))
        out.extend(_form_streams(obj.get("/Resources"), seen))
    return out


def check(path):
    bad = []
    with pikepdf.open(path) as pdf:
        for pi, page in enumerate(pdf.pages, 1):
            contents = page.obj.get("/Contents")
            streams = list(contents) if isinstance(contents, pikepdf.Array) else ([contents] if contents is not None else [])
            for cs in streams:
                if not isinstance(cs, pikepdf.Stream):
                    continue
                try:
                    ops = list(pikepdf.parse_content_stream(pikepdf.Stream(pdf, cs.read_bytes())))
                except Exception as exc:
                    bad.append(f"p{pi}: cannot parse content stream ({exc})")
                    continue
                for n in _invisible_bt_blocks(ops):
                    bad.append(f"p{pi}: invisible-only text object ({n} show(s) in Tr 3/7)")
            seen = set()
            for name, form in _form_streams(page.obj.get("/Resources"), seen):
                try:
                    ops = list(pikepdf.parse_content_stream(form))
                except Exception:
                    continue
                for n in _invisible_bt_blocks(ops):
                    bad.append(f"p{pi} form {name}: invisible-only text object ({n} show(s) in Tr 3/7)")
    return bad


def main(argv):
    if not argv:
        print("Usage: python3 scripts/check_table_separators.py PDF [PDF ...]", file=sys.stderr)
        return 2
    failed = 0
    for path in argv:
        if not os.path.exists(path):
            print(f"FAIL invisible-text-guard: {path} is absent")
            failed += 1
            continue
        bad = check(path)
        if bad:
            print(f"FAIL invisible-text-guard ({os.path.basename(path)}): " + "; ".join(bad[:4]))
            failed += 1
        else:
            print(f"PASS invisible-text-guard ({os.path.basename(path)}): no invisible-only text object")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
