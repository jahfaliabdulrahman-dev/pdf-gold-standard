#!/usr/bin/env python3
"""A declared list label is built, or the build stops and names it (postprocess.feature_structure_semantics).

Usage: python3 scripts/test_list_labels.py

Synthetic trees whose elements carry /ActualText, so no page content is needed: two items with the same
letters are two items; a label that is not the item's first child, a source item with no /LI and an item whose
text differs each stop the build. Plus the source side: a nested item's number belongs to that item.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import pikepdf  # noqa: E402

import postprocess  # noqa: E402
import text_contract  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def items(html):
    return text_contract.list_item_blocks(html)


def build(tree_items, source_html):
    """Run the stage over a synthetic /L; returns (pdf, list node) or raises SystemExit."""
    pdf = pikepdf.new()
    pdf.add_blank_page()

    def element(role, parent, **extra):
        return pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name(role),
                                                    P=parent, **extra))

    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    listing = element("/L", root)
    entries = []
    for parts in tree_items:
        li = element("/LI", listing)
        li["/K"] = pikepdf.Array([element("/NonStruct", li, ActualText=pikepdf.String(text)) for text in parts])
        entries.append(li)
    listing["/K"] = pikepdf.Array(entries)
    root["/K"] = pikepdf.Array([listing])
    pdf.Root["/StructTreeRoot"] = root
    declared = items(source_html)
    original = postprocess._declared_list_items
    postprocess._declared_list_items = lambda *_args: declared if any(i["has_label"] for i in declared) else []
    try:
        postprocess.feature_structure_semantics(pdf, None)
    finally:
        postprocess._declared_list_items = original
    return pdf, listing


def stops(tree_items, source_html):
    try:
        build(tree_items, source_html)
    except SystemExit as exc:
        return str(exc)
    return ""


def li(label, body):
    return '<li><span data-list-label>%s</span> %s</li>' % (label, body)


def roles(node):
    return [str(kid.get("/S")) for kid in node["/K"]]


SOURCE = "<ol>%s%s</ol>" % (li("١", "نص واحد"), li("١", "نص واحد"))
_pdf, listing = build([("١", "نص واحد"), ("١", "نص واحد")], SOURCE)
check("two items with the same letters are each built",
      [roles(entry) for entry in listing["/K"]] == [["/Lbl", "/LBody"]] * 2)
numbering = [str(entry.get("/ListNumbering")) for entry in listing["/A"] if str(entry.get("/O")) == "/List"]
check("the labelled list is ListNumbering /Decimal", numbering == ["/Decimal"], numbering)

message = stops([("١", "نص واحد"), ("نص واحد", "١")], SOURCE)
check("a label that is not the first child stops the build, naming the item",
      "list item 2" in message and "no /Lbl built" in message, message)
message = stops([("١", "نص واحد")], SOURCE)
check("a declared item the tree does not have stops the build", "1 list item(s), the source 2" in message, message)
message = stops([("١", "نص واحد"), ("١", "نص آخر")], SOURCE)
check("an item whose text differs stops the build", "list item 2" in message, message)
check("a list that declares no label is left alone",
      stops([("أ", "ب")], "<ul><li>أ ب</li></ul>") == "")

nested = items("<ul>%s</ul>" % li("١", "خارجي<ul>%s</ul>" % li("٢", "داخلي")))
check("a nested item's number is its own, and body text of the outer one",
      [(i["label"], i["body"]) for i in nested] == [(("١",), ("خارجي", "٢", "داخلي")), (("٢",), ("داخلي",))],
      [(i["label"], i["body"]) for i in nested])

if fails:
    print("\nLIST LABELS FAILED — %s" % fails)
    raise SystemExit(1)
print("\nLIST LABELS PASSED — a declared label is built or the build says which one was not")
