"""Re-measure N — the number of lines the A4 template holds on one page.

    python3 scripts/invoice_n_measure.py

Renders the corpus's simplified invoice body with 1..14 lines, each in two shapes (a one-line description
and a three-line one), and reports the page count of the RAW Chrome output — before postprocess, because the
question is about the paper, not about the metadata. TWO maxima are printed, because the template
has two: `MAX_LINES` (9, one-line descriptions) and the wrapped-description capacity (5).

The script asserts nothing: it prints the table the comment in `pdf_gold/invoice/limits.py` cites, so a
future change to the template can be re-measured instead of re-guessed.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import pikepdf  # noqa: E402

from conformance.adapters import chrome as chrome_adapter  # noqa: E402
from pdf_gold.invoice import html  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices", "simplified.xml")
THREE_LINE_DESCRIPTION = (
    "خدمة استشارية متخصصة في أنظمة الطاقة المتجددة والربط الكهربائي وإدارة الأحمال "
    "وتحليل الاستهلاك وتقارير الكفاءة السنوية للمنشآت الصناعية والتجارية"
)


def _pages(count: int, description: str | None) -> int:
    """Pages for a document carrying `count` lines.

    The product refuses more than `MAX_LINES` (`TOO_LONG_V1`) — that is the limit being measured, so the
    measurer has to lift it for the duration of its own run, or it could only ever confirm the number it
    is supposed to find. The lift is undone in `finally`: a module constant changed for a measurement and
    left changed is the same hazard as a global written by a test.
    """
    import pdf_gold.invoice.parse as parse_module

    previous, parse_module.MAX_LINES = parse_module.MAX_LINES, max(parse_module.MAX_LINES, count)
    try:
        return _pages_with(count, description)
    finally:
        parse_module.MAX_LINES = previous


def _pages_with(count: int, description: str | None) -> int:
    """The render itself, with the cap already lifted."""
    base = open(CORPUS, encoding="utf-8").read()
    start = base.index("<cac:InvoiceLine>")
    end = base.index("</cac:InvoiceLine>") + len("</cac:InvoiceLine>")
    line = base[start:end]
    if description:
        # replace the CONTENT of the line's Name element, not a guessed string: the old literal
        # "خدمة | Service" matched nothing in the corpus, so both shapes rendered the same line and the
        # "two shapes" in the number's justification were one measurement taken twice.
        guard = re.search(r"<cbc:Name>[^<]*</cbc:Name>", line)
        if guard is None:
            raise SystemExit("the corpus line carries no <cbc:Name>: the measurement would be a no-op")
        replaced = line.replace(guard.group(0), f"<cbc:Name>{description}</cbc:Name>")
        if replaced == line:
            raise SystemExit("the description replacement changed nothing: the measurement would be a no-op")
        line = replaced
    data = base.replace(base[start:end], "\n    ".join([line] * count)).encode()

    inv = parse_invoice(data)
    markup = html.render(inv)
    work = tempfile.mkdtemp(prefix="invoice-n-")
    src = os.path.join(work, "page.html")
    raw = os.path.join(work, "page.pdf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(markup)
    chrome, _version = chrome_adapter.chrome_bin()
    subprocess.run([chrome, *chrome_adapter.launch_args(), f"--user-data-dir={work}/profile",
                    f"--print-to-pdf={raw}", "file://" + src], check=True, capture_output=True)
    with pikepdf.open(raw) as pdf:
        return len(pdf.pages)


def main() -> int:
    """Scan upward until each shape stops fitting, and report BOTH maxima.

    The old loop started at 6 because N was 9; a template change that lowers N below 6 would have made
    it print `N = 0` and say nothing about where the break is. Starting at 1 costs a few extra renders
    and always names the boundary it measured.
    """
    rows, one_max, three_max = [], 0, 0
    for count in range(1, 15):
        one, three = _pages(count, None), _pages(count, THREE_LINE_DESCRIPTION)
        if one == 1:
            one_max = count
        if three == 1:
            three_max = count
        rows.append((count, one, three))
    for count, one, three in rows:
        print(f"lines={count:2d}  one-line-desc={one} page(s)  three-line-desc={three} page(s)")
    # Two maxima, not one: `MAX_LINES` is the nominal limit (one-line descriptions) and the second
    # number is the capacity when a description wraps. `render.build` counts the finished PDF's pages,
    # so neither number can be exceeded silently.
    print(f"\none-line descriptions: {one_max} lines per page"
          f"\nthree-line descriptions: {three_max} lines per page"
          f"\nthe template's MAX_LINES = 9, and the page gate refuses what overflows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
