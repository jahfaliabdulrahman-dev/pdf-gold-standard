#!/usr/bin/env python3
"""Code identity: the build stamp is read whole (commit + dirty), and git is read only from our own root.

Controls:
  1. `_stamped_commit` reads a full commit id and the stamped dirty bit (both true and default-false).
  2. `_own_checkout_commit` refuses a package root nested inside a foreign git repository (top-level differs).
  3. `_own_checkout_commit` reads our own root, and reports a tracked modification as dirty.
"""
import os
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)

from conformance import certificate  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, timeout=60)


def git_commit(root, message):
    r = subprocess.run(["git", "-C", root, "-c", "user.email=test@example.invalid",
                        "-c", "user.name=test", "commit", "-q", "-m", message],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def stamped(fake):
    old = sys.modules.get("conformance._version")
    sys.modules["conformance._version"] = fake
    try:
        return certificate._stamped_commit()
    finally:
        if old is None:
            sys.modules.pop("conformance._version", None)
        else:
            sys.modules["conformance._version"] = old


check("stamped-full-commit-and-dirty",
      stamped(types.SimpleNamespace(commit_id="g" + "a" * 40, dirty=True)) == ("a" * 40, True))
check("stamped-full-commit-default-clean",
      stamped(types.SimpleNamespace(__commit_id__="g" + "b" * 40)) == ("b" * 40, False))
check("stamped-dirty-node-date-parsed",
      stamped(types.SimpleNamespace(commit_id="g" + "d" * 40 + ".d20261217", dirty=True))
      == ("d" * 40, True))
check("stamped-dirty-node-date-without-dirty-attribute",
      stamped(types.SimpleNamespace(commit_id="g" + "e" * 40 + ".d20261217"))
      == ("e" * 40, True))
check("stamped-invalid-commit-refused",
      stamped(types.SimpleNamespace(commit_id="not-a-commit", dirty=False)) is None)
check("stamped-short-commit-refused",
      stamped(types.SimpleNamespace(commit_id="g01aea1a", dirty=False)) is None)

# With HERE pointing nowhere, no own checkout is found and pipeline_commit() falls back to the stamp.
old_here = certificate.HERE
certificate.HERE = os.path.join(tempfile.gettempdir(), "no-such-checkout", "conformance")
old_ver = sys.modules.get("conformance._version")
sys.modules["conformance._version"] = types.SimpleNamespace(commit_id="g" + "c" * 40, dirty=True)
try:
    check("pipeline-commit-falls-back-to-stamp", certificate.pipeline_commit() == ("c" * 40, True))
finally:
    if old_ver is None:
        sys.modules.pop("conformance._version", None)
    else:
        sys.modules["conformance._version"] = old_ver
    certificate.HERE = old_here

with tempfile.TemporaryDirectory() as tmp:
    root = os.path.join(tmp, "other")
    os.makedirs(os.path.join(root, "conformance"))
    open(os.path.join(root, "pyproject.toml"), "w", encoding="utf-8").write(
        '[project]\nname = "some-other-project"\n')
    old_here = certificate.HERE
    certificate.HERE = os.path.join(root, "conformance")
    try:
        wrong_name = certificate._own_checkout_commit()
    finally:
        certificate.HERE = old_here
    check("refuses-pyproject-with-another-name", wrong_name is None, repr(wrong_name))

with tempfile.TemporaryDirectory() as tmp:
    root = os.path.join(tmp, "foreign")
    os.makedirs(root)
    git(root, "init", "-q")
    open(os.path.join(root, "README.md"), "w", encoding="utf-8").write("foreign\n")
    git(root, "add", "README.md")
    git_commit(root, "foreign")
    pkg = os.path.join(root, "pkg")
    os.makedirs(os.path.join(pkg, "conformance"))
    open(os.path.join(pkg, "pyproject.toml"), "w", encoding="utf-8").write(
        '[project]\nname = "arabic-pdf-check"\n')
    old_here = certificate.HERE
    certificate.HERE = os.path.join(pkg, "conformance")
    try:
        nested = certificate._own_checkout_commit()
    finally:
        certificate.HERE = old_here
    check("refuses-nested-foreign-repository", nested is None, repr(nested))

with tempfile.TemporaryDirectory() as tmp:
    root = os.path.join(tmp, "own")
    os.makedirs(os.path.join(root, "conformance"))
    open(os.path.join(root, "pyproject.toml"), "w", encoding="utf-8").write(
        '[project]\nname = "arabic-pdf-check"\n')
    open(os.path.join(root, "conformance", "__init__.py"), "w", encoding="utf-8").write("")
    git(root, "init", "-q")
    git(root, "add", ".")
    git_commit(root, "own")
    head = git(root, "rev-parse", "HEAD").stdout.strip()
    old_here = certificate.HERE
    certificate.HERE = os.path.join(root, "conformance")
    try:
        clean = certificate._own_checkout_commit()
        old_ver = sys.modules.get("conformance._version")
        sys.modules["conformance._version"] = types.SimpleNamespace(commit_id="g" + "f" * 40, dirty=False)
        try:
            clean_with_stale_stamp = certificate.pipeline_commit()
        finally:
            if old_ver is None:
                sys.modules.pop("conformance._version", None)
            else:
                sys.modules["conformance._version"] = old_ver
        open(os.path.join(root, "conformance", "__init__.py"), "a", encoding="utf-8").write("# dirty\n")
        dirty = certificate._own_checkout_commit()
    finally:
        certificate.HERE = old_here
    check("own-repository-clean-commit", clean == (head, False), repr(clean))
    check("own-git-beats-stale-stamp", clean_with_stale_stamp == (head, False), repr(clean_with_stale_stamp))
    check("own-repository-dirty-bit", dirty == (head, True), repr(dirty))
    # A failing `git status` must refuse, not report the checkout clean by default.
    old_subprocess = certificate.subprocess
    real_run = subprocess.run

    def failing_status(cmd, **kwargs):
        if "status" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "status failed")
        return real_run(cmd, **kwargs)

    certificate.subprocess = types.SimpleNamespace(run=failing_status)  # type: ignore[assignment]
    certificate.HERE = os.path.join(root, "conformance")
    try:
        status_failed = certificate._own_checkout_commit()
    finally:
        certificate.subprocess = old_subprocess
        certificate.HERE = old_here
    check("refuses-when-git-status-fails", status_failed is None, repr(status_failed))

# No stamp and no own checkout: pipeline_commit must raise CertError, never read an enclosing repository.
old_here = certificate.HERE
old_ver = sys.modules.pop("conformance._version", None)
certificate.HERE = os.path.join(tempfile.gettempdir(), "no-such-checkout-2", "conformance")
try:
    try:
        certificate.pipeline_commit()
        refused_by_name = False
    except certificate.CertError:
        refused_by_name = True
finally:
    if old_ver is not None:
        sys.modules["conformance._version"] = old_ver
    certificate.HERE = old_here
check("pipeline-commit-refuses-without-stamp-or-own-git", refused_by_name)

if fails:
    print(f"\nBUILD IDENTITY GUARD FAILED - {fails}")
    sys.exit(1)
print("\nBUILD IDENTITY GUARD PASSED - stamped commit/dirty + own-root git guard")
