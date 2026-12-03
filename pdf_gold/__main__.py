"""`python -m pdf_gold invoice render …` — the CLI's entry, one noun so far.

The general `render_document` arrives when a second document type exists; the command line follows the same
rule, so the noun is explicit and a second noun can be added without renaming this one.
"""
import sys

from .invoice.__main__ import main as invoice_main


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "invoice":
        return invoice_main(argv)
    print("usage: python -m pdf_gold invoice render in.xml -o out.pdf [--certificate out.cert.json]",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
