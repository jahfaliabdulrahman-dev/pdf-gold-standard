#!/usr/bin/env python3
"""The release job publishes four exact asset names from three named artifacts — checked dry, with a bite.

The release step is the one place a renamed artifact or a stale file name ships to the public release page,
and no built document can exercise it on a pull request (`release` is skipped without a tag). This check
reads the `release` job out of `.github/workflows/build-pdf.yml` and asserts the contract:

  * the three artifacts it downloads: `guide-v3-pdf`, `report-pdf`, `reading-copy-${{ github.sha }}`,
    with the reading-copy artifact extracted into `dist`;
  * the two reading-copy copies (as executable shell, not a spelling list): `dist/guide.epub` →
    `guide-reading-copy.epub`, `dist/report.epub` → `report-reading-copy.epub`;
  * a real `test -s` guard over the four literal names before publishing — proven by running the
    collect step itself on a zero-byte input (it must fail) and on a commented-out copy (it must fail);
  * `gh release upload` / `gh release create` publishing exactly `$ASSETS`, whose assignment holds the
    four literal names and nothing else; an extra asset or a literal file on a `gh release` line fails.

Controls mutate the workflow text and require the same checker (and, for the collect step, the real shell
execution) to name the defect — a guard that cannot fail is decoration.
"""
import os
import re
import shlex
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ci_test_list  # noqa: E402

ASSETS = ["guide-v3-ar.pdf", "guide-reading-copy.epub", "report.pdf", "report-reading-copy.epub"]
ARTIFACTS = ["guide-v3-pdf", "report-pdf", "reading-copy-${{ github.sha }}"]
COPIES = [
    ("dist/guide.epub", "guide-reading-copy.epub"),
    ("dist/report.epub", "report-reading-copy.epub"),
]
COLLECT_STEP = "Collect the four release files under their literal names"
PUBLISH_STEP = "Publish release"
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def step_run(job_text: str, step_name: str):
    """The `run:` shell script of a named step in the job block, dedented; None when absent."""
    lines = job_text.splitlines()
    start = None
    base = None
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)-\s+name:\s*" + re.escape(step_name) + r"\s*$", line)
        if m:
            start, base = i, len(m.group(1))
            break
    if start is None or base is None:
        return None
    block = []
    for line in lines[start + 1:]:
        m = re.match(r"^(\s*)-\s+", line)
        if m and len(m.group(1)) <= base:
            break
        block.append(line)
    for i, line in enumerate(block):
        if re.match(r"^\s*run:\s*\|", line):
            run_indent = _indent(line)
            script = []
            for body in block[i + 1:]:
                if not body.strip():
                    script.append("")
                    continue
                if _indent(body) <= run_indent:
                    break
                script.append(body)
            indents = [_indent(s) for s in script if s.strip()]
            if not indents:
                return ""
            cut = min(indents)
            return "\n".join(s[cut:] if s.strip() else "" for s in script)
    return None


def shell_lines(script: str):
    """Non-comment shell lines of a script (full-line `#` comments dropped)."""
    return [line.strip() for line in script.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def artifact_problems(job_text: str):
    out = []
    lines = job_text.splitlines()
    for artifact in ARTIFACTS:
        hits = [i for i, line in enumerate(lines)
                if line.strip() == f"name: {artifact}" and not line.lstrip().startswith("#")]
        if not hits:
            out.append(f"artifact {artifact!r} is not downloaded by the release job")
            continue
        if artifact.startswith("reading-copy-"):
            window = "\n".join(lines[hits[0]: hits[0] + 6])
            if not any(line.strip() == "path: dist" for line in window.splitlines()):
                out.append(f"artifact {artifact!r} is not downloaded into 'dist'")
    return out


def publish_problems(job_text: str):
    out = []
    collect = step_run(job_text, COLLECT_STEP)
    if collect is None:
        out.append(f"missing step: {COLLECT_STEP}")
    else:
        clean = shell_lines(collect)
        for src, dst in COPIES:
            if f"cp {src} {dst}" not in clean:
                out.append(f"missing executable copy {src} -> {dst}")
        wanted_loop = "for f in " + " ".join(ASSETS) + "; do"
        if wanted_loop not in clean:
            out.append("the test -s loop does not enumerate the four literal names")
        if 'test -s "$f"' not in clean:
            out.append('missing executable test -s "$f" guard')
    publish = step_run(job_text, PUBLISH_STEP)
    if publish is None:
        out.append(f"missing step: {PUBLISH_STEP}")
        return out
    clean = shell_lines(publish)
    wanted_assets = 'ASSETS="' + " ".join(ASSETS) + '"'
    if wanted_assets not in clean:
        out.append("ASSETS does not hold exactly the four literal names")
    seen = {"upload": 0, "create": 0}
    for line in clean:
        try:
            tokens = shlex.split(line, comments=True)
        except ValueError as exc:
            out.append(f"unparseable shell line: {line!r} ({exc})")
            continue
        if tokens[:2] != ["gh", "release"] or len(tokens) < 4:
            continue
        sub = tokens[2]
        if sub not in seen:
            continue
        seen[sub] += 1
        args = []
        for tok in tokens[4:]:
            if tok in ("&&", "||", ";", "|", ">", ">>"):
                break
            args.append(tok)
        asset_args = [tok for tok in args if not tok.startswith("-")]
        if asset_args != ["$ASSETS"]:
            out.append(f"gh release {sub} publishes {asset_args!r}, not only $ASSETS")
    for sub in ("upload", "create"):
        if not seen[sub]:
            out.append(f"gh release {sub} command is missing")
    if "guide-v2" in job_text:
        out.append("old guide-v2 name remains in the release job")
    return out


def problems(job_text: str):
    return artifact_problems(job_text) + publish_problems(job_text)


def run_collect(collect: str, fixture: dict):
    """Run the workflow's collect step under bash in a temp dir with the named source files."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in fixture.items():
            path = os.path.join(tmp, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
        proc = subprocess.run(["bash", "-euo", "pipefail", "-c", collect], cwd=tmp,
                              capture_output=True, text=True, timeout=30)
        produced = {}
        for name in ASSETS:
            path = os.path.join(tmp, name)
            produced[name] = os.path.getsize(path) if os.path.exists(path) else None
        return proc.returncode, proc.stderr, produced


GOOD_FIXTURE = {
    "guide-v3-ar.pdf": b"%PDF-guide",
    "report.pdf": b"%PDF-report",
    "dist/guide.epub": b"PK-guide",
    "dist/report.epub": b"PK-report",
}


def main() -> int:
    text = open(ci_test_list.WORKFLOW, encoding="utf-8").read()
    job = "\n".join(ci_test_list.job_block(text, "release"))
    check("release job is present", bool(job.strip()))

    bad = problems(job)
    check("the release job satisfies the four-asset contract", not bad, "; ".join(bad))

    collect = step_run(job, COLLECT_STEP)
    check("collect step script is extractable", bool(collect and collect.strip()))
    if collect:
        rc, err, produced = run_collect(collect, GOOD_FIXTURE)
        expected_sizes = {ASSETS[0]: len(GOOD_FIXTURE["guide-v3-ar.pdf"]),
                          ASSETS[1]: len(GOOD_FIXTURE["dist/guide.epub"]),
                          ASSETS[2]: len(GOOD_FIXTURE["report.pdf"]),
                          ASSETS[3]: len(GOOD_FIXTURE["dist/report.epub"])}
        check("collect step succeeds and produces the four literal outputs with source bytes",
              rc == 0 and produced == expected_sizes, f"rc={rc} produced={produced} err={err[-200:]}")
        missing = dict(GOOD_FIXTURE)
        missing.pop("dist/guide.epub")
        rc, err, _ = run_collect(collect, missing)
        check("collect step fails when a reading-copy source is missing", rc != 0, "exit 0 on missing input")
        zero = dict(GOOD_FIXTURE)
        zero["report.pdf"] = b""
        rc, err, _ = run_collect(collect, zero)
        check("collect step fails on a zero-byte asset (test -s bites)", rc != 0,
              "exit 0 on zero-byte report.pdf")

    # Negative controls: each mutation must be reported by the same checker.
    controls = [
        ("artifact renamed", job.replace("name: guide-v3-pdf", "name: guide-v2-pdf")),
        ("reading-copy artifact renamed", job.replace("reading-copy-${{ github.sha }}", "reading-copy-old")),
        ("asset renamed", job.replace("guide-reading-copy.epub", "guide.epub")),
        ("copy source changed",
         job.replace("cp dist/report.epub report-reading-copy.epub", "cp dist/other.epub report-reading-copy.epub")),
        ("copy commented out",
         job.replace("cp dist/guide.epub guide-reading-copy.epub", "# cp dist/guide.epub guide-reading-copy.epub")),
        ("stale guide-v2 name", job + "\n# guide-v2\n"),
        ("extra asset on gh release upload",
         job.replace('gh release upload "$TAG" $ASSETS --clobber && exit 0',
                     'gh release upload "$TAG" $ASSETS --clobber && exit 0\n'
                     '              gh release upload "$TAG" report-print.pdf --clobber')),
    ]
    for name, mutated in controls:
        if mutated == job:
            check(f"control applies: {name}", False, "mutation changed nothing")
            continue
        found = problems(mutated)
        check(f"control bites: {name}", bool(found), "no problem reported")

    # A disabled test -s line must also be caught by execution on the zero-byte fixture.
    if collect:
        disabled_job = job.replace('test -s "$f"', "true")
        disabled_script = step_run(disabled_job, COLLECT_STEP)
        check("test -s control applies", disabled_job != job and disabled_script != collect)
        check("disabled test -s is reported statically",
              any("test -s" in p for p in problems(disabled_job)), "no problem reported")
        zero = dict(GOOD_FIXTURE)
        zero["report.pdf"] = b""
        rc, _err, _ = run_collect(disabled_script, zero)
        check("disabled test -s would pass the zero-byte fixture (so the active guard is what bites)",
              rc == 0, "the execution check cannot distinguish the disabled guard")

    print()
    if FAILS:
        print(f"RELEASE ASSETS FAILED — {FAILS}")
        return 1
    print("RELEASE ASSETS PASSED — the release job names the three artifacts and publishes exactly the four files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
