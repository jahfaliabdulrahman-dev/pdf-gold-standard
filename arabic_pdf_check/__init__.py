"""arabic-pdf-check — tell a PDF's owner where Arabic copy-paste breaks, and in which reader.

A thin layer over `conformance/`: the readers, the metrics, the normalization, the ToUnicode scan and the
declared limits are imported, never re-implemented. Two modes:

  · `check FILE.pdf`            — blind: no source text. Named signals with a risk level and a confidence,
                                  per reader and for the file. No percentage, no PASS.
  · `verify FILE.pdf --truth T` — reference: the same `certificate/3` the corpus gate issues, with the
                                  truth text in place of a corpus case and every error listed by its kind
                                  and its place (page and line) — not a score.

See `docs/checker-v0/` for the sources, the plan, the review rounds and the measurements.
"""
try:
    from conformance._version import __version__
except ImportError:          # a developer checkout: the build-time version file is not in the source tree
    from importlib.metadata import PackageNotFoundError, version
    try:
        __version__ = version("arabic-pdf-check")
    except PackageNotFoundError:
        __version__ = "0+unknown"
