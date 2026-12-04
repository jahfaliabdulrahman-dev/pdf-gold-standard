"""Re-measure N — the number of lines the A4 template holds on one page.

    python3 scripts/invoice_n_measure.py

Renders the corpus's simplified invoice body with 6..12 lines, each in two shapes (a one-line description
and a three-line one), and reports the page count of the RAW Chrome output — before postprocess, because the
question is about the paper, not about the metadata. N is the smaller of the two maxima.

The script asserts nothing: it prints the table the comment in `pdf_gold/invoice/limits.py` cites, so a
future change to the template can be re-measured instead of re-guessed.
"""
from __future__ import annotations

import os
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
    is supposed to find. The lift is local to this process and is set back by nothing else.
    """
    import pdf_gold.invoice.parse as parse_module

    parse_module.MAX_LINES = max(parse_module.MAX_LINES, count)
    base = open(CORPUS, encoding="utf-8").read()
    start = base.index("<cac:InvoiceLine>")
    end = base.index("</cac:InvoiceLine>") + len("</cac:InvoiceLine>")
    line = base[start:end]
    if description:
        line = line.replace("خدمة | Service", description)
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
    print(f"\nN = min({one_max}, {three_max}) = {min(one_max, three_max)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
