"""The declared reader matrix: name, version, text. A reader that cannot run says so — it never passes.

Two rules the code enforces:
  · `version()` is mandatory and is printed in every output. A number measured on an unnamed reader is a
    number nobody can reproduce.
  · an unavailable reader is `n/a` **with its reason** (missing tool, non-macOS, import error). The
    certificate carries it in `tier1_unavailable[]` when the reader is tier-1, so a certificate that ran
    with PDFium alone cannot be mistaken for one that ran both.
"""
import importlib
import os
import re

# The one text a customer is told when the optional reader cannot run. It lives HERE, in a module that
# imports nothing optional, because three places print it (the reader's ImportError, the manifest, the CI proof)
# and a second copy is how the sentence drifts from the command it names.
# Both install layouts are named: `pipx` is isolated (reinstall with the extra), `venv` uses pip in its env.
MUPDF_INSTALL = ("pipx: pipx uninstall arabic-pdf-check && pipx install 'arabic-pdf-check[mupdf]' · "
                 "venv: pip install 'arabic-pdf-check[mupdf]'")
# Removing the extra follows the same two layouts, without the `[mupdf]` extra for pipx.
MUPDF_REMOVE = ("pipx: pipx uninstall arabic-pdf-check && pipx install arabic-pdf-check · "
                "venv: pip uninstall pymupdf")
# The same rule for the pdf.js reader: Node 22.13 or newer (the pin in package-lock.json requires
# >=22.13.0 || >=24) plus the pinned package, installed from the shipped lockfile into the user cache (never
# inside site-packages) by the explicit command below.
PDFJS_INSTALL = "arabic-pdf-check install-pdfjs"


def cache_dir() -> str:
    """The one cache root shared by controls and pdf.js: `$ARABIC_PDF_CHECK_CACHE` or the XDG default.

    Two consumers (the stored control results and the pdf.js install) must resolve the same directory; a
    second copy of this rule is how one env var stops moving the other. Callers append their own subdir.
    """
    root = os.environ.get("ARABIC_PDF_CHECK_CACHE")
    if not root:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
        root = os.path.join(base, "arabic-pdf-check")
    return root

# A reason travels into a customer's report and certificate, so it is one function, not three copies. A path is
# two segments or a drive letter (a bare `/tmp` is a directory, not somebody's file); `<path>` replaces it.
# The limit is a named constant: it holds the whole MuPDF message (command both ways + licence) without cutting.
WHY_REASON_LIMIT = 300
_PATH = re.compile(r"(?:[A-Za-z]:)?(?:[\\/][^\s:;\"'<>|]+){2,}")


def why_class(why) -> str:
    """The failure CLASS only — a machine-stable token, never free text."""
    if isinstance(why, BaseException):
        return type(why).__name__
    return (str(why).split(":")[0].strip() or "unavailable")[:60]


def why_reason(why) -> str:
    """The same failure in words, path-scrubbed: what a customer can act on."""
    from ..reference import sanitize_line
    raw = sanitize_line(str(why) if why is not None else "")
    return " ".join(_PATH.sub("<path>", raw).split())[:WHY_REASON_LIMIT]

MATRIX = ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer", "pdfjs")     # order: tier-1 first
#: The reader whose GLYPH POSITIONS are the geometric reference of `segment-order`. It is a REFERENCE, not
#: a voter: its own text order is never read (pdfminer returns Arabic letter-reversed). Declared once here,
#: so the checker and the measurement scripts cannot drift to two different providers.
GEOMETRY_READER = "pdfminer"
# pdf.js (Apache-2.0) is the fourth vote on a bare Linux install: without it a file-level verdict is withheld
# (`FILE_CLAIM_MIN_VOTERS = 4`). Measured in docs/checker-v0/measurements/pr5b, pr5c (149 files) and gated on a
# copy from Firefox (pr5c/firefox-compare.json).
TIER1 = ("pdfium", "pdfkit")


def load(name: str):
    return importlib.import_module(f"conformance.readers.{name}")


def available() -> tuple[dict, dict]:
    """({name: module}, {name: reason}) — every reader is in exactly one of the two."""
    ok, missing = {}, {}
    for name in MATRIX:
        try:
            mod = load(name)
            mod.version()                     # prove the tool exists before claiming a number from it
            ok[name] = mod
        except Exception as exc:
            missing[name] = f"{type(exc).__name__}: {exc}"
    return ok, missing


def text_many(name: str, paths: list[str]) -> list[str]:
    mod = load(name)
    if hasattr(mod, "text_many"):
        return mod.text_many(paths)
    return [mod.text(p) for p in paths]


def pages_many(name: str, paths: list[str]) -> list[list[str]] | None:
    """The same reading, page by page — `None` when a reader cannot name its pages.

    A caller that needs a page must not invent one: `None` is a value, and the checker prints
    `page: null` with that reader named instead of a guess.
    """
    mod = load(name)
    if hasattr(mod, "pages_many"):
        return mod.pages_many(paths)
    return None


def boxes_many(name: str, paths: list[str]) -> list[list[list[dict]]] | None:
    """Glyph boxes per file and page — the geometry reference `segment-order` reads.

    Only a reader that DRAWS its characters can answer; one that does not says `None`, and the signal is
    declared silent rather than judged against a reference that does not exist.
    """
    mod = load(name)
    if hasattr(mod, "boxes_many"):
        return mod.boxes_many(paths)
    return None


def version_of(name: str) -> str:
    return load(name).version()
