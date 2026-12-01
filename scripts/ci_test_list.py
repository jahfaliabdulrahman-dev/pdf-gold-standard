#!/usr/bin/env python3
"""The checker's test commands, read FROM the workflow — one source for CI and for the Linux reproduction.

WHY THIS EXISTS (PR-12): the committed Linux log (`measurements/pr11/checker-linux-9121902.log`) came from a
`docker run` whose test list was a HAND COPY of `.github/workflows/build-pdf.yml`, and the copy had already
drifted — `test_no_owner_names.py` runs with `--self-test` in the workflow and without it in the copy. A
reproduction that runs a different list is a second measurement wearing the first one's name. The list now has
ONE source (the `checker-linux` job's own lines) and two consumers (CI, and this script for the container).

Usage:
  python3 scripts/ci_test_list.py                 # print the commands, one per line
  python3 scripts/ci_test_list.py --run           # print and run them, failing on the first non-zero exit
  python3 scripts/ci_test_list.py --job checker   # another job's list (default: checker-linux)

The parser is deliberately dumb — a line is a command when it starts (after indentation) with `python3 ` and names
a test under `scripts/`, `conformance/tests/` or `arabic_pdf_check/tests/`. Anything else in the job (installs,
`-m` entry points) is that job's business, not the test list, and is not copied here.
"""
import argparse
import os
import re
import shlex
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WORKFLOW = os.path.join(REPO, ".github", "workflows", "build-pdf.yml")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
TEST = re.compile(r"^\s+python3 ((?:scripts|conformance/tests|arabic_pdf_check/tests)/\S*test_\S*\.py(?:\s+.*)?)$")


def job_block(text: str, job: str) -> list[str]:
    """The lines of one job, from its `  name:` line to the next job at the same indent."""
    lines, inside = [], False
    for line in text.splitlines():
        head = JOB.match(line)
        if head:
            inside = head.group(1) == job
            continue
        if inside:
            lines.append(line)
    return lines


def commands(text: str, job: str) -> list[str]:
    """The job's test commands, in workflow order, deduplicated (a name may appear once per job by contract)."""
    out, seen = [], set()
    for line in job_block(text, job):
        hit = TEST.match(line)
        if hit and hit.group(1) not in seen:
            seen.add(hit.group(1))
            out.append(hit.group(1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", default="checker-linux")
    ap.add_argument("--run", action="store_true", help="execute each command in order, stopping at the first failure")
    a = ap.parse_args()
    text = open(WORKFLOW, encoding="utf-8").read()
    list_ = commands(text, a.job)
    if not list_:
        print(f"no test command found in job {a.job!r} — the parser or the job name is wrong, not the suite",
              file=sys.stderr)
        return 2
    if not a.run:
        print("\n".join(f"python3 {c}" for c in list_))
        return 0
    for i, command in enumerate(list_, 1):
        print(f"[{i}/{len(list_)}] python3 {command}", flush=True)
        # No shell: the line comes from this repository's own workflow (never from a caller), and a list argv
        # cannot be re-interpreted as metacharacters even if a flag gains one later.
        result = subprocess.run([sys.executable, *shlex.split(command)], cwd=REPO)
        if result.returncode != 0:
            print(f"FAILED ({result.returncode}): python3 {command}", file=sys.stderr)
            return result.returncode
    print(f"ALL_OK — {len(list_)} command(s) from job {a.job!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
