#!/usr/bin/env python3
"""pdf.js cache: one shared cache root, pinned-version check, and an install that never corrupts the cache.

Controls:
  1. `install_dir` comes from the shared `conformance.readers.cache_dir()`.
  2. Missing install / stale installed version / unreadable package.json are refused with the install command.
  3. A failed `npm ci` leaves the previous cache directory untouched and leaves no temp directory behind.
  4. A successful install replaces the cache directory and verifies the pinned version.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)

from conformance.readers import pdfjs  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def fake_node_modules(target, version):
    nm = os.path.join(target, "node_modules", "pdfjs-dist")
    os.makedirs(nm, exist_ok=True)
    with open(os.path.join(nm, "package.json"), "w", encoding="utf-8") as fh:
        json.dump({"name": "pdfjs-dist", "version": version}, fh)


def refusal(fn):
    try:
        fn()
    except Exception as exc:
        return str(exc)
    return ""


old_cache = os.environ.get("ARABIC_PDF_CHECK_CACHE")
old_which = shutil.which
old_subprocess = pdfjs.subprocess
tmp = tempfile.mkdtemp(prefix="pdfjs-cache-test-")
os.environ["ARABIC_PDF_CHECK_CACHE"] = tmp
shutil.which = lambda name: f"/fake/{name}" if name in ("node", "npm") else old_which(name)  # type: ignore[assignment]
try:
    check("cache-root-is-shared", pdfjs.install_dir() == os.path.join(tmp, "pdfjs"), pdfjs.install_dir())
    missing = refusal(pdfjs._node)
    check("missing-install-named", "not installed" in missing and "install-pdfjs" in missing, missing)

    target = pdfjs.install_dir()
    fake_node_modules(target, "0.0.0")
    stale = refusal(pdfjs._node)
    check("stale-version-refused",
          "pinned" in stale and pdfjs.pinned_version() in stale and "install-pdfjs" in stale, stale)
    fake_node_modules(target, pdfjs.pinned_version())
    check("pinned-version-accepted", pdfjs._node() == "/fake/node", refusal(pdfjs._node))

    sentinel = os.path.join(target, "sentinel.txt")
    open(sentinel, "w", encoding="utf-8").write("old install\n")
    keeper = os.path.join(tmp, "pdfjs-old-keep")
    os.makedirs(keeper, exist_ok=True)
    pdfjs.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a[0], 1, "", "fail"))  # type: ignore[assignment]
    failed = refusal(pdfjs.install)
    check("failed-install-refused", "npm ci" in failed and "fail" in failed, failed)
    check("failed-install-keeps-old-cache", os.path.isfile(sentinel))
    check("failed-install-keeps-old-backup-copy", os.path.isdir(keeper), keeper)
    leftovers = [n for n in os.listdir(tmp) if n.startswith("pdfjs-install-")]
    check("failed-install-leaves-no-temp", not leftovers, str(leftovers))

    def wrong_version_run(cmd, cwd=None, **kwargs):
        fake_node_modules(cwd, "9.9.9")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    pdfjs.subprocess = types.SimpleNamespace(run=wrong_version_run)  # type: ignore[assignment]
    mismatch = refusal(pdfjs.install)
    check("install-time-pin-mismatch-refused",
          "installed pdfjs-dist 9.9.9" in mismatch and pdfjs.pinned_version() in mismatch, mismatch)
    check("pin-mismatch-keeps-old-cache", os.path.isfile(sentinel))

    def fake_run(cmd, cwd=None, **kwargs):
        fake_node_modules(cwd, pdfjs.pinned_version())
        return subprocess.CompletedProcess(cmd, 0, "", "")

    pdfjs.subprocess = types.SimpleNamespace(run=fake_run)  # type: ignore[assignment]
    real_replace = os.replace

    def failing_swap(src, dst):
        if os.path.abspath(dst) == os.path.abspath(target) and "/pdfjs-install-" in str(src):
            raise OSError("swap failed")
        return real_replace(src, dst)

    os.replace = failing_swap  # type: ignore[assignment]
    try:
        swap_failed = refusal(pdfjs.install)
    finally:
        os.replace = real_replace  # type: ignore[assignment]
    check("swap-failure-refused", "swap failed" in swap_failed, swap_failed)
    check("swap-failure-restores-old-cache", os.path.isfile(sentinel))
    stale_backup = os.path.join(tmp, "pdfjs-old-stale")
    os.makedirs(stale_backup, exist_ok=True)
    stale_temp = os.path.join(tmp, "pdfjs-install-stale")
    os.makedirs(stale_temp, exist_ok=True)
    got = pdfjs.install()
    check("successful-install-replaces-cache", got == target and not os.path.exists(sentinel), got)
    check("successful-install-is-pinned", pdfjs._node() == "/fake/node")
    check("stale-backup-swept", not os.path.exists(stale_backup), stale_backup)
    check("stale-temp-swept", not os.path.exists(stale_temp), stale_temp)

    lock_path = os.path.join(tmp, ".pdfjs-install.lock")
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import fcntl,sys,time; f=open(sys.argv[1],'a'); fcntl.flock(f,fcntl.LOCK_EX); "
         "print('locked',flush=True); time.sleep(1.5); fcntl.flock(f,fcntl.LOCK_UN)", lock_path],
        stdout=subprocess.PIPE, text=True)
    assert holder.stdout is not None and holder.stdout.readline().strip() == "locked"
    import time
    started = time.monotonic()
    got = pdfjs.install()
    waited = time.monotonic() - started
    holder.wait(timeout=10)
    check("install-waits-for-lock", got == target and waited >= 1.0, f"waited={waited:.2f}s")
finally:
    pdfjs.subprocess = old_subprocess
    shutil.which = old_which
    if old_cache is None:
        os.environ.pop("ARABIC_PDF_CHECK_CACHE", None)
    else:
        os.environ["ARABIC_PDF_CHECK_CACHE"] = old_cache
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print(f"\nPDFJS CACHE GUARD FAILED - {fails}")
    sys.exit(1)
print("\nPDFJS CACHE GUARD PASSED - shared root, pin check, atomic install")
