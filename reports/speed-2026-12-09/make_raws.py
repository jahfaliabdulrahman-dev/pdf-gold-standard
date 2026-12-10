#!/usr/bin/env python3
"""Print the three RAW Chrome PDFs this measurement runs on, into one directory.

The A/B of `fix_text_layer.process` is only meaningful if both sides read the SAME bytes. Nothing here
calls the writer, so the input cannot differ between the two sides: `standard-clear` and
`standard-multipage-60` go through the product's own print path (`pdf_gold.invoice.render._print`), and the
guide goes through `build.py`'s own `build_html`/`print_pdf` — imported, not re-implemented, so the engine,
the flags and the markup stay the ones the product prints.

usage: make_raws.py --out DIR [--only clear|multipage|guide]
"""
import argparse
import os
import shutil
import sys
import tempfile

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, "scripts"))


def invoice_raw(xml_path: str, work: str, name: str) -> str:
    """The file Chrome writes for one invoice, exactly as `render.build` picks it (numbered when multi-page)."""
    from pdf_gold.invoice import html
    from pdf_gold.invoice import render
    from pdf_gold.invoice.parse import parse_invoice

    with open(xml_path, "rb") as fh:
        inv = parse_invoice(fh.read())
    markup = html.render(inv)
    raw, version = render._print(markup, work, name=name)
    pages = render._page_count(raw)
    if pages > 1:
        numbered = html.render(inv, page_numbers=True)
        raw, _version = render._print(numbered, work, name=name + "-numbered")
        moved = render._page_count(raw)
        if moved != pages:
            raise SystemExit(f"{name}: the page-number rule changed the page count {pages} -> {moved}")
    print(f"[raw] {name}: {pages} page(s), Chrome {version}")
    return raw


def guide_raw(out_dir: str) -> str:
    """`build.py`'s own first two stages; it keeps Chrome's output beside OUT as `<OUT>.raw.pdf`."""
    target = os.path.join(out_dir, "guide-v2-ar.pdf")
    sys.argv = ["build.py", os.path.join(PROJ, "guide-v2.html"), target]
    import build                                     # noqa: E402  (module-level code reads sys.argv)

    build.build_html()
    build.print_pdf()                                # copies Chrome's file to `<OUT without .pdf>.raw.pdf`
    raw_side = os.path.splitext(target)[0] + ".raw.pdf"
    final = os.path.join(out_dir, "guide-v2-ar.raw.pdf")
    if os.path.abspath(raw_side) != os.path.abspath(final):
        os.replace(raw_side, final)
    if os.path.exists(target):
        os.remove(target)                            # print_pdf alone never writes OUT
    pages = build.fitz.open(final).page_count
    print(f"[raw] guide-v2-ar: {pages} page(s), Chrome {build.CHROME_VERSION}")
    return final


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", choices=["clear", "multipage", "guide"])
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    corpus = os.path.join(PROJ, "conformance", "corpus", "invoices")
    work = tempfile.mkdtemp(prefix="speed-raws-")
    try:
        if args.only in (None, "clear"):
            shutil.copyfile(invoice_raw(os.path.join(corpus, "standard-clear.xml"), work, "invoice-clear"),
                            os.path.join(args.out, "standard-clear.raw.pdf"))
        if args.only in (None, "multipage"):
            shutil.copyfile(invoice_raw(os.path.join(corpus, "standard-multipage-60.xml"), work, "invoice-60"),
                            os.path.join(args.out, "standard-multipage-60.raw.pdf"))
        if args.only in (None, "guide"):
            guide_raw(args.out)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
