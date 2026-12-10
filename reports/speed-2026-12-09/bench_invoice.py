#!/usr/bin/env python3
"""Wall-clock of ONE product command, N times, as a median — never a single sample.

usage: bench_invoice.py --runs 5 --label "invoice standard-clear" [--json FILE] -- <command...>

The command is a real product invocation (`python -m pdf_gold invoice render … -o {out}` or
`python build.py guide-v2.html {pdf}`), run as a subprocess so the number includes what a user waits for:
interpreter start, Chrome, the writer, the gate. `{out}` and `{pdf}` are replaced per run with a path in a
fresh temporary directory, so no run reads the previous run's output.

A run that exits non-zero is a failure of the measurement, not a slow sample: it is printed and the script
exits 2 after finishing the remaining runs (the numbers are kept for the record).
"""
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--label", required=True)
    parser.add_argument("--json")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    cmd = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if args.runs < 5:
        parser.error("--runs must be at least 5: a median of fewer samples is noise")
    if not cmd:
        parser.error("no command given")

    samples, failed = [], []
    for index in range(args.runs):
        work = tempfile.mkdtemp(prefix="bench-")
        try:
            filled = [part.replace("{out}", os.path.join(work, "out.pdf"))
                          .replace("{pdf}", os.path.join(work, "guide-v2-ar.pdf")) for part in cmd]
            start = time.perf_counter()
            try:
                done = subprocess.run(filled, cwd=PROJ, capture_output=True, text=True)
                elapsed = time.perf_counter() - start
                code, tail = done.returncode, (done.stderr or done.stdout)[-400:]
            except OSError as exc:           # a command that cannot even start is a failed run, not a crash
                elapsed = time.perf_counter() - start
                code, tail = "spawn", str(exc)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        ok = code == 0
        samples.append(elapsed)
        if not ok:
            failed.append((index + 1, code, tail))
        print(f"run {index + 1}/{args.runs}: {elapsed:.3f} s{'  (FAILED)' if not ok else ''}", flush=True)

    med = statistics.median(samples)
    result = {"label": args.label, "command": cmd, "runs": args.runs, "seconds": samples,
              "median": round(med, 3), "min": round(min(samples), 3), "max": round(max(samples), 3),
              "failed": [{"run": r, "code": c, "tail": t} for r, c, t in failed]}
    print(f"\n{args.label}: median {med:.3f} s over {args.runs} runs "
          f"(min {min(samples):.3f}, max {max(samples):.3f})")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    if failed:
        for run, code, tail in failed:
            print(f"FAILED run {run} exited {code}: {tail}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
