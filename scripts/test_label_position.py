#!/usr/bin/env python3
"""Controls for scripts/label_position.py — a declared list number never lands inside its own sentence.

Usage: python3 scripts/test_label_position.py report.pdf      (needs CHROME_PATH and the required readers)

Part 1: synthetic pages — every status and the reason `problems()` gives for it, both directions of the
declared list, and the traps a shortest window falls into. Part 2, on the BUILT report: it passes; the same
report rebuilt WITHOUT the line-end placement (`LINE_END_SPACE_SAME_BASELINE`,
fix_text_layer.space_wrapped_lines) fails on exactly the ten positions that round measured — five in MuPDF,
five in pdf.js — and the gate's own command line says so. Part 3: the gate's command line also refuses the
built report once ListNumbering is deleted from it.
"""
import os
import subprocess
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import label_position as lp  # noqa: E402
import screen_reader  # noqa: E402
import spec_loader  # noqa: E402
from conformance import readers  # noqa: E402
from render_markup import rendered_markup  # noqa: E402
import pikepdf  # noqa: E402

#: the declared positions, one by one: they may only disappear. A new or different one needs the reviewer's
#: written decision, and then this set changes with it, in the same diff.
_PDFIUM = Counter([("pdfium", 5, "٣", "ليس كل الحروف العطب"), ("pdfium", 8, "١", "الرسم لا يُمس المقارنة"),
                   ("pdfium", 8, "٢", "النسخة المخفية تُخفي ولا"), ("pdfium", 9, "٢", "العرض ليس تفصيلًا PDF"),
                   ("pdfium", 11, "٢", "ما بقي مفتوحًا pdf")])
_GUIDE = {"١": "الأصالة قبل الزخرفة اتجاه", "٢": "الحقيقة بالقياس لا بالانطباع", "٣": "مصدر واحد للحقيقة مواصفات",
          "٤": "محرك مثبت ونتائج حتمية"}
ALLOWED = {"report_spec": _PDFIUM, "report_print_spec": _PDFIUM,
           "nav_spec": Counter((reader, 5, label, item) for reader in ("mupdf", "pdfjs")
                               for label, item in _GUIDE.items())}


def beyond(limits, allowed):
    """Declared entries the accepted set does not hold — a second copy of an accepted one is one of them."""
    return Counter((r["reader"], r["page"], r["label"], r["item"]) for r in limits) - allowed
#: what the unfixed build does (reviewer's measurement on PR #104, reproduced on macOS)
BROKEN = {(reader, page, label) for reader in ("mupdf", "pdfjs")
          for page, label in ((5, "٢"), (9, "١"), (9, "٢"), (11, "١"), (11, "٢"))}

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


BODY = "القارئ يعكس المجموعة فيصل الأتمتة إلى الحافظة والشكل أمامك صحيح".split()
MARKUP = '<ol><li><span data-list-label>٢</span> %s</li></ol>' % " ".join(BODY)


def page(before="", middle="", after=""):
    half = len(BODY) // 2
    return " ".join(x for x in ["مقدمة", before, " ".join(BODY[:half]), middle, " ".join(BODY[half:]), after,
                                "خاتمة"] if x)


def rows(*texts, markup=MARKUP, reader="r"):
    return lp.measure(markup, {reader: list(texts)})


def status(text, markup=MARKUP):
    return rows(text, markup=markup)[0]["status"]


def says(rows_, limits, fragment, measured=("r",)):
    return any(fragment in problem for problem in lp.problems(rows_, limits, set(measured)))


check("number before its sentence is outside", status(page(before="٢")) == "outside", status(page(before="٢")))
check("number after its sentence is outside", status(page(after="٢")) == "outside", status(page(after="٢")))
check("number between two words of its sentence is inside", status(page(middle="٢")) == "inside")
check("a number glued to a word inside the sentence is still seen", status(page(middle="٢" + "تم")) == "inside")
check("a number that vanished is missing, and that is a problem",
      status(page()) == "missing" and says(rows(page()), [], "missing: "), status(page()))
check("a sentence that cannot be located is a problem",
      status("٢ نص آخر لا يشبهه") == "unlocated" and says(rows("٢ نص آخر لا يشبهه"), [], "unlocated: "))
glued = lp.page_words("١تسلسل وبياناتsRGB")
check("glued digit and Latin runs are split", glued == ["١", "تسلسل", "وبيانات", "sRGB"], glued)

# the traps of a shortest window: a repeated first word, a split word at the edge, two identical sentences
REPEAT = '<ol><li><span data-list-label>٢</span> لا نكسر قارئا لنصلح آخر</li></ol>'
check("a repeated word after the sentence does not hide a number inside it",
      status("لا ٢ نكسر قارئا لنصلح آخر لا شيء", REPEAT) == "inside")
SPLIT = '<ol><li><span data-list-label>٢</span> الحقيقة تقاس ولا تقال أبدا</li></ol>'
check("a number after a split first word is inside", status("الحق يقة ٢ تقاس ولا تقال أبدا", SPLIT) == "inside")
check("a number between the two halves of a word is inside", status("الحق ٢ يقة تقاس ولا تقال أبدا", SPLIT) == "inside")
check("a number between the halves of the LAST word is inside",
      status("الحقيقة تقاس ولا تقال أب ٢ دا", SPLIT) == "inside", status("الحقيقة تقاس ولا تقال أب ٢ دا", SPLIT))
far = "الحق ٢ يقة تقاس ولا تقال أبدا سطر آخر كلام كلام كلام كلام كلام كلام كلام ٢ الحقيقة تقاس ولا تقال أبدا"
check("a clean copy does not answer for the copy the number split", status(far, SPLIT) == "inside", status(far, SPLIT))
check("a split word alone does not accuse a number outside", status("٢ الحق يقة تقاس ولا تقال أبدا", SPLIT) == "outside")
# measured on report p8 (pdf.js): the number opens its line, and the line above ends with a word the sentence
# also holds further on — a window stretched back to it would call this number «inside»
EARLIER = '<ol><li><span data-list-label>٢</span> حبر شفاف وضع الرسم بنفس الحدود</li></ol>'
check("a word of the sentence found on the line above does not pull the number inside",
      status("المقارنة على الرسم ٢ بنفس الحدود وضع الرسم حبر شفاف", EARLIER) == "outside",
      status("المقارنة على الرسم ٢ بنفس الحدود وضع الرسم حبر شفاف", EARLIER))
TWINS = "<ol>%s%s</ol>" % (('<li><span data-list-label>٢</span> %s</li>' % " ".join(BODY),) * 2)
twins = rows(page(before="٢"), page(middle="٢"), markup=TWINS)
check("two items with the same sentence are judged on two different places, each on its own",
      [(row["page"], row["status"]) for row in twins] == [(1, "outside"), (2, "inside")],
      [(row["page"], row["status"]) for row in twins])
quoted = status(page(before="٢") + " فقرة أخرى تنقل الجملة " + page(middle="٢"))
check("a clean copy of the sentence quoted elsewhere does not answer for the item", quoted == "inside", quoted)
apart = status("الحق ٢ يقة سطر آخر كلام كلام كلام كلام كلام كلام كلام ٢ الحقيقة تقاس ولا تقال أبدا", SPLIT)
check("a number between the halves of a split word ELSEWHERE does not accuse the sentence", apart == "outside", apart)
TEN = '<ol><li><span data-list-label>١٠</span> %s</li></ol>' % " ".join(BODY)
check("MuPDF's reversed two-digit number is judged by its place",
      rows(page(before="٠١"), markup=TEN, reader="mupdf")[0]["status"] == "outside"
      and rows(page(middle="٠١"), markup=TEN, reader="mupdf")[0]["status"] == "inside")
check("...and only MuPDF's: another reader's «٠١» is not the number «١٠»",
      rows(page(before="٠١"), markup=TEN, reader="pdfium")[0]["status"] == "missing")
same = MARKUP + "<p>مقدمة</p>"
two = lp.measure(same, {"a": [page(before="٢") + " ٢"], "b": [page() + " ٢"]})
check("a copy of the number elsewhere does not hide one lost by a reader",
      {row["reader"]: row["status"] for row in two} == {"a": "outside", "b": "missing"},
      {row["reader"]: row["status"] for row in two})
check("a labelled item with no sentence is not a false failure",
      lp.measure('<ul><li><span data-list-label>١</span></li></ul>', {"r": ["١"]}) == [])

inside_rows = rows(page(middle="٢"))
declared = [{key: inside_rows[0][key] for key in ("reader", "page", "label", "item")}]
check("an undeclared inside position fails", says(inside_rows, [], "inside its own sentence"))
check("a declared inside position passes", lp.problems(inside_rows, declared, {"r"}) == [])
check("a declared position that no longer occurs fails",
      says(rows(page(before="٢")), declared, "no longer occurs"))
check("a source with no labelled item does not keep its declarations", says([], declared, "no longer occurs"))
check("a declaration naming a reader that did not run fails", says([], declared, "was not measured", measured=()))
for field, other in (("page", 9), ("item", "جملة أخرى"), ("label", "٣"), ("reader", "s")):
    check("a declaration for another %s does not cover this position" % field,
          says(inside_rows, [{**declared[0], field: other}], "inside its own sentence", measured=("r", "s")))
check("one declaration does not cover two identical positions",
      says(inside_rows * 2, declared, "inside its own sentence"))

for spec_name, allowed in ALLOWED.items():
    listed = lp.declared_limits(spec_name)
    check("declared positions of %s are within the accepted set" % spec_name, not beyond(listed, allowed),
          sorted(beyond(listed, allowed)))
    accepted = [dict(zip(("reader", "page", "label", "item"), key)) for key in allowed.elements()]
    check("mutation: a second copy of an accepted position of %s is refused" % spec_name,
          bool(beyond(accepted + accepted[:1], allowed)))

# --- the built document ---------------------------------------------------------------------------------
if len(sys.argv) < 2:
    print("\nLABEL POSITION FAILED — pass the built report.pdf; without it nothing real was measured")
    raise SystemExit(1)
built = os.path.abspath(sys.argv[1])
spec = spec_loader.load("report_spec")
with open(os.path.join(PROJ, spec.SOURCE_HTML), encoding="utf-8") as handle:
    markup = rendered_markup(spec, handle.read(), PROJ)
REQUIRED = screen_reader.REQUIRED_READERS


def rows_of(path):
    return lp.measure(markup, {n: readers.load(n).pages_many([path])[0] for n in REQUIRED})


def gate(path):
    """The gate's own command line: what CI reads."""
    run = subprocess.run([sys.executable, os.path.join(HERE, "screen_reader.py"), path], cwd=PROJ,
                         capture_output=True, text=True, timeout=900, env={**os.environ, "PDF_SPEC": "report_spec"})
    return run.returncode, run.stdout


# the reason for REVERSES_DIGITS, checked on the built report: the day MuPDF copies numbers straight, this fails.
# It compares every number with PDFium's, so no figure the report prints (the gate's check count) is baked in.
def _numbers(reader):
    return Counter(lp.ARABIC_NUMBER.findall(" ".join(readers.load(reader).pages_many([built])[0])))


_straight, _mupdf = _numbers("pdfium"), _numbers("mupdf")
check("MuPDF still copies every multi-digit number reversed — the digits must still be turned back",
      _mupdf == Counter({number[::-1]: count for number, count in _straight.items()}) and _mupdf != _straight,
      (sorted((_mupdf - _straight).elements())[:4], sorted((_straight - _mupdf).elements())[:4]))

healthy = lp.problems(rows_of(built), lp.declared_limits("report_spec"), set(REQUIRED))
check("the built report passes", not healthy, healthy[:4])

with tempfile.TemporaryDirectory(prefix="label-mutation-") as tmp:
    broken = os.path.join(tmp, "report.pdf")
    # the same build with the one declaration off: the spec module is imported first, so build.py gets it
    code = ("import runpy, sys; sys.path.insert(0, %r); import report_spec\n"
            "report_spec.LINE_END_SPACE_SAME_BASELINE = False\n"
            "sys.argv = ['build.py', %r, %r, '--fast']\n"
            "runpy.run_path(%r, run_name='__main__')"
            % (PROJ, os.path.join(PROJ, spec.SOURCE_HTML), broken, os.path.join(PROJ, "build.py")))
    run = subprocess.run([sys.executable, "-c", code], cwd=PROJ, capture_output=True, text=True, timeout=900,
                         env={**os.environ, "PDF_SPEC": "report_spec"})
    check("the unfixed report builds", run.returncode == 0 and os.path.exists(broken),
          (run.stderr or run.stdout)[-400:])
    if os.path.exists(broken):
        found = rows_of(broken)
        known = {(r["reader"], r["page"], r["label"]) for r in lp.declared_limits("report_spec")}
        new = {(r["reader"], r["page"], r["label"]) for r in found if r["status"] == "inside"} - known
        check("mutation: without the line-end placement exactly the ten measured positions appear",
              new == BROKEN, "extra %s · missing %s" % (sorted(new - BROKEN), sorted(BROKEN - new)))
        code, out = gate(broken)
        check("mutation: the gate's command line fails that build on label-position",
              code != 0 and "FAIL label-position" in out, (code, out[-400:]))

    # part 3: the numbering rule is part of `roles`, on a real document
    unnumbered = os.path.join(tmp, "unnumbered.pdf")
    removed = 0
    with pikepdf.open(built) as pdf:
        for obj in pdf.objects:
            if isinstance(obj, pikepdf.Dictionary) and str(obj.get("/S", "")) == "/L" and "/A" in obj:
                attrs = obj["/A"]
                for entry in (attrs if isinstance(attrs, pikepdf.Array) else [attrs]):
                    if str(entry.get("/ListNumbering", "")) == "/Decimal":
                        del entry["/ListNumbering"]
                        removed += 1
        pdf.save(unnumbered)
    code, out = gate(unnumbered)
    check("mutation: deleting ListNumbering fails the gate's roles check",
          removed > 0 and code != 0 and "FAIL roles" in out and "ListNumbering" in out, (removed, code, out[-300:]))

if fails:
    print("\nLABEL POSITION FAILED — %s" % fails)
    raise SystemExit(1)
print("\nLABEL POSITION PASSED — the built report is clean and the unfixed build is caught by name")
