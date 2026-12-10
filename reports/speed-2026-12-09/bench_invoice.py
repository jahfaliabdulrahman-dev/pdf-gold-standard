#!/usr/bin/env python3
"""Wall-clock of ONE product command, N times, as a median over the runs that SUCCEEDED.

usage: bench_invoice.py --runs 5 --label "invoice standard-clear" [--root DIR] [--json FILE] -- <command...>

The command is a real product invocation (`python -m pdf_gold invoice render … -o {out}` or
`python build.py guide-v2.html {pdf}`), run as a subprocess so the number includes what a user waits for:
interpreter start, Chrome, the writer, the gate. `{out}` and `{pdf}` are replaced per run with a path in a
fresh temporary directory, so no run reads the previous run's output.

`--root` is the tree the command runs in (default: this repository). It exists so a "before" measurement can
run in a base worktree while the instrument itself stays in the branch — and so the artifact records the tree
it measured: `head`, `dirty` (tracked files only: a copied instrument is not a code change), the Python and
the engine. Without that binding a timing cannot be traced to the code that produced it, and a benchmark whose
code moves under it has already lied once (see reports/speed-2026-12-09/report-ar.md).

A failed run is NOT a sample: it is listed under `failed` and kept out of the median (a 20 ms crash would
otherwise pull the published number down), the remaining runs are still reported, and the script exits 2.
Paths in the recorded command are written as `$REPO`/`$HOME`, never as a device path: the artifact is
committed to a public repository and is pasted into PR bodies.
"""
import argparse
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def git(root: str, *args: str) -> str:
    done = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def engine() -> str:
    """The engine string a repository build would use, if CHROME_PATH points at one."""
    path = os.environ.get("CHROME_PATH", "")
    if not path or not os.path.exists(path):
        return "CHROME_PATH unset"
    done = subprocess.run([path, "--version"], capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def provenance(root: str) -> dict:
    head = git(root, "rev-parse", "HEAD")
    if not head:
        # An artifact that asserts a clean tree with no commit is worse than no provenance: it looks bound
        # and is not. A copied worktree, a moved directory and a git error all land here.
        raise SystemExit(f"{root}: not a git work tree — a timing that names no commit cannot be traced")
    status = subprocess.run(["git", "-C", root, "status", "--porcelain", "--untracked-files=no"],
                            capture_output=True, text=True)
    changed = [line[3:] for line in status.stdout.splitlines()] if status.returncode == 0 else None
    return {"head": head,
            # `--untracked-files=no`: an instrument copied beside a measurement is not a code change.
            # A status that failed is recorded as null, never as "clean".
            "dirty": bool(changed) if changed is not None else None,
            # WHICH files: a batch that rewrites the tracked artifacts it is measuring is "dirty" without a
            # line of code changing, and the reader must be able to see that instead of guessing.
            "dirty_paths": (changed or [])[:12],
            "python": platform.python_version(), "engine": engine()}


def root_label(root: str) -> str:
    """The measured tree as `$REPO` or `$HOME/…` — `display([root], root)` would always print `$REPO`."""
    if root == PROJ:
        return "$REPO"
    home = os.path.expanduser("~")
    return "$HOME" + root[len(home):] if root == home or root.startswith(home + os.sep) else root


def display(parts: list[str]) -> list[str]:
    """Repository and home written as symbols, never as a device path: the artifact is public."""
    home = os.path.expanduser("~")
    return [part.replace(PROJ, "$REPO").replace(home, "$HOME") for part in parts]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--label", required=True)
    parser.add_argument("--root", default=PROJ)
    parser.add_argument("--json")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cmd = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if args.runs < 5:
        parser.error("--runs must be at least 5: a median of fewer samples is noise")
    if not cmd:
        parser.error("no command given")
    root = os.path.abspath(args.root)
    tree = provenance(root)                  # fail before spending five runs on an unbound timing

    samples, failed = [], []
    for index in range(args.runs):
        work = tempfile.mkdtemp(prefix="bench-")
        try:
            filled = [part.replace("{out}", os.path.join(work, "out.pdf"))
                          .replace("{pdf}", os.path.join(work, "guide-v2-ar.pdf")) for part in cmd]
            start = time.perf_counter()
            try:
                done = subprocess.run(filled, cwd=root, capture_output=True, text=True)
                elapsed = time.perf_counter() - start
                code, tail = done.returncode, (done.stderr or done.stdout)[-400:]
            except OSError as exc:           # a command that cannot even start is a failed run, not a crash
                elapsed = time.perf_counter() - start
                code, tail = "spawn", str(exc)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if code == 0:
            samples.append(elapsed)
            print(f"run {index + 1}/{args.runs}: {elapsed:.3f} s", flush=True)
        else:
            # stderr is a free-text channel: a traceback names the repository, so it is redacted like the command.
            failed.append({"run": index + 1, "code": code, "tail": display([tail])[0]})
            print(f"run {index + 1}/{args.runs}: FAILED ({code}) after {elapsed:.3f} s", flush=True)

    result = {"label": args.label, "command": display(cmd), "root": root_label(root),
              "provenance": tree, "runs": args.runs, "seconds": samples, "failed": failed}
    if samples:
        med = statistics.median(samples)
        result |= {"median": round(med, 3), "min": round(min(samples), 3), "max": round(max(samples), 3)}
        print(f"\n{args.label}: median {med:.3f} s over {len(samples)} successful run(s) "
              f"(min {min(samples):.3f}, max {max(samples):.3f})", flush=True)
    else:
        print(f"\n{args.label}: NO successful run — no median exists", flush=True)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    if failed:
        for item in failed:
            print(f"FAILED run {item['run']} exited {item['code']}: {item['tail']}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
