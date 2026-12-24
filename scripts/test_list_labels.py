#!/usr/bin/env python3
"""A declared list label is built, or the build stops and names it (structure_repair.feature_structure_semantics).

Usage: python3 scripts/test_list_labels.py

Synthetic trees whose elements carry /ActualText, so no page content is needed: two items with the same
letters are two items; a label that is not the item's first child, a source item with no /LI and an item whose
text differs each stop the build. Plus the source side: a nested item's number belongs to that item.
"""
import os
import sys
import tempfile
import types
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import pikepdf  # noqa: E402

import structure_repair  # noqa: E402
import text_contract  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


def items(html):
    return text_contract.list_item_blocks(html)


def build(tree_items, source_html, wrap=False):
    """Run the stage over a synthetic /L; returns (pdf, list node) or raises SystemExit."""
    pdf = pikepdf.new()
    pdf.add_blank_page()

    def element(role, parent, **extra):
        return pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name(role),
                                                    P=parent, **extra))

    root = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructTreeRoot")))
    listing = element("/L", root)
    holder = element("/Div", listing) if wrap else listing
    entries = []
    for parts in tree_items:
        li = element("/LI", holder)
        li["/K"] = pikepdf.Array([element("/NonStruct", li, ActualText=pikepdf.String(text)) for text in parts])
        entries.append(li)
    holder["/K"] = pikepdf.Array(entries)
    if wrap:
        listing["/K"] = pikepdf.Array([holder])
    root["/K"] = pikepdf.Array([listing])
    pdf.Root["/StructTreeRoot"] = root
    declared = items(source_html)
    original = structure_repair._declared_list_items
    structure_repair._declared_list_items = lambda *_args: declared if any(i["has_label"] for i in declared) else []
    try:
        structure_repair.feature_structure_semantics(pdf, None)
    finally:
        structure_repair._declared_list_items = original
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

message = stops([("١", "نص واحد"), ("١", "نص واحد"), ("٣", "زائد")], SOURCE)
check("a tree with more items than the source stops the build", "3 list item(s), the source 2" in message, message)

# every declaration is accounted for — and the real reader of the source is the one that refuses
AS_WRITTEN = types.SimpleNamespace(rendered_markup=lambda _spec, html, _proj: html)
good = li("١", "نص واحد")
for name, html, fragment in (
        ("on the item itself", "<ol><li data-list-label>١ نص</li>%s</ol>" % good, "on the list item"),
        ("outside any item", "<div data-list-label>٩</div><ol>%s</ol>" % good, "outside any list item"),
        ("on an element with no words", "<ol><li><span data-list-label></span> نص</li>%s</ol>" % good,
         "giving 0 label word(s)"),
        ("twice in one item", "<ol><li><b data-list-label>١</b><b data-list-label>٢</b> نص</li></ol>",
         "2 data-list-label"),
        ("on a self-closed element", "<ol><li><span data-list-label/>نص</li>%s</ol>" % good, "empty <span/>")):
    problems = text_contract.label_declaration_problems(html)
    check("a declaration %s is named" % name, any(fragment in p for p in problems), problems)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "source.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(html)
        try:
            structure_repair._declared_list_items(types.SimpleNamespace(SOURCE_HTML=path), text_contract, AS_WRITTEN)
            stopped = ""
        except SystemExit as exc:
            stopped = str(exc)
    check("...and it stops the build (%s)" % name, fragment in stopped, stopped)
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "source.html")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("<ol>%s</ol>" % good)
    read_back = structure_repair._declared_list_items(types.SimpleNamespace(SOURCE_HTML=path), text_contract, AS_WRITTEN)
check("the real reader of the source returns the sound declarations",
      [(i["label"], i["body"]) for i in read_back] == [(("١",), ("نص", "واحد"))], read_back)
check("a sound declaration is not a problem", text_contract.label_declaration_problems("<ol>%s</ol>" % good) == [])
check("«١»، «2.» and «(٣)» are numbers, a bullet and a letter are not",
      [text_contract.is_number_label(x) for x in ("١", "2.", "(٣)", "•", "أ")] == [True, True, True, False, False])

# HTML lets </li> be left out: the items, their labels and their declarations are all still there
for name, html in (("a new <li> closes the open one", "<ol><li><span data-list-label>١</span> أ<li><span data-list-label>٢</span> ب</ol>"),
                   ("the end of the list closes it", "<ul><li><span data-list-label>١</span> أ<li><span data-list-label>٢</span> ب</ul>"),
                   ("the end of the document closes it", "<ol><li><span data-list-label>١</span> أ<li><span data-list-label>٢</span> ب")):
    got = [(i["label"], i["body"]) for i in items(html)]
    check("unclosed list items are read, each with its own words only: %s" % name,
          got == [(("١",), ("أ",)), (("٢",), ("ب",))], got)
inner = items("<ul><li>خارجي<ul><li>داخلي</li></ul></li></ul>")
check("a nested list's <li> does not close the outer one", [i["body"] for i in inner] == [("خارجي", "داخلي"), ("داخلي",)],
      [i["body"] for i in inner])

templated = items("<ul><li>أ<template><li>ب</li></template> ج</li></ul>")
check("a <li> inside a <template> does not close the item around it", templated[0]["body"] == ("أ", "ب", "ج"),
      [i["body"] for i in templated])

# /Decimal reaches the list through a wrapper (Chrome: /L → /Div → /LI)
_pdf, wrapped = build([("١", "نص واحد")], "<ol>%s</ol>" % good, wrap=True)
entries = [str(e.get("/ListNumbering")) for e in wrapped.get("/A", []) if str(e.get("/O")) == "/List"]
check("a wrapped item still numbers its list", entries == ["/Decimal"], entries)

nested = items("<ul>%s</ul>" % li("١", "خارجي<ul>%s</ul>" % li("٢", "داخلي")))
check("a nested item's number is its own, and body text of the outer one",
      [(i["label"], i["body"]) for i in nested] == [(("١",), ("خارجي", "٢", "داخلي")), (("٢",), ("داخلي",))],
      [(i["label"], i["body"]) for i in nested])

# A word that ENDS in a mark. The tree holds a block in drawing order, so the mark stands before its letter
# («رّ» is read back as shadda, reh, meem): the word matcher cannot start a word there and dropped it, and a sound
# item stopped the build (measured: 7 of 8 items on a page of such words).
for name, word in (("shadda", "مرّ"), ("fatha", "كتبَ"), ("damma", "يكتبُ"), ("kasra", "الكتابِ"),
                   ("sukun", "لمْ"), ("fathatan", "مساءً"), ("dammatan", "كتابٌ"), ("kasratan", "كتابٍ"),
                   ("hamza then dammatan", "شيءٌ"), ("shadda and damma", "يمرُّ"), ("dagger alif", "سجىٰ"),
                   ("composed hamza and fatha", "قرأَ")):
    source = "<ol>%s</ol>" % li("١", "نص " + word)
    drawn = "\u200f" + unicodedata.normalize("NFD", "نص " + word)[::-1]
    check("an item ending in %s is built from its drawing order" % name,
          stops([("١", drawn)], source) == "", stops([("١", drawn)], source))
    bare = unicodedata.normalize("NFD", "نص " + word)
    marks = [i for i, ch in enumerate(bare) if unicodedata.category(ch) == "Mn"]
    lost = bare[:marks[-1]] + bare[marks[-1] + 1:]
    check("...and the same item without that mark is still refused (%s)" % name,
          "no /Lbl built" in stops([("١", "\u200f" + lost[::-1])], source))
    check("...and without one letter too (%s)" % name,
          "no /Lbl built" in stops([("١", "\u200f" + bare[1:][::-1])], source))

if fails:
    print("\nLIST LABELS FAILED — %s" % fails)
    raise SystemExit(1)
print("\nLIST LABELS PASSED — a declared label is built or the build says which one was not")
