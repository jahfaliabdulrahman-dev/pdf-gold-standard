#!/usr/bin/env python3
"""`arabic-pdf-check words`: the pure comparison, the page split of the truth text, and the exit codes."""
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))

from arabic_pdf_check import cli  # noqa: E402
from conformance import readers  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" - " + str(detail) if detail and not ok else ""))
    if not ok:
        fails.append(name)


class Fake:
    def __init__(self, pages):
        self.pages = pages

    def pages_many(self, paths):
        return [list(self.pages) for _ in paths]


def run(truth, pages):
    real_available, real_load = readers.available, readers.load
    readers.available = lambda: ({"pdfium": Fake(pages)}, {"poppler": "absent"})
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "truth.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(truth)
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                code = cli.main(["words", "unused.pdf", "--truth", path])
        finally:
            readers.available, readers.load = real_available, real_load
    return code, out.getvalue()


code, out = run("القاعدة الصحيح مقابل\fصفحة ثانية\f", ["القاعدة الصحيح مقابل", "صفحة ثانية"])
check("clean pages pass", code == 0 and "pdfium: 0" in out, (code, out))
code, out = run("القاعدة الصحيح مقابل\fصفحة ثانية\f", ["القاعدة الصحيحمقابل", "صفحة ثانية"])
check("a pasted pair fails and is named with its page", code == 1 and "p1 glued «الصحيح + مقابل»" in out, (code, out))
code, out = run("كلمة برمزَي هنا", ["كلمة برمزَ ي هنا"])
check("without page breaks the document is compared as a whole", code == 1 and "split «برمزَي" in out, (code, out))
check("a reader that could not run is said to be unmeasured", "poppler: NOT MEASURED" in out, out)
code, out = run("الأولى\fالثانية\fالثالثة", ["الأولى", "الثانية"])
check("page breaks in the truth that do not match the document's pages are refused, not compared as a whole",
      code == 2 and "3 page(s)" in out, (code, out))
code = cli.main(["words", "unused.pdf", "--truth", "/nonexistent/truth.txt"])
check("an unreadable truth file is refused", code == 2, code)

if fails:
    print("\nWORDS COMMAND FAILED — %s" % fails)
    raise SystemExit(1)
print("\nWORDS COMMAND PASSED")
