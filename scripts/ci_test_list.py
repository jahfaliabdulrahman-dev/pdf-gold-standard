#!/usr/bin/env python3
"""The checker's test commands, read FROM the workflow — one source for CI and for the Linux reproduction.

WHY THIS EXISTS (PR-12): the committed Linux log (`measurements/pr11/checker-linux-9121902.log`) came from a
`docker run` whose test list was a HAND COPY of `.github/workflows/build-pdf.yml`, and the copy had already
drifted — `test_no_owner_names.py` runs with `--self-test` in the workflow and without it in the copy. A
reproduction that runs a different list is a second measurement wearing the first one's name. The list now has
ONE source (the `checker-linux` job's own lines) and two consumers (CI, and this script for the container).

Usage:
  python3 scripts/ci_test_list.py                      # print the commands, one per line
  python3 scripts/ci_test_list.py --run                # print and run them, failing on the first non-zero exit
  python3 scripts/ci_test_list.py --job build          # another job's list (default: checker-linux)

The parser is deliberately dumb — a line is a command when it starts (after indentation) with `python3 ` or
`run: python3 ` and names a test under `scripts/`, `conformance/tests/` or `arabic_pdf_check/tests/`. Both
spellings matter: the `checker-linux` job lists one command per line, and the `build` job also has inline
`run: python3 …` steps (`test_fix_text_layer_parity.py`, `test_vocalised.py`) that the first version of this
parser silently dropped — the same class of drift it exists to end, in the extractor itself. Anything else in
the job (installs, `-m` entry points, non-test scripts) is that job's business, not the test list.
"""
import argparse
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WORKFLOW = os.path.join(REPO, ".github", "workflows", "build-pdf.yml")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
TEST = re.compile(r"^\s+(?:-\s+)?(?:run:\s*)?"
                  r"((?:[A-Za-z_][A-Za-z0-9_]*=\S+[ \t]+)*python3[ \t]+"
                  r"(?:scripts|conformance/tests|arabic_pdf_check/tests)/\S*test_\S*\.py(?:[ \t]+.*)?)$")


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
    """The job's test commands as written — `python3 …`, with any `NAME=value` prefix — deduplicated."""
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
        print("\n".join(list_))
        return 0
    for i, command in enumerate(list_, 1):
        print(f"[{i}/{len(list_)}] {command}", flush=True)
        # bash, because a `run:` step IS a shell command and one of them carries a `PDF_SPEC=…` prefix. The text
        # comes from this repository's own workflow, never from a caller; the shell is the same one CI uses.
        # The flags GitHub gives a `run:` step: no profile, no rc, -e, pipefail. `bash -c` alone has
        # neither -e nor pipefail, so a `cmd | tee log` line would pass here and fail in CI.
        result = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", command],
                                cwd=REPO)
        if result.returncode != 0:
            print(f"FAILED ({result.returncode}): {command}", file=sys.stderr)
            return result.returncode
    print(f"ALL_OK — {len(list_)} command(s) from job {a.job!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
