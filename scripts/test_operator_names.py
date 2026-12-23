#!/usr/bin/env python3
"""A content-stream NAME is never read as an operator (ISO 32000-1 §7.3.5).

Usage: python3 scripts/test_operator_names.py

A native table cell is tagged `/TD <</MCID 6>> BDC`, and `\\bTD\\b` matched the tag: the writer refused the page
for «'TD' at byte 3990», an operator the page does not contain.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
sys.path.insert(0, HERE)

import fix_text_layer  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def refusal(data):
    try:
        fix_text_layer.stream_glyphs(data, {}, lambda font: None)
    except RuntimeError as exc:
        return str(exc)
    return ""


tagged = b"/TD <</MCID 6 >>BDC\nBT\n/F1 10 Tf\n1 0 0 -1 5 5 Tm\n<0001> Tj\nET\nEMC\n"
check("a page with a tagged table cell is read", refusal(tagged) == "", refusal(tagged))
names = b"/TD /TJ /Do /BT /ET /T* /TD BDC"
for label, pattern in (("POS", fix_text_layer.POS), ("PEN_TOK", fix_text_layer.PEN_TOK)):
    found = [match.group(0) for match in pattern.finditer(names)]
    check("no name is taken for an operator by %s" % label, found == [], found)
for operator, named, data in (("TD", "TD", b"BT\n0 -12 TD\nET\n"), ("T*", "T*", b"BT\nT*\nET\n"),
                             ("TJ", "TJ", b"BT\n[<0001>] TJ\nET\n"), ("Do", "XObject", b"BT\n/X0 Do\nET\n")):
    message = refusal(data)
    check("the real operator %s is still refused" % operator, named in message, message)
check("an operator right after a closing delimiter is still one", refusal(b"BT\n[<0001>]TJ\nET\n") != "")

if fails:
    print("\nOPERATOR NAMES FAILED — %s" % fails)
    raise SystemExit(1)
print("\nOPERATOR NAMES PASSED — a name is a name, and an operator the writer does not model is refused")
