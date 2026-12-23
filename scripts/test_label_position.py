#!/usr/bin/env python3
"""Controls for scripts/label_position.py — a declared list number never lands inside its own sentence.

Usage: python3 scripts/test_label_position.py report.pdf      (needs CHROME_PATH and the required readers)

Part 1: synthetic pages — every status, both directions of the declared list, and a reader that glues the
number to a word. Part 2, on the BUILT report: it passes; the same report rebuilt WITHOUT the line-end
placement (`LINE_END_SPACE_SAME_BASELINE`, fix_text_layer.space_wrapped_lines) fails on exactly the ten
positions that round measured — five in MuPDF, five in pdf.js. A check that cannot name them is not guarding.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path[:0] = [HERE, PROJ]

import label_position as lp  # noqa: E402
import spec_loader  # noqa: E402
from conformance import readers  # noqa: E402
from render_markup import rendered_markup  # noqa: E402

#: the declared positions may only disappear: raising one of these is a reviewer's written decision
CEILING = {"report_spec": 5, "report_print_spec": 5, "nav_spec": 8}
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


def status(text):
    return lp.measure(MARKUP, {"r": [text]})[0]["status"]


check("number before its sentence is outside", status(page(before="٢")) == "outside", status(page(before="٢")))
check("number after its sentence is outside", status(page(after="٢")) == "outside", status(page(after="٢")))
check("number between two words of its sentence is inside", status(page(middle="٢")) == "inside")
check("a number glued to a word inside the sentence is still seen", status(page(middle="٢" + "تم")) == "inside")
check("a number that vanished is not a pass", status(page()) == "missing", status(page()))
check("a sentence that cannot be located is not a pass", status("٢ نص آخر لا يشبهه") == "unlocated")
glued = lp.page_words("١تسلسل وبياناتsRGB")
check("glued digit and Latin runs are split", glued == ["١", "تسلسل", "وبيانات", "sRGB"], glued)

inside_rows = lp.measure(MARKUP, {"r": [page(middle="٢")]})
declared = [{key: inside_rows[0][key] for key in ("reader", "page", "label", "item")}]
check("an undeclared inside position fails", any("inside its own sentence" in p
                                                  for p in lp.problems(inside_rows, [])))
check("a declared inside position passes", lp.problems(inside_rows, declared) == [])
check("a declared position that no longer occurs fails",
      any("no longer occurs" in p for p in lp.problems(lp.measure(MARKUP, {"r": [page(before="٢")]}), declared)))
check("one declaration does not cover two identical positions",
      any("inside its own sentence" in p for p in lp.problems(inside_rows * 2, declared)))

for spec_name, ceiling in CEILING.items():
    count = len(lp.declared_limits(spec_name))
    check("declared positions of %s do not exceed %d" % (spec_name, ceiling), count <= ceiling, count)

# --- the built document ---------------------------------------------------------------------------------
if len(sys.argv) < 2:
    print("\nLABEL POSITION FAILED — pass the built report.pdf; without it nothing real was measured")
    raise SystemExit(1)
built = os.path.abspath(sys.argv[1])
spec = spec_loader.load("report_spec")
with open(os.path.join(PROJ, spec.SOURCE_HTML), encoding="utf-8") as handle:
    markup = rendered_markup(spec, handle.read(), PROJ)
REQUIRED = ("pdfium", "mupdf", "poppler", "pdfjs")


def rows_of(path):
    return lp.measure(markup, {n: readers.load(n).pages_many([path])[0] for n in REQUIRED})


healthy = lp.problems(rows_of(built), lp.declared_limits("report_spec"))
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
        rows = rows_of(broken)
        known = {(r["reader"], r["page"], r["label"]) for r in lp.declared_limits("report_spec")}
        new = {(r["reader"], r["page"], r["label"]) for r in rows if r["status"] == "inside"} - known
        check("mutation: without the line-end placement exactly the ten measured positions appear",
              new == BROKEN, "extra %s · missing %s" % (sorted(new - BROKEN), sorted(BROKEN - new)))
        check("mutation: the check fails on that build",
              any("inside its own sentence" in p
                  for p in lp.problems(rows, lp.declared_limits("report_spec"))))

if fails:
    print("\nLABEL POSITION FAILED — %s" % fails)
    raise SystemExit(1)
print("\nLABEL POSITION PASSED — the built report is clean and the unfixed build is caught by name")
