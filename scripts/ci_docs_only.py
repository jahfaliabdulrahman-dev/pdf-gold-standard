"""Fail-safe detector for pure prose-documentation changes in CI."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ALLOWED_EXACT = frozenset({
    "ROADMAP.md",
})

ALLOWED_PREFIXES = (
    "docs/",
    "experiments/",
)

EXCLUDED_DOCS = frozenset({
    "docs/invoice/fields.md",
    "docs/invoice/README.md",
})


def _normalize(path: str) -> str:
    p = path.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def is_doc_path(path: str) -> bool:
    """Return True only when *path* is an explicitly safe prose markdown file."""
    p = _normalize(path)
    if not p or p.startswith("/") or ".." in p.split("/"):
        return False
    if p in ALLOWED_EXACT:
        return True
    if p in EXCLUDED_DOCS:
        return False
    return any(p.startswith(prefix) for prefix in ALLOWED_PREFIXES) and p.endswith(".md")


def is_docs_only(paths: list[str]) -> bool:
    """Return True iff *paths* is non-empty and every entry is a safe prose doc."""
    if not paths:
        return False
    return all(is_doc_path(p) for p in paths)


def _is_zero_sha(sha: str) -> bool:
    s = sha.strip()
    return not s or set(s) == {"0"}


def diff_paths(base: str, head: str, repo_root: Path = ROOT) -> list[str] | None:
    """Return changed file paths between *base* and *head*, or None on failure/unsafe SHA."""
    if _is_zero_sha(base) or _is_zero_sha(head):
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "diff", "--name-only", f"{base}...{head}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return [line for line in proc.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--paths", nargs="*", help="Explicit file paths to classify.")
    group.add_argument("--diff", nargs=2, metavar=("BASE", "HEAD"), help="Git revisions to diff.")
    args = parser.parse_args(argv)

    if args.paths is not None:
        result = is_docs_only(args.paths)
    else:
        changed = diff_paths(args.diff[0], args.diff[1])
        result = False if changed is None else is_docs_only(changed)

    print("true" if result else "false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
