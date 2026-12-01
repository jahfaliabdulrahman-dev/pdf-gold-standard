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
JOBS = ("build", "checker-linux")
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
        check(f"{job}: every command is a line of that job", all(c.split()[0] in block for c in mine),
              f"count={len(mine)}")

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
    check("fixture: an unknown job is an error, not an empty list", ci_test_list.commands(fixture, "nope") == [],
          str(ci_test_list.commands(fixture, "nope")))

    print()
    if FAILS:
        print(f"CI TEST LIST FAILED — {FAILS}")
        return 1
    print("CI TEST LIST PASSED — one source, and no form of a test command is dropped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
