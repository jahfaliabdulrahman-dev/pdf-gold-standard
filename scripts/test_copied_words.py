#!/usr/bin/env python3
"""copied-words bites: every planted join and cut is found, and a declaration cannot hide a new one.

Usage: PDF_SPEC=report_spec python3 scripts/test_copied_words.py report.pdf

Planting is done on the real words of the built document, one defect at a time: in every page of every required
reader, each pair of neighbouring words is pasted together, and each word of two or more characters is cut in
two. PDFium's result must be complete (every plant found): it is the reader the gate holds to zero. The other
readers' counts are printed.
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import copied_words as gate  # noqa: E402
import spec_loader  # noqa: E402
from conformance.checks import copied_words as cw  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail != "" and not ok else ""))
    if not ok:
        FAILS.append(name)


def kinds(source: str, read: str) -> list[str]:
    return [kind for kind, _words in cw.compare_words(cw.keys(source), cw.keys(read))]


def rules() -> None:
    check("two words pasted together", kinds("القاعدة الصحيح مقابل", "القاعدة الصحيحمقابل") == ["glued"])
    check("punctuation does not separate them: «الجدول:أكبر»", kinds("الجدول: أكبر", "الجدول:أكبر") == ["glued"])
    check("three words in one", kinds("a ب ج", "aبج") == ["glued"])
    check("a word cut in two", kinds("برمزَي", "برمزَ ي") == ["split"])
    check("a space moved inside two words", kinds("وMuPDF كائن", "و MuPDFكائن") == ["moved"])
    check("Arabic against Latin or a digit is a boundary join, counted apart",
          kinds("محرك Chrome ثم ١٢", "محركChrome ثم١٢") == ["boundary", "boundary"])
    check("a repeated word is judged by count", kinds("من من إلى", "منإلى من") == ["glued"])
    check("order alone is not a finding", kinds("قبل لا ل ا", "ا ل لا قبل") == [])
    check("letters written apart in the source are words («ل ا»)", kinds("ل ا لا", "لا ل ا") == [])
    check("direction controls and soft hyphens are not spaces",
          kinds("الصحيح مقابل", "الصحيح\u200f\u00admقابل".replace("m", "م")) == ["glued"])
    check("a lost word is not named by the word comparison", kinds("واحد اثنان", "واحد") == [])
    source_words = cw.keys("ثم pdf.js ثم كود")
    for read, name in (("ثم jspdfثم كود", "a join beside a word read in another order"),
                       ("ثم sj fdp ثم كود", "a cut of such a word")):
        found = [kind for kind, _words in cw.page_findings(source_words, cw.keys(read), strict=True)]
        check("the strict reader's word count catches %s" % name,
              found == ["count"] and cw.page_findings(source_words, cw.keys(read)) == [], found)
    try:
        cw.compare_pages(["أ"], ["أ", "ب"])
        check("a page count that differs is refused", False)
    except ValueError:
        check("a page count that differs is refused", True)


def declarations() -> None:
    row = {"reader": "mupdf", "page": 3, "kind": "glued", "words": "أ + ب"}
    listed = {"positions": [dict(row)], "boundary": {}}
    measured = set(gate.REQUIRED_READERS)
    check("a declared position of another reader passes", gate.problems([row], listed, measured) == [])
    check("an undeclared one fails", any("not declared" in p for p in gate.problems(
        [row], {"positions": [], "boundary": {}}, measured)))
    check("a declared position that no longer occurs fails",
          any("no longer occurs" in p for p in gate.problems([], listed, measured)))
    check("one declaration does not cover two", len(gate.problems([row, row], listed, measured)) == 1)
    warned = {"positions": [], "boundary": {}, "warn": [dict(row)]}
    check("a warned position does not stop the build, and is said out loud",
          gate.problems([row], warned, measured) == [] and len(gate.warnings([row], warned)) == 1
          and "NOT accepted" in gate.warnings([row], warned)[0])
    check("a warned position that no longer occurs fails, like a declared one",
          any("no longer occurs" in p for p in gate.problems([], warned, measured))
          and gate.warnings([], warned) == [])
    check("one warning does not cover two", len(gate.problems([row, row], warned, measured)) == 1)
    out = gate.problems([dict(row, reader="pdfium")],
                        {"positions": [], "boundary": {}, "warn": [dict(row, reader="pdfium")]}, measured)
    check("PDFium cannot be warned either", any("may not be declared" in p for p in out)
          and any(p.startswith("pdfium p3") for p in out), out)
    strict = dict(row, reader="pdfium")
    out = gate.problems([strict], {"positions": [strict], "boundary": {}}, measured)
    check("nothing may be declared for PDFium, and the finding still fails",
          any("may not be declared" in p for p in out) and any(p.startswith("pdfium p3") for p in out), out)
    boundary = dict(row, kind="boundary")
    check("a boundary join of PDFium fails like any other",
          gate.problems([dict(boundary, reader="pdfium")], {"positions": [], "boundary": {}}, measured) != [])
    for count, declared in ((1, 0), (0, 1), (2, 1)):
        out = gate.problems([boundary] * count, {"positions": [], "boundary": {"mupdf": declared}}, measured)
        check("a boundary count may not move (%d measured, %d declared)" % (count, declared), len(out) == 1, out)


def plant(source: list[list[str]], pages: list[list[str]], strict: bool) -> dict:
    """{planted kind: (planted, found)} over every neighbouring pair and every word of every page."""
    totals = {"joined": [0, 0], "cut": [0, 0]}
    for expected, read in zip(source, pages):
        before = len(cw.page_findings(expected, read, strict))
        for i in range(len(read) - 1):
            planted = read[:i] + [read[i] + read[i + 1]] + read[i + 2:]
            totals["joined"][0] += 1
            totals["joined"][1] += len(cw.page_findings(expected, planted, strict)) > before
        for i, word in enumerate(read):
            if len(word) < 2:
                continue
            half = len(word) // 2
            planted = read[:i] + [word[:half], word[half:]] + read[i + 1:]
            totals["cut"][0] += 1
            totals["cut"][1] += len(cw.page_findings(expected, planted, strict)) > before
    return {kind: tuple(value) for kind, value in totals.items()}


def main() -> int:
    rules()
    declarations()
    if len(sys.argv) < 2:
        print("\nCOPIED WORDS FAILED — pass the built report.pdf; without it nothing real was planted")
        return 1
    built = os.path.abspath(sys.argv[1])
    spec = spec_loader.load()
    source = gate.source_pages(spec)
    result = gate.evaluate(built, spec, source)
    check("the built document passes the gate", not result["problems"], result["problems"][:4])
    source_words = [cw.keys(page) for page in source]
    reader_pages, errors = gate.read_document(built)
    check("every required reader ran", not errors, errors)
    for name, pages in sorted(reader_pages.items()):
        found = plant(source_words, [cw.keys(page) for page in pages], name == gate.STRICT)
        print("     %s: %s" % (name, " · ".join("%s %d/%d found" % (kind, hit, total)
                                                for kind, (total, hit) in sorted(found.items()))))
        if name == gate.STRICT:
            for kind, (total, hit) in sorted(found.items()):
                check("PDFium: every planted %s word is found" % kind, total > 500 and hit == total,
                      "%d of %d" % (hit, total))
    if FAILS:
        print("\nCOPIED WORDS FAILED — %s" % FAILS)
        return 1
    print("\nCOPIED WORDS PASSED — planted joins and cuts are found, and no declaration can hide a new one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
