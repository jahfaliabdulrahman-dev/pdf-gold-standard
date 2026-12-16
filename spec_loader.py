"""One document, one spec.

`build.py`, `scripts/verify_pdf.py`, `scripts/gate_selftest.py` and `postprocess.py` all read the document's
numbers from ONE module. This loader makes that module selectable per document (`PDF_SPEC=report_spec`, or
`--spec report_spec` on a script's command line) instead of hard-wiring `nav_spec`, so a second deliverable
reuses the same pipeline, the same gate and the same self-test — and the first one cannot regress silently.

`load()` is a pure query: it reads the name it is given (else `$PDF_SPEC`, else `nav_spec`) and never
touches the command line or the environment. Command-line scripts that accept `--spec` call `for_cli()`
explicitly in their own entry point; argparse scripts add the flag with `add_spec_flag()`. One flag, one
parser, no hidden state — so importing a module never chooses a document behind the caller's back.
"""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

DEFAULT_PDF = "out.pdf"
DEFAULT_SPEC = "nav_spec"


def parse_spec_flag(argv: list[str]) -> tuple[str | None, list[str]]:
    """(name, rest) — consume `--spec NAME` / `--spec=NAME` from an argv list, keeping every other argument."""
    name, rest, i = None, [], 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--spec" and i + 1 < len(argv):
            name, i = argv[i + 1], i + 2
            continue
        if arg.startswith("--spec="):
            name, i = arg.split("=", 1)[1], i + 1
            continue
        rest.append(arg)
        i += 1
    return name, rest


def load(name: str | None = None):
    """Import the spec module named by the argument, `$PDF_SPEC`, or `nav_spec` — a pure query.

    It does not read or rewrite sys.argv and does not write os.environ: a library caller cannot change which
    document another caller loads by importing a module.
    """
    module = name or os.environ.get("PDF_SPEC") or DEFAULT_SPEC
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(module)


def for_cli(argv: list[str] | None = None):
    """Explicit command-line entry: parse `--spec` from argv (default sys.argv[1:]) and return (module, rest).

    This is the only place the flag is consumed. The caller parses `rest` with its own parser/positional
    logic; nothing is removed from sys.argv and no environment variable is written.
    """
    raw = list(sys.argv[1:] if argv is None else argv)
    flag, rest = parse_spec_flag(raw)
    return load(flag), rest


def add_spec_flag(parser, default: str | None = None) -> str:
    """Add the one `--spec` option to an argparse parser; default is $PDF_SPEC or nav_spec."""
    parser.add_argument(
        "--spec",
        default=default if default is not None else os.environ.get("PDF_SPEC", DEFAULT_SPEC),
        help="document spec module (default: $PDF_SPEC or nav_spec)",
    )
    return "spec"


def default_pdf(spec) -> str:
    """The file a spec builds to when a command names no PDF: its own `OUTPUT_PDF`, else `out.pdf`."""
    return getattr(spec, "OUTPUT_PDF", DEFAULT_PDF)


def declares_no_acroform(spec) -> bool:
    """True when the document deliberately carries no form fields (a filled copy typesets its values)."""
    declared = getattr(spec, "ACROFORM_FIELDS", None)
    return isinstance(declared, (list, tuple)) and not declared
