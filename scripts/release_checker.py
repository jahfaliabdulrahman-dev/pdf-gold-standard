#!/usr/bin/env python3
"""Prepare and publish the checker release from a `checker-v*` tag — validated before anything is written.

The tag reaches this script through the environment (`TAG`), never through `${{ }}` in the shell, so the very
same script runs in the fixed workflow test with a fake `gh` in a temporary repository.

Validation before publishing (each failure names its reason):
  · `TAG` is a `checker-v*` tag; the wheel artifact holds exactly `arabic_pdf_check-<tag version>-py3-none-any.whl`
    and nothing else, and its SHA-256 equals the build job's digest (`WHEEL_SHA256`);
  · `docs/releases/<TAG>.md` exists and is not empty;
  · `arabic_pdf_check/README.md` and the notes each carry at least one install link, and every
    `releases/download/checker-v…` link in either names this tag and this wheel;
  · the tagged commit is an ancestor of `origin/main` (`git merge-base --is-ancestor`; exit 1 = not on main,
    any other non-zero = could not check).

Publishing is drafted first (a published release asset cannot be replaced). State is read with
`gh api --paginate "repos/$GH_REPO/releases?per_page=100"` and matched on `tag_name` exactly — never
`gh release view`, which can answer "release not found" for a server error. A server error retries the whole
attempt from a fresh state read, three attempts in total, waiting 20 then 40 seconds between attempts (the
delays come from `RELEASE_CHECKER_RETRY_DELAYS`, default `20,40`, so tests run without waiting). After a
successful `create` the script never calls `create` again in the same run: it re-reads with the same waits and
fails by name if the draft never appears. A published release is never modified. Every success
path ends by reading `releases/latest`: it must succeed and be a `v<digit>` release (the checker release is
created and edited with `--latest=false` so a checker tag can never become "Latest" and break the guide links).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

GH = "gh"
URL_RE = re.compile(r"https?://[^\s\)\]>\"'`]+")
V_TAG_RE = re.compile(r"^v\d")
MAX_ATTEMPTS = 3
RETRY_DELAYS_ENV = "RELEASE_CHECKER_RETRY_DELAYS"
DEFAULT_RETRY_DELAYS = "20,40"


class Fail(Exception):
    """A named validation or state failure — no retry, no partial change."""


class ServerError(Exception):
    """A gh/server failure — retry from a fresh state read."""


def _env(name: str, required: bool = True) -> str:
    value = os.environ.get(name, "").strip()
    if required and not value:
        raise Fail(f"{name} is missing from the environment")
    return value


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_gh(args: list[str], *, server_error_is_retryable: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run([GH, *args], capture_output=True, text=True)
    if proc.returncode != 0 and not server_error_is_retryable:
        raise Fail(f"gh {' '.join(args[:2])} failed: {(proc.stderr or proc.stdout).strip()[:300]}")
    return proc


def _urls(text: str) -> list[str]:
    return URL_RE.findall(text or "")


def retry_delays() -> list[float]:
    """Wait 20 then 40 seconds by default; `RELEASE_CHECKER_RETRY_DELAYS` lets the test run without waiting."""
    raw = os.environ.get(RETRY_DELAYS_ENV, DEFAULT_RETRY_DELAYS)
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    try:
        delays = [float(p) for p in parts[:MAX_ATTEMPTS - 1]]
    except ValueError as exc:
        raise Fail(f"{RETRY_DELAYS_ENV} must be comma-separated numbers: {raw!r}") from exc
    while len(delays) < MAX_ATTEMPTS - 1:
        delays.append(0.0)
    return delays


def validate_inputs() -> dict:
    """All pre-publish checks; returns the context used by the publish loop."""
    tag = _env("TAG")
    if not tag.startswith("checker-v") or len(tag) == len("checker-v"):
        raise Fail(f"TAG {tag!r} is not a checker-v* tag")
    version = tag[len("checker-v"):]
    wheel_name = f"arabic_pdf_check-{version}-py3-none-any.whl"

    wheel_dir = os.environ.get("WHEEL_DIR", "wheel")
    entries = sorted(os.listdir(wheel_dir)) if os.path.isdir(wheel_dir) else []
    if entries != [wheel_name]:
        raise Fail(f"wheel artifact must contain only {wheel_name}; found {entries}")
    wheel_path = os.path.join(wheel_dir, wheel_name)
    digest = _sha256_file(wheel_path)
    expected = _env("WHEEL_SHA256").lower()
    if digest != expected:
        raise Fail(f"wheel sha256 {digest} does not match the build digest {expected}")

    notes = os.path.join("docs", "releases", f"{tag}.md")
    if not os.path.isfile(notes):
        raise Fail(f"notes file {notes} is missing")
    if not open(notes, encoding="utf-8").read().strip():
        raise Fail(f"notes file {notes} is empty")

    readme = os.path.join("arabic_pdf_check", "README.md")
    if not os.path.isfile(readme):
        raise Fail(f"README {readme} is missing")
    gh_repo = _env("GH_REPO")
    expected_url = f"https://github.com/{gh_repo}/releases/download/{tag}/{wheel_name}"
    for source, path in (("README", readme), ("notes", notes)):
        text = open(path, encoding="utf-8").read()
        download_urls = [u for u in _urls(text) if "/releases/download/checker-v" in u]
        if not download_urls:
            raise Fail(f"{source} ({path}) has no install link to releases/download/checker-v…")
        for url in download_urls:
            if url != expected_url:
                raise Fail(f"{source} ({path}) install link {url} does not equal {expected_url}")

    commit = _tagged_commit(tag)
    ancestor_check(commit)
    return {"tag": tag, "version": version, "wheel_name": wheel_name, "wheel_path": wheel_path,
            "digest": digest, "notes": notes, "gh_repo": gh_repo}


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True)


def _tagged_commit(tag: str) -> str:
    # `rev-list -n 1` resolves the tag to its commit without stamping the head from a private git call
    # (evidence-provenance guard: producers take the head from pipeline_commit, never their own call).
    proc = _git("rev-list", "-n", "1", tag)
    commit = proc.stdout.strip()
    if proc.returncode != 0 or not commit:
        raise Fail(f"tagged commit for {tag} was not found in git: {(proc.stderr or proc.stdout).strip()[:200]}")
    return commit


def ancestor_check(commit: str) -> None:
    """The tagged commit must be an ancestor of origin/main; exit 1 and any other failure are named apart."""
    ref = _git("show-ref", "--verify", "--hash", "refs/remotes/origin/main")
    if ref.returncode != 0 or not ref.stdout.strip():
        raise Fail("cannot verify the tagged commit is on origin/main: origin/main is not available "
                   "(fetch-depth: 0 is needed)")
    proc = _git("merge-base", "--is-ancestor", commit, "refs/remotes/origin/main")
    if proc.returncode == 0:
        return
    if proc.returncode == 1:
        raise Fail(f"tagged commit {commit} is not on origin/main")
    raise Fail(f"cannot verify the tagged commit is on origin/main (git merge-base exit {proc.returncode}: "
               f"{(proc.stderr or proc.stdout).strip()[:200]})")


def read_releases(tag: str, gh_repo: str) -> list[dict]:
    """All releases whose `tag_name` equals `tag` exactly; any read error is a retryable server error."""
    proc = _run_gh(["api", "--paginate", f"repos/{gh_repo}/releases?per_page=100"])
    if proc.returncode != 0:
        raise ServerError(f"reading releases failed: {(proc.stderr or proc.stdout).strip()[:300]}")
    try:
        data = json.loads(proc.stdout or "[]")
    except ValueError as exc:
        raise ServerError(f"reading releases returned invalid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ServerError("reading releases did not return a list")
    return [r for r in data if isinstance(r, dict) and r.get("tag_name") == tag]


def _asset_names(release: dict) -> list[str]:
    return [a.get("name") for a in (release.get("assets") or []) if isinstance(a, dict)]


def _all_assets(release: dict) -> list[dict]:
    return [a for a in (release.get("assets") or []) if isinstance(a, dict)]


def download_release_asset(tag: str, wheel_name: str, dest_dir: str) -> str:
    """Download the release asset into `dest_dir` and return its local path."""
    proc = _run_gh(["release", "download", tag, "--pattern", wheel_name, "--dir", dest_dir, "--clobber"])
    if proc.returncode != 0:
        raise ServerError(f"downloading release asset {wheel_name} failed: "
                          f"{(proc.stderr or proc.stdout).strip()[:300]}")
    path = os.path.join(dest_dir, wheel_name)
    if not os.path.isfile(path):
        raise Fail(f"release asset {wheel_name} was not downloaded")
    return path


def verify_asset_digest(tag: str, wheel_name: str, expected_digest: str, dest_dir: str | None = None) -> str | None:
    """Download the release's wheel and compare its SHA-256 with `expected_digest`.

    With `dest_dir` the verified wheel is kept there and its path is returned; without it the download
    lives in a temporary directory and is removed, preserving the caller's previous behaviour.
    """
    if dest_dir is not None:
        os.makedirs(dest_dir, exist_ok=True)
        path = download_release_asset(tag, wheel_name, dest_dir)
        _compare_asset_digest(wheel_name, path, expected_digest)
        return path
    with tempfile.TemporaryDirectory(prefix="release-asset-") as tmp:
        path = download_release_asset(tag, wheel_name, tmp)
        _compare_asset_digest(wheel_name, path, expected_digest)
    return None


def _compare_asset_digest(wheel_name: str, path: str, expected_digest: str) -> None:
    got = _sha256_file(path)
    if got != expected_digest:
        raise Fail(f"release asset {wheel_name} sha256 {got} differs from the build digest {expected_digest}")


def _check_single_wheel(release: dict, wheel_name: str, where: str) -> None:
    names = _asset_names(release)
    if names != [wheel_name]:
        raise Fail(f"{where} release assets are {names}, expected only [{wheel_name}]")
    asset = _all_assets(release)[0]
    if asset.get("state") != "uploaded":
        raise Fail(f"{where} release asset state is {asset.get('state')!r}, not 'uploaded'")


def finish_draft(release: dict, ctx: dict) -> None:
    """Upload (draft only, --clobber allowed here), verify, then publish the draft."""
    tag, wheel_name, wheel_path = ctx["tag"], ctx["wheel_name"], ctx["wheel_path"]
    notes, gh_repo, digest = ctx["notes"], ctx["gh_repo"], ctx["digest"]
    wrong = [n for n in _asset_names(release) if n != wheel_name]
    if wrong:
        raise Fail(f"draft release has another file: {wrong} — refusing to delete or touch it")
    proc = _run_gh(["release", "upload", tag, wheel_path, "--clobber"])
    if proc.returncode != 0:
        raise ServerError(f"uploading {wheel_name} failed: {(proc.stderr or proc.stdout).strip()[:300]}")
    matches = read_releases(tag, gh_repo)
    if len(matches) != 1:
        raise ServerError(f"expected one draft release for {tag}, read {len(matches)}")
    release = matches[0]
    if not release.get("draft"):
        raise Fail(f"release {tag} stopped being a draft while being uploaded to")
    wrong = [n for n in _asset_names(release) if n != wheel_name]
    if wrong:
        raise Fail(f"draft release has another file: {wrong} — refusing to delete or touch it")
    _check_single_wheel(release, wheel_name, "draft")
    verify_asset_digest(tag, wheel_name, digest)
    proc = _run_gh(["release", "edit", tag, "--draft=false", "--latest=false", "--prerelease=false",
                    "--notes-file", notes])
    if proc.returncode != 0:
        raise ServerError(f"publishing draft {tag} failed: {(proc.stderr or proc.stdout).strip()[:300]}")
    # A read that still reports the draft right after the edit is retried with the same waits before failing.
    delays = retry_delays()
    matches = []
    for i in range(MAX_ATTEMPTS):
        if i > 0:
            time.sleep(delays[i - 1])
        matches = read_releases(tag, gh_repo)
        if len(matches) != 1:
            raise ServerError(f"expected one release for {tag} after publishing, read {len(matches)}")
        if not matches[0].get("draft"):
            break
    if not matches or matches[0].get("draft"):
        raise Fail(f"release {tag} is still a draft after gh release edit")
    _check_single_wheel(matches[0], wheel_name, "published")


def create_draft(ctx: dict) -> None:
    """Create the release as a draft with the wheel. Called at most once per run; the caller reads state."""
    proc = _run_gh(["release", "create", ctx["tag"], ctx["wheel_path"], "--draft", "--verify-tag",
                    "--latest=false", "--notes-file", ctx["notes"]])
    if proc.returncode != 0:
        raise ServerError(f"creating draft release {ctx['tag']} failed: "
                          f"{(proc.stderr or proc.stdout).strip()[:300]}")


def wait_for_release(tag: str, gh_repo: str, delays: list[float]) -> dict | None:
    """Read the release list with waits until the release appears; returns None if it never appears.

    The caller never calls create again once the release is known in this run; a missing list entry is a lag.
    """
    for i in range(MAX_ATTEMPTS):
        if i > 0:
            time.sleep(delays[i - 1])
        matches = read_releases(tag, gh_repo)
        if len(matches) > 1:
            raise Fail(f"more than one release has tag_name {tag} ({len(matches)})")
        if matches:
            return matches[0]
    return None


def require_published(release: dict, ctx: dict) -> None:
    """A published release succeeds only when it already holds the one wheel with the build digest."""
    if release.get("draft"):
        raise Fail(f"release {ctx['tag']} is a draft")
    _check_single_wheel(release, ctx["wheel_name"], "published")
    verify_asset_digest(ctx["tag"], ctx["wheel_name"], ctx["digest"])


def verify_latest(gh_repo: str, delays: list[float]) -> None:
    """The last step of every success path: `releases/latest` succeeds and is a `v<digit>` release."""
    last = ""
    for i in range(MAX_ATTEMPTS):
        if i > 0:
            time.sleep(delays[i - 1])
        proc = _run_gh(["api", f"repos/{gh_repo}/releases/latest"])
        if proc.returncode == 0 and proc.stdout.strip():
            try:
                data = json.loads(proc.stdout)
            except ValueError as exc:
                last = f"invalid JSON: {exc}"
                continue
            tag_name = data.get("tag_name") if isinstance(data, dict) else None
            if not isinstance(tag_name, str) or not V_TAG_RE.match(tag_name):
                raise Fail(f"releases/latest tag_name is {tag_name!r}, not a v<digit> release")
            return
        last = (proc.stderr or proc.stdout).strip()[:200] if proc.returncode != 0 else "empty response"
    raise Fail(f"could not read releases/latest after {MAX_ATTEMPTS} attempts: {last}")


def publish(ctx: dict) -> None:
    last = ""
    delays = retry_delays()
    # `created` means "the release is known in this run": true after a successful create OR after any read
    # that found the tag. Once true, create is never called again — a missing list entry is only a lag.
    created = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            matches = read_releases(ctx["tag"], ctx["gh_repo"])
            if len(matches) > 1:
                raise Fail(f"more than one release has tag_name {ctx['tag']} ({len(matches)})")
            if matches:
                created = True
            if not matches:
                just_created = False
                if not created:
                    create_draft(ctx)
                    created = True
                    just_created = True
                release = wait_for_release(ctx["tag"], ctx["gh_repo"], delays)
                if release is None:
                    raise Fail(f"release {ctx['tag']} did not appear in the release list after "
                               + ("gh release create" if just_created else "a server error"))
                if just_created and not release.get("draft"):
                    raise Fail(f"release {ctx['tag']} was created without --draft")
                matches = [release]
            if matches[0].get("draft"):
                finish_draft(matches[0], ctx)
            else:
                require_published(matches[0], ctx)
            verify_latest(ctx["gh_repo"], delays)
            return
        except ServerError as exc:
            last = str(exc)
            print(f"release-checker: attempt {attempt}/{MAX_ATTEMPTS}: {exc}", file=sys.stderr)
            if attempt < MAX_ATTEMPTS:
                time.sleep(delays[attempt - 1])
    raise Fail(f"server error after {MAX_ATTEMPTS} attempts: {last}")


def main() -> int:
    try:
        ctx = validate_inputs()
        publish(ctx)
    except Fail as exc:
        print(f"release-checker: {exc}", file=sys.stderr)
        return 1
    print(f"release-checker: {ctx['tag']} is published and verified "
          f"({ctx['wheel_name']}, sha256 {ctx['digest']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
