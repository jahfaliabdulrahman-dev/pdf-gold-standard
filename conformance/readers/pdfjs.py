"""pdf.js — the permissively-licensed reader the shipped Linux install needs for a fourth vote.

Apache-2.0 (`pdfjs-dist`), so it may ship where PyMuPDF's AGPL may not. It runs one Node process for the whole
batch (the same shape as `pdfkit`), through `isolate` with the same timeout, and it returns what `pdf.js` gives:
no BiDi normalisation, no reordering, no repair. A reader that fixes text cannot be measured against the others.

`pdfjs-dist` is pinned in `package.json` + `package-lock.json` (integrity hash included) and installed with
`npm ci` into the user cache by the explicit `arabic-pdf-check install-pdfjs` command — never inside
`site-packages` and never downloaded by `check`. Absent Node or absent install is a one-line reason naming
what is missing and the command that fixes it.
"""
import json
import os
import shutil
import subprocess

from . import PDFJS_INSTALL

NAME = "pdfjs"
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "pdfjs_text.mjs")
LOCK_PAYLOAD = ("package.json", "package-lock.json")


def install_dir() -> str:
    root = os.environ.get("ARABIC_PDF_CHECK_CACHE")
    if not root:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
        root = os.path.join(base, "arabic-pdf-check")
    return os.path.join(root, "pdfjs")


def node_modules() -> str:
    return os.path.join(install_dir(), "node_modules", "pdfjs-dist")


def install() -> str:
    """`npm ci` from the shipped lockfile into the cache directory — the only command that downloads pdf.js."""
    node = shutil.which("node")
    if not node:
        raise RuntimeError("`node` is not on PATH — install Node.js (any LTS) from your package manager or "
                           "nodejs.org, then run `" + PDFJS_INSTALL + "`")
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("`npm` is not on PATH — install Node.js (any LTS, with npm), then run `"
                           + PDFJS_INSTALL + "`")
    missing = [name for name in LOCK_PAYLOAD if not os.path.isfile(os.path.join(HERE, name))]
    if missing:
        raise RuntimeError("the pdf.js lockfile payload is missing from the package: " + ", ".join(missing))
    target = install_dir()
    os.makedirs(target, exist_ok=True)
    for name in LOCK_PAYLOAD:
        shutil.copyfile(os.path.join(HERE, name), os.path.join(target, name))
    r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=target,
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"`npm ci` failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:300]}")
    if not os.path.isdir(node_modules()):
        raise RuntimeError("`npm ci` finished but pdfjs-dist is absent from the cache")
    return target


def _node() -> str:
    path = shutil.which("node")
    if not path:
        raise RuntimeError("`node` is not on PATH — the pdf.js reader needs Node.js (any LTS: install it with "
                           "your package manager or from nodejs.org), then run `" + PDFJS_INSTALL + "`")
    if not os.path.isfile(SCRIPT):
        raise RuntimeError(f"{os.path.basename(SCRIPT)} is missing from the package — reinstall arabic-pdf-check")
    if not os.path.isdir(node_modules()):
        raise RuntimeError("pdf.js is not installed — run `" + PDFJS_INSTALL + "` (it runs `npm ci` from "
                           "the shipped lockfile into the cache)")
    return path


def _run(paths: list[str]) -> dict:
    if not paths:
        _node()
        return {"version": _version(), "pages": {}, "texts": {}}
    env = {**os.environ, "ARABIC_PDF_CHECK_PDFJS_MODULES": os.path.join(install_dir(), "node_modules")}
    r = subprocess.run([_node(), SCRIPT, *paths], capture_output=True, text=True, timeout=300, cwd=HERE, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"node/pdf.js failed: {(r.stderr or r.stdout).strip()[:200]}")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"pdf.js output is not JSON: {r.stdout[:120]!r} ({exc})") from None


def _version() -> str:
    with open(os.path.join(node_modules(), "package.json"), encoding="utf-8") as fh:
        return str(json.load(fh)["version"])


def version() -> str:
    """The version of `pdfjs-dist` — never a browser version: what is measured is this package."""
    _node()
    return _version()


def text(path: str) -> str:
    return text_many([path])[0]


def _absolute(paths: list[str]) -> list[str]:
    """The child runs with `cwd=HERE`, so a relative path must be resolved before it is handed over — the same
    trap `isolate.read` was fixed for, and the same symptom if it is not: the reader reports a file that exists
    as missing."""
    return [os.path.abspath(p) for p in paths]


def pages_many(paths: list[str]) -> list[list[str]]:
    """One string per page — the interface every reader implements (`text = "\n".join(pages)`)."""
    wanted = _absolute(paths)
    payload = _run(wanted)
    return [["\n".join(page) for page in payload["pages"].get(p, [])] for p in wanted]


def text_many(paths: list[str]) -> list[str]:
    wanted = _absolute(paths)
    payload = _run(wanted)
    return [payload["texts"].get(p, "") for p in wanted]
