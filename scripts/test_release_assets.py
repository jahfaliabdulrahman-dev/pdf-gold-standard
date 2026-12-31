#!/usr/bin/env python3
"""The release job publishes four exact asset names from three named artifacts — checked dry, with a bite.

The release step is the one place a renamed artifact or a stale file name ships to the public release page,
and no built document can exercise it on a pull request (`release` is skipped without a tag). This check
reads the `release` job out of `.github/workflows/build-pdf.yml` and asserts the contract:

  * the three artifacts it downloads: `guide-v3-pdf`, `report-pdf`, `reading-copy-${{ github.sha }}`,
    with the reading-copy artifact extracted into `dist`;
  * the producing jobs upload those same three names and paths (`build-guide` → `guide-v3-pdf` /
    `guide-v3-ar.pdf`, `build-reports` → `report-pdf` / `report.pdf`, `reading-copy` →
    `reading-copy-${{ github.sha }}` with `dist/*.epub` and `dist/guide.epub` + `dist/report.epub` written);
  * the two reading-copy copies (as executable shell, not a spelling list): `dist/guide.epub` →
    `guide-reading-copy.epub`, `dist/report.epub` → `report-reading-copy.epub`;
  * Collect runs before Publish and a real `test -s` guard covers the four literal names — proven by
    running the collect step itself on a zero-byte input (it must fail) and on a commented-out copy;
  * `gh release upload` / `gh release create` publishing exactly `$ASSETS`, whose assignment occurs once
    and holds the four literal names and nothing else; an extra asset, a reassignment/append, or a
    literal file on a `gh release` line fails.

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
PRODUCERS = [
    ("build-guide", "guide-v3-pdf", "guide-v3-ar.pdf"),
    ("build-reports", "report-pdf", "report.pdf"),
    ("reading-copy", "reading-copy-${{ github.sha }}", "dist/*.epub"),
]
COPIES = [
    ("dist/guide.epub", "guide-reading-copy.epub"),
    ("dist/report.epub", "report-reading-copy.epub"),
]
COLLECT_STEP = "Collect the four release files under their literal names"
PUBLISH_STEP = "Publish release"
OLD_GUIDE = "guide-" + "v2"  # built, not spelled: the stale name must be rejected without keeping it in the tree
FAILS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def step_line_index(job_text: str, step_name: str) -> int:
    """Line index of the actual `- name: <step_name>` header, ignoring comments that repeat the name."""
    pattern = re.compile(r"^\s*-\s+name:\s*" + re.escape(step_name) + r"\s*$")
    for i, line in enumerate(job_text.splitlines()):
        if pattern.match(line):
            return i
    return -1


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
    """Non-comment logical shell lines: backslash continuations are joined before matching."""
    out, buf = [], ""
    for raw in script.splitlines():
        line = raw.rstrip()
        if not buf and (not line.strip() or line.lstrip().startswith("#")):
            continue
        if line.endswith("\\"):
            buf += line[:-1].rstrip() + " "
            continue
        line = (buf + line).strip() if buf else line.strip()
        buf = ""
        if line and not line.lstrip().startswith("#"):
            out.append(line)
    if buf.strip():
        out.append(buf.strip())
    return out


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


def artifact_uploads(job_text: str):
    """(name, path) of every `actions/upload-artifact` step in a job block; multiline `path: |` joined."""
    lines = job_text.splitlines()
    specs = []
    i = 0
    while i < len(lines):
        if "uses: actions/upload-artifact" not in lines[i]:
            i += 1
            continue
        base = _indent(lines[i])
        name = None
        path = None
        j = i + 1
        while j < len(lines):
            line = lines[j]
            if line.strip() and _indent(line) < base:
                break
            m = re.match(r"^\s*name:\s*(.+?)\s*$", line)
            if m and name is None:
                name = m.group(1)
            m = re.match(r"^\s*path:\s*(.*?)\s*$", line)
            if m and path is None:
                val = m.group(1)
                if val in ("|", ">", "|-", ">-"):
                    parts = []
                    k = j + 1
                    pindent = _indent(line)
                    while k < len(lines):
                        nxt = lines[k]
                        if nxt.strip() and _indent(nxt) <= pindent:
                            break
                        if nxt.strip():
                            parts.append(nxt.strip())
                        k += 1
                    path = "\n".join(parts)
                    j = k
                    continue
                path = val
            j += 1
        specs.append((name, path))
        i = j
    return specs


def producer_problems(workflow_text: str):
    """The producer half of the artifact contract: the uploads the release job downloads must exist."""
    out = []
    for job_name, artifact, path_expected in PRODUCERS:
        block = "\n".join(ci_test_list.job_block(workflow_text, job_name))
        if not block.strip():
            out.append(f"producer job {job_name!r} is missing")
            continue
        uploads = artifact_uploads(block)
        if artifact.startswith("reading-copy-"):
            ok = any(name == artifact and "dist/*.epub" in (path or "").splitlines()
                     for name, path in uploads)
            for produced in ("dist/guide.epub", "dist/report.epub"):
                if produced not in block:
                    out.append(f"producer job {job_name!r} does not write {produced}")
        else:
            ok = any(name == artifact and (path or "").strip() == path_expected
                     for name, path in uploads)
        if not ok:
            out.append(f"producer job {job_name!r} does not upload {artifact!r} from {path_expected!r}")
    return out


def publish_problems(job_text: str):
    out = []
    if not re.search(r"^\s*needs:\s*\[build\]\s*$", job_text, re.M):
        out.append("the release job no longer needs [build]")
    if_lines = [line.strip() for line in job_text.splitlines() if line.strip().startswith("if:")]
    expected_if = "if: startsWith(github.ref, 'refs/tags/v') && needs.build.result == 'success'"
    if expected_if not in if_lines:
        out.append("the release job if condition changed (must stay the v* tag condition only)")
    collect = step_run(job_text, COLLECT_STEP)
    if collect is None:
        out.append(f"missing step: {COLLECT_STEP}")
    else:
        clean = shell_lines(collect)
        copies = set()
        loops = []
        for line in clean:
            try:
                tokens = shlex.split(line, comments=True)
            except ValueError:
                tokens = []
            if tokens[:1] == ["cp"] and len(tokens) == 3:
                copies.add((tokens[1], tokens[2]))
            m = re.search(r"\bfor\s+f\s+in\s+(.+?);\s*do\b", line)
            if m:
                try:
                    loops.append(shlex.split(m.group(1)))
                except ValueError:
                    loops.append([])
        for src, dst in COPIES:
            if (src, dst) not in copies:
                out.append(f"missing executable copy {src} -> {dst}")
        if not any(names == ASSETS for names in loops):
            out.append("the test -s loop does not enumerate the four literal names")
        if 'test -s "$f"' not in clean:
            out.append('missing executable test -s "$f" guard')
    publish = step_run(job_text, PUBLISH_STEP)
    if publish is None:
        out.append(f"missing step: {PUBLISH_STEP}")
        return out
    collect_line = step_line_index(job_text, COLLECT_STEP)
    publish_line = step_line_index(job_text, PUBLISH_STEP)
    if collect_line < 0 or publish_line < collect_line:
        out.append("Publish release runs before Collect the four release files")
    clean = shell_lines(publish)
    wanted_assets = 'ASSETS="' + " ".join(ASSETS) + '"'
    assignments = [line for line in clean if re.match(r"^(?:export\s+)?ASSETS\+?=", line)]
    if assignments != [wanted_assets]:
        out.append(f"ASSETS must be assigned exactly once with the four literal names; saw {assignments!r}")
    assign_pos = next((i for i, line in enumerate(clean)
                       if line == wanted_assets or re.match(r"^(?:export\s+)?ASSETS\+?=", line)), None)
    seen = {"upload": 0, "create": 0}
    first_release_pos = None
    for idx, line in enumerate(clean):
        try:
            tokens = shlex.split(line, posix=False, comments=True)
        except ValueError as exc:
            out.append(f"unparseable shell line: {line!r} ({exc})")
            continue
        mentions_release = re.search(r"\bgh\s+release\s+(?:upload|create)\b", line) is not None
        mentions_indirect = re.search(r"\brelease\s+(?:upload|create)\b", line) is not None
        if not mentions_release and not mentions_indirect:
            continue
        if first_release_pos is None:
            first_release_pos = idx
        if not mentions_release or tokens[:2] != ["gh", "release"] or len(tokens) < 4:
            out.append(f"gh release invocation is not a direct command the guard can verify: {line!r}")
            continue
        if tokens[3] != '"$TAG"':
            out.append(f"gh release {tokens[2]} uses tag token {tokens[3]!r}, not the literal \"$TAG\"")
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
            out.append(f"gh release {sub} publishes {asset_args!r}, not the unquoted $ASSETS token")
    if assign_pos is not None and first_release_pos is not None and first_release_pos < assign_pos:
        out.append("ASSETS is assigned after the first gh release command")
    for sub in ("upload", "create"):
        if seen[sub] != 1:
            out.append(f"gh release {sub} must appear exactly once (saw {seen[sub]})")
    if OLD_GUIDE in job_text:
        out.append(f"old {OLD_GUIDE} name remains in the release job")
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

    prod_bad = producer_problems(text)
    check("the producing jobs upload the three artifacts the release job downloads", not prod_bad, "; ".join(prod_bad))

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
    def swap_step_blocks(text: str, first: str, second: str) -> str:
        lines = text.splitlines(keepends=True)

        def bounds(name):
            start = step_line_index("\n".join(line.rstrip("\n") for line in lines), name)
            if start < 0:
                return None
            base = _indent(lines[start])
            end = start + 1
            while end < len(lines):
                if (lines[end].strip() and _indent(lines[end]) == base
                        and re.match(r"^\s*-\s+", lines[end])):
                    break
                end += 1
            return start, end

        a, b = bounds(first), bounds(second)
        if not a or not b or a[0] > b[0]:
            return text
        s1, e1 = a
        s2, e2 = b
        return "".join(lines[:s1] + lines[s2:e2] + lines[e1:s2] + lines[s1:e1] + lines[e2:])

    reordered = swap_step_blocks(job, COLLECT_STEP, PUBLISH_STEP)
    reordered = reordered.replace(
        "    steps:\n",
        "    steps:\n      # Collect the four release files under their literal names\n", 1)
    controls = [
        ("artifact renamed", job.replace("name: guide-v3-pdf", f"name: {OLD_GUIDE}-pdf")),
        ("reading-copy artifact renamed", job.replace("reading-copy-${{ github.sha }}", "reading-copy-old")),
        ("asset renamed", job.replace("guide-reading-copy.epub", "guide.epub")),
        ("copy source changed",
         job.replace("cp dist/report.epub report-reading-copy.epub", "cp dist/other.epub report-reading-copy.epub")),
        ("copy commented out",
         job.replace("cp dist/guide.epub guide-reading-copy.epub", "# cp dist/guide.epub guide-reading-copy.epub")),
        ("stale old guide name", job + f"\n# {OLD_GUIDE}\n"),
        ("extra asset on gh release upload",
         job.replace('gh release upload "$TAG" $ASSETS --clobber && exit 0',
                     'gh release upload "$TAG" $ASSETS --clobber && exit 0\n'
                     '              gh release upload "$TAG" report-print.pdf --clobber')),
        ("quoted ASSETS token",
         job.replace('gh release upload "$TAG" $ASSETS --clobber',
                     'gh release upload "$TAG" "$ASSETS" --clobber')),
        ("ASSETS reassigned",
         job.replace('ASSETS="guide-v3-ar.pdf guide-reading-copy.epub report.pdf report-reading-copy.epub"',
                     'ASSETS="guide-v3-ar.pdf guide-reading-copy.epub report.pdf report-reading-copy.epub"\n'
                     '          ASSETS="$ASSETS report-print.pdf"')),
        ("publish step reordered before collect",
         reordered),
        ("continuation hides extra asset",
         job.replace('gh release upload "$TAG" $ASSETS --clobber && exit 0',
                     'gh release upload "$TAG" $ASSETS --clobber && exit 0\n'
                     '              gh release \\\n'
                     '                upload "$TAG" report-print.pdf --clobber')),
        ("hardcoded tag token",
         job.replace('gh release upload "$TAG" $ASSETS --clobber',
                     'gh release upload "v9.9.9" $ASSETS --clobber')),
        ("duplicate upload",
         job.replace('gh release upload "$TAG" $ASSETS --clobber && exit 0',
                     'gh release upload "$TAG" $ASSETS --clobber && exit 0\n'
                     '              gh release upload "$TAG" $ASSETS --clobber')),
        ("indirect gh release invocation",
         job.replace('gh release upload "$TAG" $ASSETS --clobber && exit 0',
                     'gh release upload "$TAG" $ASSETS --clobber && exit 0\n'
                     '              GH=gh; $GH release upload "$TAG" report-print.pdf --clobber')),
    ]
    for name, mutated in controls:
        if mutated == job:
            check(f"control applies: {name}", False, "mutation changed nothing")
            continue
        found = problems(mutated)
        check(f"control bites: {name}", bool(found), "no problem reported")
        if name == "publish step reordered before collect":
            check("reorder control hits the step-order rule",
                  any("before Collect" in p for p in found), f"no order problem: {found!r}")

    # The release condition is compared as a whole: widening it to the checker tag would make a `checker-v*`
    # tag publish the four document assets, so a `|| startsWith(...checker-v)` addition must be reported.
    widened = job.replace(
        "if: startsWith(github.ref, 'refs/tags/v') && needs.build.result == 'success'",
        "if: startsWith(github.ref, 'refs/tags/v') && needs.build.result == 'success' || "
        "startsWith(github.ref, 'refs/tags/checker-v')")
    check("control applies: release condition widened to checker-v", widened != job)
    check("control bites: release condition widened to checker-v",
          any("if condition" in p for p in problems(widened)), "no problem reported")

    mutated_producer = text.replace(
        "          name: guide-v3-pdf\n          path: guide-v3-ar.pdf",
        "          name: guide-v3-file\n          path: guide-v3-ar.pdf")
    check("producer rename control applies", mutated_producer != text)
    if mutated_producer != text:
        check("control bites: producer upload artifact renamed",
              bool(producer_problems(mutated_producer)), "no problem reported")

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
