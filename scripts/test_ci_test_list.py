#!/usr/bin/env python3
"""`ci_test_list` reads the CI test commands — and must not silently drop one (PR-12).

Why this exists: the committed `checker-linux` log was produced by a container command whose test list was a HAND
COPY of the workflow, and the copy had already drifted (it lost `test_no_owner_names.py --self-test`). The fix
extracts the list from the workflow instead. Then a structure review measured that the extractor had the SAME
defect one level down: its regex required a line to START with `python3`, so the `build` job's inline
`run: python3 scripts/test_vocalised.py` steps were invisible — 56 commands instead of 58, silently.

So this test does not merely call the parser. It asserts the PROPERTY the parser exists for, with a deliberately
dumb second reader as the witness:

  · every line of a job that mentions `python3` and a test path is returned by `commands()` — no form is dropped;
  · every command returned is really in the job block (nothing invented), and no non-test script is captured;
  · a fixture job containing both spellings (`python3 …` and `run: python3 …`, plus `- name:` list items) parses
    to exactly the two test paths — a parser change that breaks either form fails here.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ci_test_list                                                                 # noqa: E402

DUMB = re.compile(r"((?:[A-Za-z_][A-Za-z0-9_]*=\S+[ \t]+)*python3[ \t]+"
                  r"(?:scripts|conformance/tests|arabic_pdf_check/tests)/\S*test_\S*\.py(?:[ \t]+.*)?)\s*$")
JOBS = ("build-guide", "build-reports", "reading-copy", "build-invoice", "build-conformance", "build-checker-tests", "checker-linux")
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    text = open(ci_test_list.WORKFLOW, encoding="utf-8").read()

    for job in JOBS:
        block = "\n".join(ci_test_list.job_block(text, job))
        mine = ci_test_list.commands(text, job)
        # A deliberately LOOSER reader: it searches anywhere on the line, so any command the anchored parser drops
        # (an indentation form, a prefix, a `cd … &&` chain) still shows up here as a difference.
        witness = {match.group(1).strip() for match in (DUMB.search(line) for line in block.splitlines()) if match}
        check(f"{job}: the extractor returns every test command the job names", set(mine) == witness,
              f"dropped: {sorted(witness - set(mine))}, invented: {sorted(set(mine) - witness)}")
        # The full command must appear in the job, not its first word: `all(c.split()[0] in block)` was true for
        # every command because they all start with `python3`, so a fabricated `python3 scripts/test_nothing.py`
        # passed an invariant named "a line of that job".
        check(f"{job}: every command is a line of that job", all(c in block for c in mine), f"count={len(mine)}")
        check(f"{job}: a fabricated command is NOT a line of that job",
              not all(c in block for c in [*mine, "python3 scripts/test_nothing.py"]), f"count={len(mine)}")

    # A test that was in the job at the logged head and is no longer there is the drift this module exists to end.
    # Additions are deliberate (and visible in the diff); a DELETION is silent, so the committed log is the witness.
    import subprocess as _subprocess
    log = os.path.join(ci_test_list.REPO, "docs", "checker-v0", "measurements", "pr12",
                       "checker-linux-753f708.log")
    if os.path.exists(log):
        recorded = {m.group(1).strip() for m in
                    (re.match(r"^\[\d+/\d+\] (.+)$", line) for line in open(log, encoding="utf-8")) if m}
        gone = sorted(recorded - set(ci_test_list.commands(text, "checker-linux")))
        check("checker-linux: no test that ran at the logged head left the job", not gone, str(gone))
    else:
        print(f"SKIP logged-head witness: {log} is absent — a deletion from the job has no witness in this clone")

    # The fixture: both spellings, a list-item form, and a non-test script that must NOT be captured.
    fixture = """jobs:
  fake:
    steps:
      - name: one
        run: python3 scripts/test_alpha.py
      - name: two
        run: |
          python3 conformance/tests/test_beta.py --flag
          python3 scripts/verify_pdf.py not-a-test.pdf
      - run: python3 arabic_pdf_check/tests/test_gamma.py
"""
    got = ci_test_list.commands(fixture, "fake")
    check("fixture: both spellings and the flag survive; a non-test script is excluded",
          got == ["python3 scripts/test_alpha.py",
                  "python3 conformance/tests/test_beta.py --flag",
                  "python3 arabic_pdf_check/tests/test_gamma.py"], str(got))
    check("fixture: an env-prefixed command keeps its prefix",
          ci_test_list.commands("  fake:\n    steps:\n      - run: PDF_SPEC=r python3 scripts/test_delta.py x.pdf\n",
                                "fake") == ["PDF_SPEC=r python3 scripts/test_delta.py x.pdf"],
          str(ci_test_list.commands("  fake:\n    steps:\n      - run: PDF_SPEC=r python3 scripts/test_delta.py x.pdf\n",
                                    "fake")))
    check("fixture: a job name that is a prefix of another returns only its own lines",
          ci_test_list.commands("  check:\n    steps:\n      - run: python3 scripts/test_one.py\n"
                                "  check-linux:\n    steps:\n      - run: python3 scripts/test_two.py\n", "check")
          == ["python3 scripts/test_one.py"],
          str(ci_test_list.commands("  check:\n    steps:\n      - run: python3 scripts/test_one.py\n"
                                    "  check-linux:\n    steps:\n      - run: python3 scripts/test_two.py\n", "check")))

    # The CLI contract an unknown job carries lives in `main()`, not in `commands()`: run it.
    proc = _subprocess.run([sys.executable, os.path.join(ci_test_list.REPO, "scripts", "ci_test_list.py"),
                            "--job", "no-such-job"], capture_output=True, text=True)
    check("cli: an unknown job exits 2 and says the job name is wrong",
          proc.returncode == 2 and "no test command" in proc.stderr and "no-such-job" in proc.stderr,
          f"exit={proc.returncode} stderr={proc.stderr.strip()[:120]}")

    print()
    if FAILS:
        print(f"CI TEST LIST FAILED — {FAILS}")
        return 1
    print("CI TEST LIST PASSED — one source, and no form of a test command is dropped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
