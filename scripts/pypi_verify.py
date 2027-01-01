#!/usr/bin/env python3
"""Verify the published checker release before PyPI publication — read-only, and never rebuilds the wheel.

Reuses `scripts/release_checker.py` for reading releases through `gh api`, checking the single uploaded
asset, and downloading/verifying its digest. Checks, each failure naming its reason:

  1. `TAG` is exactly `checker-vX.Y.Z`.
  2. the release exists once and is published — not a draft and not a prerelease.
  3. it holds exactly `arabic_pdf_check-X.Y.Z-py3-none-any.whl`, state `uploaded`.
  4. the asset declares a `sha256:<64 lowercase hex>` digest (a missing digest is a failure, never a skip)
     and the downloaded bytes match it.
  5. METADATA `Name` is `arabic-pdf-check` and `Version` is `X.Y.Z`.
  6. `twine check --strict` passes.

The verified wheel is kept in `WHEEL_DIR` (default `dist`) for the publish job's artifact.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import zipfile
from email.parser import BytesParser
from email.policy import default

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import release_checker as RC  # noqa: E402

TAG_RE = re.compile(r"^checker-v(\d+\.\d+\.\d+)$")
DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
PROJECT_NAME = "arabic-pdf-check"
TWINE = "twine"


def validate_tag(tag: str) -> str:
    match = TAG_RE.match(tag or "")
    if not match:
        raise RC.Fail(f"TAG {tag!r} is not exactly checker-vX.Y.Z")
    return match.group(1)


def find_published_release(tag: str, gh_repo: str) -> dict:
    matches = RC.read_releases(tag, gh_repo)
    if len(matches) > 1:
        raise RC.Fail(f"more than one release has tag_name {tag} ({len(matches)})")
    if not matches:
        raise RC.Fail(f"release {tag} does not exist")
    release = matches[0]
    if release.get("draft"):
        raise RC.Fail(f"release {tag} is a draft, not published")
    if release.get("prerelease"):
        raise RC.Fail(f"release {tag} is a prerelease, not a final release")
    return release


def check_declared_digest(asset: dict, wheel_name: str) -> str:
    raw = asset.get("digest") or ""
    if not raw:
        raise RC.Fail(f"release asset {wheel_name} has no digest; refusing to verify without it")
    match = DIGEST_RE.match(raw)
    if not match:
        raise RC.Fail(f"release asset {wheel_name} digest {raw!r} is not sha256:<64 lowercase hex>")
    return match.group(1)


def check_metadata(wheel_path: str, version: str) -> None:
    try:
        with zipfile.ZipFile(wheel_path) as zf:
            names = [n for n in zf.namelist() if n.endswith(".dist-info/METADATA")]
            if len(names) != 1:
                raise RC.Fail(f"wheel {os.path.basename(wheel_path)} must contain one .dist-info/METADATA; "
                              f"found {names}")
            msg = BytesParser(policy=default).parsebytes(zf.read(names[0]))
    except zipfile.BadZipFile as exc:
        raise RC.Fail(f"wheel {os.path.basename(wheel_path)} is not a valid zip: {exc}") from exc
    name = msg.get("Name")
    got_version = msg.get("Version")
    if name != PROJECT_NAME:
        raise RC.Fail(f"METADATA Name is {name!r}, expected {PROJECT_NAME!r}")
    if got_version != version:
        raise RC.Fail(f"METADATA Version is {got_version!r}, expected {version!r}")


def run_twine_check(wheel_path: str) -> None:
    try:
        proc = subprocess.run([TWINE, "check", "--strict", wheel_path], capture_output=True, text=True)
    except OSError as exc:
        raise RC.Fail(f"twine check --strict could not run: {exc}") from exc
    if proc.returncode != 0:
        raise RC.Fail(f"twine check --strict failed for {os.path.basename(wheel_path)}: "
                      f"{(proc.stderr or proc.stdout).strip()[:300]}")


def verify() -> dict:
    tag = RC._env("TAG")
    version = validate_tag(tag)
    gh_repo = RC._env("GH_REPO")
    wheel_name = f"arabic_pdf_check-{version}-py3-none-any.whl"
    release = find_published_release(tag, gh_repo)
    RC._check_single_wheel(release, wheel_name, "published")
    asset = RC._all_assets(release)[0]
    expected_digest = check_declared_digest(asset, wheel_name)
    out_dir = os.environ.get("WHEEL_DIR", "dist")
    wheel_path = RC.verify_asset_digest(tag, wheel_name, expected_digest, dest_dir=out_dir)
    check_metadata(wheel_path, version)
    run_twine_check(wheel_path)
    return {"tag": tag, "version": version, "wheel_name": wheel_name,
            "wheel_path": wheel_path, "digest": expected_digest, "gh_repo": gh_repo}


def main() -> int:
    try:
        ctx = verify()
    except (RC.Fail, RC.ServerError) as exc:
        print(f"pypi-verify: {exc}", file=sys.stderr)
        return 1
    print(f"pypi-verify: {ctx['tag']} is published and verified for PyPI "
          f"({ctx['wheel_name']}, sha256 {ctx['digest']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
