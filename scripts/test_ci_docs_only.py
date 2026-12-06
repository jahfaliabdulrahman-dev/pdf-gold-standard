"""Tests for scripts/ci_docs_only.py fail-safe prose-documentation classifier."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ci_docs_only  # noqa: E402

FAILS: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"PASS  {name}")
    else:
        msg = f"FAIL  {name}" + (f": {detail}" if detail else "")
        print(msg)
        FAILS.append(msg)


def main() -> int:
    # Positive controls: safe prose markdown only
    check("ROADMAP.md alone", ci_docs_only.is_docs_only(["ROADMAP.md"]))
    check("docs plan markdown", ci_docs_only.is_docs_only(["docs/checker-v0/01-plan.md"]))
    check("experiments findings markdown", ci_docs_only.is_docs_only(["experiments/f2d/FINDINGS.md"]))
    check(
        "multiple safe prose docs",
        ci_docs_only.is_docs_only([
            "ROADMAP.md",
            "docs/checker-v0/01-plan.md",
            "experiments/f2d/FINDINGS.md",
        ]),
    )
    check("normalized ./ prefix", ci_docs_only.is_docs_only(["./ROADMAP.md"]))

    # Negative controls: empty, CI-checked docs, fixtures, code, workflows, mixed
    check("empty diff is false", not ci_docs_only.is_docs_only([]))
    check("README.md (checked by CI grep) is false", not ci_docs_only.is_docs_only(["README.md"]))
    check("docs/invoice/fields.md is false", not ci_docs_only.is_docs_only(["docs/invoice/fields.md"]))
    check("docs/invoice/README.md is false", not ci_docs_only.is_docs_only(["docs/invoice/README.md"]))
    check("docs/invoice/gate-names.json is false", not ci_docs_only.is_docs_only(["docs/invoice/gate-names.json"]))
    check(
        "docs/checker-v0/foreign/lo-arabic-body.html is false",
        not ci_docs_only.is_docs_only(["docs/checker-v0/foreign/lo-arabic-body.html"]),
    )
    check(
        "workflow edit is false",
        not ci_docs_only.is_docs_only([".github/workflows/build-pdf.yml"]),
    )
    check(
        "mixed docs + python code is false",
        not ci_docs_only.is_docs_only(["ROADMAP.md", "scripts/ci_docs_only.py"]),
    )
    check("path traversal is false", not ci_docs_only.is_docs_only(["docs/../README.md"]))
    check("absolute path is false", not ci_docs_only.is_docs_only(["/ROADMAP.md"]))

    # CLI fail-safe checks (zero SHA & invalid SHA never return true or crash)
    proc_zero = subprocess.run(
        [sys.executable, str(HERE / "ci_docs_only.py"), "--diff", "0" * 40, "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    check(
        "CLI zero base SHA returns false with exit 0",
        proc_zero.returncode == 0 and proc_zero.stdout.strip() == "false",
        f"rc={proc_zero.returncode} out={proc_zero.stdout!r}",
    )

    proc_bad = subprocess.run(
        [sys.executable, str(HERE / "ci_docs_only.py"), "--diff", "nonexistent-sha-1", "nonexistent-sha-2"],
        capture_output=True,
        text=True,
        check=False,
    )
    check(
        "CLI bad SHA returns false with exit 0",
        proc_bad.returncode == 0 and proc_bad.stdout.strip() == "false",
        f"rc={proc_bad.returncode} out={proc_bad.stdout!r}",
    )

    if FAILS:
        print(f"\n{len(FAILS)} check(s) failed")
        return 1
    print("\nall ci_docs_only checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
