"""One document, one spec.

`build.py`, `scripts/verify_pdf.py`, `scripts/gate_selftest.py` and `postprocess.py` all read the document's
numbers from ONE module. This loader makes that module selectable per document (`PDF_SPEC=report_spec`, or
`--spec report_spec` on the command line, which sets the same variable) instead of hard-wiring `nav_spec`, so
a second deliverable reuses the same pipeline, the same gate and the same self-test — and the first one cannot
regress silently.

Default is `nav_spec` (the guide): an unset environment variable must keep the existing build byte-for-byte.
"""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

DEFAULT_PDF = "out.pdf"


def _take_spec_flag(argv: list[str]) -> tuple[str | None, list[str]]:
    """(name, rest) — consume `--spec NAME` / `--spec=NAME` from argv, leaving every other argument in place."""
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
    """Import the spec module named by the argument, `--spec` on the command line, $PDF_SPEC, or nav_spec.

    The command-line flag is the same choice the environment variable makes, spelled for a shell command:
    every tool already reads its document from this one function, so one place parses it and no script has
    to repeat the option. Consumed here in place, before an argparse/positional parser sees it.
    """
    flag, rest = _take_spec_flag(sys.argv[1:])
    if flag:
        sys.argv[1:] = rest
        os.environ["PDF_SPEC"] = flag
    module = name or os.environ.get("PDF_SPEC") or "nav_spec"
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module(module)


def default_pdf(spec) -> str:
    """The file a spec builds to when a command names no PDF: its own `OUTPUT_PDF`, else `out.pdf`."""
    return getattr(spec, "OUTPUT_PDF", DEFAULT_PDF)


def declares_no_acroform(spec) -> bool:
    """True when the document deliberately carries no form fields (a filled copy typesets its values)."""
    declared = getattr(spec, "ACROFORM_FIELDS", None)
    return isinstance(declared, (list, tuple)) and not declared
