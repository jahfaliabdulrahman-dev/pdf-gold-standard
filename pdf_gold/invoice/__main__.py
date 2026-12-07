"""`python -m pdf_gold invoice render in.xml -o out.pdf [--certificate out.cert.json]`

A refusal prints the code and the message on stderr and exits non-zero. Nothing is written outside `-o`
and `--certificate`, and the command opens no socket.
"""
from __future__ import annotations

import argparse
import json
import sys

from .errors import InvoiceRejected, RejectionCode
from .render import render_invoice


def _render(args) -> int:
    try:
        with open(args.invoice, "rb") as fh:
            xml = fh.read()
    except OSError as exc:
        print(f"{RejectionCode.FIELD_MISSING.value}: cannot read {args.invoice}: {exc}", file=sys.stderr)
        return 2
    try:
        result = render_invoice(xml)
    except InvoiceRejected as exc:
        print(f"{exc.code.value}: {exc.message}", file=sys.stderr)
        for path in exc.xpaths:
            print(f"  at {path}", file=sys.stderr)
        return 3
    with open(args.out, "wb") as fh:
        fh.write(result.pdf)
    if args.certificate:
        with open(args.certificate, "w", encoding="utf-8") as fh:
            json.dump(result.certificate, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pdf_gold", description="ZATCA invoice -> PDF (numbered when longer than one page)")
    sub = parser.add_subparsers(dest="noun", required=True)
    invoice = sub.add_parser("invoice", help="the invoice product")
    verbs = invoice.add_subparsers(dest="verb", required=True)
    render = verbs.add_parser("render", help="render one invoice XML to a PDF")
    render.add_argument("invoice", help="the UBL 2.1 XML, as received")
    render.add_argument("-o", "--out", required=True, help="where to write the PDF")
    render.add_argument("--certificate", help="where to write the certificate JSON")
    render.set_defaults(func=_render)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
