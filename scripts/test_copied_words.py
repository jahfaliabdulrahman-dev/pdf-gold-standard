#!/usr/bin/env python3
"""copied-words bites: every planted join and cut is found, and a declaration cannot hide a new one.

Usage: PDF_SPEC=report_spec python3 scripts/test_copied_words.py report.pdf

Planting is done on the real words of the built document, one defect at a time: in every page of every required
reader, each pair of neighbouring words is pasted together, and each word of two or more characters is cut in
two. PDFium's result must be complete (every plant found): it is the reader the gate holds to zero. The other
readers' counts are printed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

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
        check("the strict reader names %s" % name,
              found == ["recombined"] and cw.page_findings(source_words, cw.keys(read)) == [], found)
    found = [kind for kind, _words in cw.page_findings(source_words, source_words + source_words[:1], strict=True)]
    check("the strict reader's word count catches a word copied twice", found == ["count"], found)
    try:
        cw.compare_pages(["أ"], ["أ", "ب"])
        check("a page count that differs is refused", False)
    except ValueError:
        check("a page count that differs is refused", True)


def cancellations() -> None:
    """A join and a cut on one page can hand each other the very words the other lost."""
    source = cw.keys("ذهب في الصباح ثم عاد فيما بعد")
    got = [kind for kind, _words in cw.page_findings(source, cw.keys("ذهب فيالصباح ثم عاد في ما بعد"), strict=True)]
    check("a join and a cut that cancel each other's words are still named", "recombined" in got, got)
    swapped = cw.compare_pages(["ذهب احمد", "جاء خالد"], ["ذهب خالد", "جاء احمد"], strict=True)
    check("words swapped between two pages are named", [kind for _page, kind, _words in swapped] == ["recombined"] * 2,
          swapped)
    check("one word read with its letters in another order, alone, is not a finding",
          cw.page_findings(cw.keys("ثم pdf.js هنا"), cw.keys("ثم jspdf هنا"), strict=True) == [])


def arabic_orders() -> None:
    """An Arabic word's letters in another order are another word; a Latin or numbered run is read in another order."""
    for other in ("عمل", "معل"):
        got = [kind for kind, _words in cw.page_findings(cw.keys("هذا علم نافع"), cw.keys("هذا %s نافع" % other),
                                                          strict=True)]
        check("«علم» copied as «%s» is not the same word" % other, got == ["recombined"], got)
    got = [kind for kind, _words in cw.page_findings(cw.keys("هذا عَلِمَ نافع"), cw.keys("هذا عَمِلَ نافع"), strict=True)]
    check("a vocalised word too: «عَلِمَ» copied as «عَمِلَ»", got == ["recombined"], got)
    for source, other in (("علم2", "عمل2"), ("علم(2)", "عمل(2)"), ("علم٢", "معل٢")):
        got = [kind for kind, _words in cw.page_findings(cw.keys("هذا %s نافع" % source), cw.keys("هذا %s نافع" % other),
                                                          strict=True)]
        check("a number written onto an Arabic word does not excuse it: «%s» copied «%s»" % (source, other),
              got == ["recombined"], got)
    check("a run with a Latin letter in it, or of digits alone, may still be read in another order",
          cw.page_findings(cw.keys("هذا PDF/UA نافع"), cw.keys("هذا UA/PDF نافع"), strict=True) == []
          and cw.page_findings(cw.keys("هذا 146 نافع"), cw.keys("هذا 641 نافع"), strict=True) == [])
    check("the documented limit: a one-word Latin name is excused even with a prefix on it",
          cw.page_findings(cw.keys("هذا وPDF/UA نافع"), cw.keys("هذا وUA/PDF نافع"), strict=True) == [])


BUG = "https://issues.chromium.org/issues/593531962"
#: the guide's two places, as the gate words them (the owner's decision of 2026-12-24)
P7 = "146 540 بـEPUBCheck وAce → Ace EPUBCheck بـ540 و146"
P13 = "146 وAce → Ace و146"


def reader_defects() -> None:
    """A PDFium finding may be declared in one narrow class only — `reader_defect` — and nothing hides behind it."""
    seven = {"reader": "pdfium", "page": 7, "kind": "recombined", "words": P7}
    thirteen = dict(seven, page=13, words=P13)
    limits = {"positions": [], "boundary": {}, "reader_defect": [dict(seven, bug=BUG), dict(thirteen, bug=BUG)]}
    measured = set(gate.REQUIRED_READERS)
    out = gate.problems([seven, thirteen], limits, measured)
    check("the two declared reader defects do not stop the build", out == [], out)
    said = gate.warnings([seven, thirteen], limits)
    check("each is said out loud, as a reader's defect declared and not accepted, with its bug link",
          len(said) == 2 and all("reader defect" in w and "NOT accepted" in w and BUG in w for w in said), said)
    out = gate.problems([seven, thirteen, dict(seven, page=9)], limits, measured)
    check("a third recombined that nobody declared fails the build, and only it",
          len(out) == 1 and out[0].startswith("pdfium p9 recombined"), out)
    out = gate.problems([seven, seven, thirteen], limits, measured)
    check("one declaration does not cover two findings", len(out) == 1 and out[0].startswith("pdfium p7 "), out)
    out = gate.problems([thirteen], limits, measured)
    check("a declared reader defect that no longer occurs is refused",
          len(out) == 1 and "reader defect no longer occurs, remove it" in out[0], out)

    # one word of page 7 read differently, through the real comparison: the declaration no longer matches
    source = "مفحوصة بـEPUBCheck 5.4.0 ثم وAce 1.4.6 هنا"
    read = "مفحوصة بـ5.4.0 EPUBCheck ثم و1.4.6 Ace هنا"
    only_seven = dict(limits, reader_defect=[dict(seven, bug=BUG)])

    def of(page_read):
        return gate.measure(["."] * 6 + [source], {"pdfium": ["."] * 6 + [page_read]})

    out = gate.problems(of(read), only_seven, {"pdfium"})
    check("page 7 as PDFium reads it today is exactly the declared place", out == [], (of(read), out))
    out = gate.problems(of(read.replace("هنا", "هناك")), only_seven, {"pdfium"})
    check("one word changed on page 7 fails: the new reading is undeclared and the old declaration is stale",
          len(out) == 2 and any(p.startswith("pdfium p7 recombined") for p in out)
          and any("no longer occurs" in p for p in out), out)

    for kind in ("glued", "split", "moved", "count", "boundary"):
        row = dict(seven, kind=kind)
        out = gate.problems([row], dict(limits, reader_defect=[dict(row, bug=BUG)]), measured)
        check("a PDFium %s finding cannot be declared as a reader defect" % kind,
              any("takes a pdfium recombined only" in p for p in out)
              and any(p.startswith("pdfium p7 %s" % kind) for p in out), out)
    row = dict(seven, reader="mupdf")
    out = gate.problems([row], dict(limits, reader_defect=[dict(row, bug=BUG)]), measured)
    check("another reader cannot be declared there",
          any("takes a pdfium recombined only" in p for p in out) and any("not declared: mupdf" in p for p in out), out)
    for without in ({}, {"bug": ""}, {"bug": "593531962"}, {"bug": "https://"}, {"bug": "https://issues.chromium.org"},
                    {"bug": "https://issues.chromium.org/\u0661\u0662"}):
        out = gate.problems([seven], dict(limits, reader_defect=[dict(seven, **without)]), measured)
        check("an entry without its bug link is refused, and the finding still fails (%r)" % (without,),
              any("`bug`" in p for p in out) and any(p.startswith("pdfium p7 recombined") for p in out), out)

    with open(gate.LIMITS_PATH, encoding="utf-8") as handle:
        committed = json.load(handle)
    listed = sorted((spec, row["reader"], row["page"], row["kind"], row["words"], row["bug"])
                    for spec, entry in committed.items() if isinstance(entry, dict)
                    for row in entry.get("reader_defect", []))
    check("the committed declaration holds these two places of the guide and no other",
          listed == [("nav_spec", "pdfium", 7, "recombined", P7, BUG),
                     ("nav_spec", "pdfium", 13, "recombined", P13, BUG)], listed)


def edge_rule() -> None:
    """`separate_abutting` on the shapes of real markup: a word written across two elements stays one word."""
    join = gate.EDGE.join
    for left, right in (("وبال", "تالي"), ("وب", "الرابط"), ("ول", "ذلك"), ("وس", "يتم"), ("مكتب", "ة"),
                        ("مهندس", "ون"), ("المهندس", "ون"), ("أخبر", "ني"), ("م", "حمد"), ("كتاب", "هم"),
                        ("بـ", "نص"), ("و", "نسبة")):
        got = gate.separate_abutting(join((left, right)))
        check("one word across two elements: %s|%s" % (left, right), got == left + right, got)
    for left, right in (("الصحيح", "مقابل"), ("الجدول:", "أكبر"), ("الصحيح", "كما"), ("بالملف", "هم"),
                        ("الملف", "تم"), ("كتب", "الطالب")):
        got = gate.separate_abutting(join((left, right)))
        check("two words with the space left out: %s|%s" % (left, right), got == left + " " + right, got)


def source_boundaries() -> None:
    """Two Arabic words that touch at an element edge are two words whose space was left out (the owner's file E:
    «<b>…الصحيح</b>مقابل» and «<b>…الجدول:</b>أكبر»). What Arabic writes onto its neighbour stays joined."""
    markup = ('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"></head><body><div class="page">'
              '<p>نسبة <b>الكلمات الصحيح</b>مقابل المصدر. <b>كيف نقرأ الجدول:</b>أكبر مكسب، و<b>نسبة</b> '
              'و<bdi>Ace</bdi> بـ<b>نص</b> <b>كتاب</b>ها.</p></div></body></html>')
    words = cw.keys(gate.laid_out_pages(markup)[0])
    check("two Arabic words touching at an element edge are two words of the source",
          all(word in words for word in ("الصحيح", "مقابل", "الجدول", "أكبر")), words)
    check("a proclitic, an attached pronoun and a Latin name stay joined to their element",
          all(word in words for word in ("ونسبة", "وAce", "بـنص", "كتابها")), words)
    pasted = [kind for kind, _words in cw.page_findings(words, cw.keys(
        "نسبة الكلمات الصحيحمقابل المصدر كيف نقرأ الجدول:أكبر مكسب ونسبة وAce بـنص كتابها"), strict=True)]
    check("so the pasted copy of that page fails the strict reader", pasted == ["glued", "glued"], pasted)


def command_fails(built: str, spec) -> None:
    """The command itself, not only its functions: a declaration with one row missing must exit 1 and name it."""
    with open(gate.LIMITS_PATH, encoding="utf-8") as handle:
        limits = json.load(handle)
    dropped = limits[spec.__name__]["positions"].pop()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "limits.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(limits, handle, ensure_ascii=False)
        run = subprocess.run([sys.executable, os.path.join(HERE, "copied_words.py"), built, "--spec", spec.__name__,
                              "--limits", path], capture_output=True, text=True, timeout=600)
    check("the command exits 1 when a position is not declared, and names it",
          run.returncode == 1 and dropped["words"] in run.stdout, (run.returncode, run.stdout[-300:], run.stderr[-300:]))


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
    cancellations()
    arabic_orders()
    reader_defects()
    edge_rule()
    source_boundaries()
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
    command_fails(built, spec)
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
