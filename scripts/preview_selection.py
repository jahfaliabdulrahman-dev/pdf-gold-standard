#!/usr/bin/env python3
"""Preview (macOS) text measurement through PDFKit's SELECTION.

`page.selection(for: page.bounds(for: .mediaBox)).string` is the path a real Preview Cmd+A → Cmd+C
goes through (the extraction the audit asked to be measured with). Measured 2026-12-19 on the three
built documents: it returns the same text as `PDFPage.string` (conformance/readers/pdfkit.py) on
every page of guide-v3-ar.pdf, report.pdf and najd-gift.pdf (0 differing pages). Kept as the
permanent Preview measurement tool so a report can always say which path it used.

Usage: preview_selection.py a.pdf [b.pdf ...] [--page N] [--json]
Requires `swift` (macOS only), like the conformance reader.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SWIFT = os.path.join(HERE, "preview_selection.swift")


def pages_many(paths: list[str]) -> list[list[str]]:
    """Per-page selection text for each PDF path, in order."""
    swift = shutil.which("swift")
    if not swift:
        raise RuntimeError("`swift` is not on PATH — Preview selection extraction is macOS-only")
    with tempfile.TemporaryDirectory(prefix="sel-run-") as tmp:
        env = {**os.environ, "TMPDIR": tmp}
        r = subprocess.run([swift, SWIFT, *paths], capture_output=True, text=True, timeout=300, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"swift/PDFKit selection failed: {(r.stderr or r.stdout).strip()[:200]}")
    payload = json.loads(r.stdout)
    return [payload.get(p, []) for p in paths]


def text_many(paths: list[str]) -> list[str]:
    return ["\n".join(p) for p in pages_many(paths)]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    page = None
    if "--page" in sys.argv:
        page = int(sys.argv[sys.argv.index("--page") + 1])
        args = [a for a in args if a != str(page)]
    pages = pages_many(args)
    if "--json" in sys.argv:
        print(json.dumps(dict(zip(args, pages)), ensure_ascii=False))
        return 0
    for path, pgs in zip(args, pages):
        if page is not None:
            print(pgs[page - 1] if 0 < page <= len(pgs) else "")
        else:
            print(f"=== {path}\n" + "\n".join(pgs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
