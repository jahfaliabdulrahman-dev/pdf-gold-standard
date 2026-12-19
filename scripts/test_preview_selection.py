#!/usr/bin/env python3
"""Guard: the Preview selection reader returns the page's table text, page by page.

Run: python3 scripts/test_preview_selection.py [report.pdf]
Asserts the selection reading carries the report p6 table row (PDFKit / ٨١ / ٩٨٫٢) and one
string per page. (On 2026-12-19 this reading equals `PDFPage.string` on all pages of the three
built documents — the tool records which path was measured; it does not claim a divergence.)
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import preview_selection  # noqa: E402


def main() -> int:
    pdf = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "report.pdf")
    if not os.path.exists(pdf):
        print("SKIP: no built PDF at", pdf)
        return 0
    pages = preview_selection.pages_many([pdf])[0]
    assert len(pages) >= 6, f"expected >=6 pages, got {len(pages)}"
    sel = pages[5]
    assert "PDFKit" in sel and "٨١" in sel and "٩٨٫٢" in sel, "selection text lost the p6 table row"
    print("OK:", len(pages), "pages; p6 head:", repr(sel[:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
