#!/usr/bin/env python3
"""The release job publishes four exact asset names from three named artifacts — checked dry, with a bite.

The release step is the one place a renamed artifact or a stale file name ships to the public release page,
and no built document can exercise it on a pull request (`release` is skipped without a tag). This check
reads the `release` job out of `.github/workflows/build-pdf.yml` and asserts the contract:

  * the three artifacts it downloads: `guide-v3-pdf`, `report-pdf`, `reading-copy-${{ github.sha }}`;
  * the two reading-copy extractions: `dist/guide.epub` → `guide-reading-copy.epub`,
    `dist/report.epub` → `report-reading-copy.epub`;
  * a `test -s` guard over the four literal names before publishing;
  * `gh release upload` / `gh release create` publishing exactly those four names, and no old name.

The negative controls mutate the job text (one artifact name, one asset name, one copy source) and require
the same checker to name the defect — a guard that cannot fail is decoration.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ci_test_list  # noqa: E402

ASSETS = ["guide-v3-ar.pdf", "guide-reading-copy.epub", "report.pdf", "report-reading-copy.epub"]
ARTIFACTS = ["guide-v3-pdf", "report-pdf", "reading-copy-${{ github.sha }}"]
COPIES = [
    ("dist/guide.epub", "guide-reading-copy.epub"),
    ("dist/report.epub", "report-reading-copy.epub"),
]
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def problems(job_text: str) -> list[str]:
    """Every missing piece of the release contract, by name — the checker and its controls share it."""
    out = []
    for artifact in ARTIFACTS:
        if not any(line.strip() == f"name: {artifact}" for line in job_text.splitlines()):
            out.append(f"artifact {artifact!r} is not downloaded by the release job")
    if "path: dist" not in job_text:
        out.append("the reading-copy artifact is not downloaded into 'dist'")
    for src, dst in COPIES:
        if f"cp {src} {dst}" not in job_text:
            out.append(f"missing copy {src} -> {dst}")
    for asset in ASSETS:
        if asset not in job_text:
            out.append(f"asset {asset!r} is not named in the release job")
    if "for f in " + " ".join(ASSETS) + "; do" not in job_text:
        out.append("the test -s loop does not enumerate the four literal names")
    if 'ASSETS="' + " ".join(ASSETS) + '"' not in job_text:
        out.append("ASSETS does not hold the four literal names")
    if "gh release upload \"$TAG\" $ASSETS --clobber" not in job_text:
        out.append("gh release upload does not use $ASSETS")
    if "gh release create \"$TAG\" $ASSETS --generate-notes" not in job_text:
        out.append("gh release create does not use $ASSETS")
    if "guide-v2" in job_text:
        out.append("old guide-v2 name remains in the release job")
    return out


def main() -> int:
    text = open(ci_test_list.WORKFLOW, encoding="utf-8").read()
    job = "\n".join(ci_test_list.job_block(text, "release"))
    check("release job is present", bool(job.strip()))

    bad = problems(job)
    check("the release job satisfies the four-asset contract", not bad, "; ".join(bad))

    # Negative controls: each mutation must be reported by the same checker.
    controls = [
        ("artifact renamed", job.replace("name: guide-v3-pdf", "name: guide-v2-pdf")),
        ("reading-copy artifact renamed", job.replace("reading-copy-${{ github.sha }}", "reading-copy-old")),
        ("asset renamed", job.replace("guide-reading-copy.epub", "guide.epub")),
        ("copy source changed", job.replace("cp dist/report.epub report-reading-copy.epub",
                                            "cp dist/other.epub report-reading-copy.epub")),
        ("stale guide-v2 name", job + "\n# guide-v2\n"),
    ]
    for name, mutated in controls:
        if mutated == job:
            check(f"control applies: {name}", False, "mutation changed nothing")
            continue
        found = problems(mutated)
        check(f"control bites: {name}", bool(found), "no problem reported")

    print()
    if FAILS:
        print(f"RELEASE ASSETS FAILED — {FAILS}")
        return 1
    print("RELEASE ASSETS PASSED — the release job names the three artifacts and the four published files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
