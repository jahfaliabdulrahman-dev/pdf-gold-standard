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
from typing import Any

fcntl: Any = None
try:
    import fcntl as _fcntl
    fcntl = _fcntl
except ImportError:  # Windows: the module still imports; install-pdfjs names the missing capability
    pass
import os
import shutil
import subprocess
import tempfile

from . import PDFJS_INSTALL, cache_dir

NAME = "pdfjs"
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "pdfjs_text.mjs")
LOCK_PAYLOAD = ("package.json", "package-lock.json")


def install_dir() -> str:
    return os.path.join(cache_dir(), "pdfjs")


def node_modules() -> str:
    return os.path.join(install_dir(), "node_modules", "pdfjs-dist")


def pinned_version() -> str:
    """The version the shipped package.json pins; the cache is only accepted when it carries this version."""
    with open(os.path.join(HERE, "package.json"), encoding="utf-8") as fh:
        return str(json.load(fh)["dependencies"]["pdfjs-dist"])


def _version_of(root: str) -> str:
    """The `version` field of a pdfjs-dist package.json at `root`; one reader inside this module."""
    with open(os.path.join(root, "package.json"), encoding="utf-8") as fh:
        return str(json.load(fh).get("version", ""))


def install() -> str:
    """`npm ci` from the shipped lockfile into a temp sibling, verify the pin, then swap under a lock.

    The old install is not touched until the new one succeeds; concurrent installs serialize on a lock file in
    the cache parent, a failed swap restores the old cache (or names where the backup was kept), stale
    `pdfjs-install-*` temp trees are swept under the lock before a new build, stale `pdfjs-old-*` copies are
    swept only after a successful install, and a stale version left by an older pin is rejected by `_node`,
    never silently used.
    """
    node = shutil.which("node")
    if not node:
        raise RuntimeError("`node` is not on PATH — install Node.js 22.13 or newer (the pin in package-lock.json "
                           "requires >=22.13.0 || >=24) from your package manager or nodejs.org, then run `"
                           + PDFJS_INSTALL + "`")
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("`npm` is not on PATH — install Node.js 22.13 or newer (with npm), then run `"
                           + PDFJS_INSTALL + "`")
    missing = [name for name in LOCK_PAYLOAD if not os.path.isfile(os.path.join(HERE, name))]
    if missing:
        raise RuntimeError("the pdf.js lockfile payload is missing from the package: " + ", ".join(missing))
    if fcntl is None:
        raise RuntimeError("install-pdfjs needs a Unix-like system: this build lacks fcntl.flock")
    target = install_dir()
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    lock = open(os.path.join(parent, ".pdfjs-install.lock"), "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
    except Exception:
        lock.close()
        raise
    temp = None
    backup = None
    try:
        for name in os.listdir(parent):
            if name.startswith("pdfjs-install-"):
                shutil.rmtree(os.path.join(parent, name), ignore_errors=True)
        temp = tempfile.mkdtemp(prefix="pdfjs-install-", dir=parent)
        for name in LOCK_PAYLOAD:
            shutil.copyfile(os.path.join(HERE, name), os.path.join(temp, name))
        r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=temp,
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"`npm ci` failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[:300]}")
        installed = os.path.join(temp, "node_modules", "pdfjs-dist")
        if not os.path.isfile(os.path.join(installed, "package.json")):
            raise RuntimeError("`npm ci` finished but pdfjs-dist is absent from the cache")
        got = _version_of(installed)
        if got != pinned_version():
            raise RuntimeError(f"`npm ci` installed pdfjs-dist {got}, pinned {pinned_version()}")
        if os.path.isdir(target):
            backup = tempfile.mkdtemp(prefix="pdfjs-old-", dir=parent)
            os.rmdir(backup)
            os.replace(target, backup)
        try:
            os.replace(temp, target)
        except Exception as exc:
            if backup is not None and os.path.isdir(backup):
                try:
                    os.replace(backup, target)
                except Exception as restore_exc:
                    raise RuntimeError(f"cache swap failed ({exc}); restoring the old cache failed ({restore_exc}) "
                                       f"— old copy kept at {backup}") from exc
            raise
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
        for name in os.listdir(parent):
            if name.startswith("pdfjs-old-"):
                shutil.rmtree(os.path.join(parent, name), ignore_errors=True)
    finally:
        if temp is not None and os.path.isdir(temp):
            shutil.rmtree(temp, ignore_errors=True)
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return target


def _node() -> str:
    path = shutil.which("node")
    if not path:
        raise RuntimeError("`node` is not on PATH — the pdf.js reader needs Node.js 22.13 or newer (the pin in "
                           "package-lock.json requires >=22.13.0 || >=24): install it with your package manager "
                           "or from nodejs.org, then run `" + PDFJS_INSTALL + "`")
    if not os.path.isfile(SCRIPT):
        raise RuntimeError(f"{os.path.basename(SCRIPT)} is missing from the package — reinstall arabic-pdf-check")
    if not os.path.isdir(node_modules()):
        raise RuntimeError("pdf.js is not installed — run `" + PDFJS_INSTALL + "` (it runs `npm ci` from "
                           "the shipped lockfile into the cache)")
    try:
        got = _version_of(node_modules())
    except (OSError, ValueError, KeyError):
        got = ""
    pinned = pinned_version()
    if got != pinned:
        raise RuntimeError(f"pdf.js in the cache is {got or 'unreadable'}, pinned {pinned} — run `"
                           + PDFJS_INSTALL + "` to refresh it")
    return path


def _run(paths: list[str]) -> dict:
    if not paths:
        _node()
        return {"version": _version_of(node_modules()), "pages": {}, "texts": {}}
    env = {**os.environ, "ARABIC_PDF_CHECK_PDFJS_MODULES": os.path.join(install_dir(), "node_modules")}
    r = subprocess.run([_node(), SCRIPT, *paths], capture_output=True, text=True, timeout=300, cwd=HERE, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"node/pdf.js failed: {(r.stderr or r.stdout).strip()[:200]}")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"pdf.js output is not JSON: {r.stdout[:120]!r} ({exc})") from None


def version() -> str:
    """The version of `pdfjs-dist` — never a browser version: what is measured is this package."""
    _node()
    return _version_of(node_modules())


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
