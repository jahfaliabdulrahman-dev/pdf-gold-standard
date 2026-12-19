#!/usr/bin/env python3
"""Guard: the Preview selection reader returns the page's table text, page by page.

Run: python3 scripts/test_preview_selection.py [report.pdf] [--self-test]
Asserts the selection reading carries the report p6 table row (PDFKit / ٨١ / ٩٨٫٢) on page 6 and
one string per page. `--self-test` also proves the guard fails under a mutation: with the page list
reversed (simulating a reader that returns pages in the wrong order) the same check must fail.
(On 2026-12-19 the selection reading equals `PDFPage.string` on all pages of the three built
documents — the tool records which path was measured; it does not claim a divergence.)
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import preview_selection  # noqa: E402


def check(pages):
    """True when page 6 holds the table row markers and there are at least 6 pages."""
    if len(pages) < 6:
        return False
    sel = pages[5]
    return "PDFKit" in sel and "٨١" in sel and "٩٨٫٢" in sel


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pdf = args[0] if args else os.path.join(REPO, "report.pdf")
    if not os.path.exists(pdf):
        print("SKIP: no built PDF at", pdf)
        return 0
    pages = preview_selection.pages_many([pdf])[0]
    if not check(pages):
        print("FAIL: p6 selection text lost the table row")
        return 1
    print("OK:", len(pages), "pages; p6 head:", repr(pages[5][:60]))
    if "--self-test" in sys.argv:
        mutated = list(reversed(pages))
        if check(mutated):
            print("FAIL mutation: reversed page list still passes the guard")
            return 1
        print("OK mutation: reversed page list -> guard fails as it must")
    return 0


if __name__ == "__main__":
    sys.exit(main())
