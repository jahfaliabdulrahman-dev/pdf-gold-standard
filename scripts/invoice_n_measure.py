"""Re-measure N — the number of lines the A4 template holds on one page.

    python3 scripts/invoice_n_measure.py                                   # the invoice template
    python3 scripts/invoice_n_measure.py --note standard-credit-note       # the note template

Renders a corpus document with 1..14 lines, each in two shapes (a one-line description and a three-line
one), and reports the page count of the RAW Chrome output — before postprocess, because the question is
about the paper, not about the metadata. TWO maxima are printed per template, because each has two:
the nominal capacity (one-line descriptions) and the wrapped-description capacity.

`--note` measures the NOTE template, which prints two more key/value rows than an invoice (`BT-25` and
`KSA-10`) and therefore holds fewer lines. The two numbers are recorded in `pdf_gold/invoice/limits.py`
as `MAX_LINES`/`MAX_LINES_WRAPPED_DESCRIPTION` and `MAX_LINES_NOTE`/`MAX_LINES_NOTE_WRAPPED_DESCRIPTION`.

The script asserts nothing: it prints the table the comment in `limits.py` cites, so a future change to
the template can be re-measured instead of re-guessed.
"""
from __future__ import annotations

import argparse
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

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")
THREE_LINE_DESCRIPTION = (
    "خدمة استشارية متخصصة في أنظمة الطاقة المتجددة والربط الكهربائي وإدارة الأحمال "
    "وتحليل الاستهلاك وتقارير الكفاءة السنوية للمنشآت الصناعية والتجارية"
)


def _pages(count: int, description: str | None, corpus: str) -> int:
    """Pages for a document carrying `count` lines.

    The product refuses more than the measured capacity (`TOO_LONG_V1`) — that is the limit being
    measured, so the measurer has to lift it for the duration of its own run, or it could only ever
    confirm the number it is supposed to find. `page_capacity` is replaced rather than a module constant:
    the refusal reads the capacity through that one function, so patching it lifts the cap for every
    kind without leaving a changed constant behind. The lift is undone in `finally`.
    """
    import pdf_gold.invoice.limits as limits_module

    # `page_capacity` READS these two names at call time, which is what makes the lift possible without
    # replacing a function: the refusal and the measurer still ask the same question.
    previous = (limits_module.MAX_LINES, limits_module.MAX_LINES_NOTE)
    limits_module.MAX_LINES = limits_module.MAX_LINES_NOTE = 10**6
    try:
        return _pages_with(count, description, corpus)
    finally:
        limits_module.MAX_LINES, limits_module.MAX_LINES_NOTE = previous


def _pages_with(count: int, description: str | None, corpus: str) -> int:
    """The render itself, with the cap already lifted."""
    base = open(corpus, encoding="utf-8").read()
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


def main(argv: list[str] | None = None) -> int:
    """Scan upward until each shape stops fitting, and report BOTH maxima.

    The old loop started at 6 because N was 9; a template change that lowers N below 6 would have made
    it print `N = 0` and say nothing about where the break is. Starting at 1 costs a few extra renders
    and always names the boundary it measured.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--note", metavar="STEM",
                        help="measure this corpus note (e.g. standard-credit-note) instead of the invoice")
    parser.add_argument("--last", type=int, default=14, help="highest line count to try")
    args = parser.parse_args(argv)

    stem = args.note or "simplified"
    corpus = os.path.join(CORPUS, stem + ".xml")
    if not os.path.isfile(corpus):
        raise SystemExit(f"no such corpus document: {corpus}")
    with open(corpus, "rb") as fh:
        kind = parse_invoice(fh.read()).kind

    rows, one_max, three_max = [], 0, 0
    for count in range(1, args.last + 1):
        one, three = _pages(count, None, corpus), _pages(count, THREE_LINE_DESCRIPTION, corpus)
        if one == 1:
            one_max = count
        if three == 1:
            three_max = count
        rows.append((count, one, three))
    for count, one, three in rows:
        print(f"{stem}: lines={count:2d}  one-line-desc={one} page(s)  three-line-desc={three} page(s)")
    # Two maxima per template, not one: the nominal capacity (one-line descriptions) and the capacity
    # when a description wraps. `render.build` counts the finished PDF's pages, so neither can be
    # exceeded silently.
    print(f"\n{stem} ({kind}): one-line descriptions: {one_max} lines per page"
          f"\n{stem} ({kind}): three-line descriptions: {three_max} lines per page"
          f"\nrecord these in pdf_gold/invoice/limits.py — the page gate refuses what overflows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
