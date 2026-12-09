#!/usr/bin/env python3
"""عقد بيان التشغيل: make يكتب البيان، verify يقارن ويعيد الحكم برمز الخروج.

الخروج: 0 = مطابق، 1 = انزياح مسمّى.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

MANIFEST = "run-manifest.json"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk(root, omitted):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        dirnames[:] = [d for d in dirnames
                       if not any(os.path.join(rel_dir, d) == o.rstrip("/") or d == o.rstrip("/")
                                  for o in omitted)]
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root)
            if rel == MANIFEST or any(rel == o.rstrip("/") or rel.startswith(o) for o in omitted):
                continue
            out[rel] = {"size": os.path.getsize(p), "sha256": sha256(p)}
    return out


def git_head(root):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None
    except Exception:
        return None


def git_top(root):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None
    except Exception:
        return None


def do_make(a):
    omitted = a.omit or []
    files = walk(a.dir, omitted)
    top = git_top(a.dir)
    cwd = os.path.relpath(os.path.abspath(a.dir), top) if top else os.path.abspath(a.dir)
    man = {
        "command": a.command,
        "cwd": "." if top else os.path.abspath(a.dir),
        "cwd_base": "repository root" if top else "absolute",
        "dir": cwd,
        "status": a.status,
        "exit_code": a.exit_code,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_head": git_head(a.dir),
        "file_count": len(files),
        "files": files,
        "omitted": omitted,
    }
    with open(os.path.join(a.dir, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(man, f, indent=1, sort_keys=True)
    print("manifest written: %d files, %d omitted, status=%s" % (len(files), len(omitted), a.status))
    return 0


def do_verify(a):
    mp = os.path.join(a.dir, MANIFEST)
    if not os.path.exists(mp):
        print("FAIL: MISSING_MANIFEST - %s has no %s; its numbers are uncited" % (a.dir, MANIFEST))
        return 1
    man = json.load(open(mp, encoding="utf-8"))
    now = walk(a.dir, man.get("omitted", []))
    old = man.get("files", {})
    bad = 0
    for rel, rec in sorted(old.items()):
        if rel not in now:
            print("  MISSING  %s" % rel); bad += 1
        elif now[rel]["sha256"] != rec["sha256"]:
            print("  CHANGED  %s  %s -> %s" % (rel, rec["sha256"][:12], now[rel]["sha256"][:12])); bad += 1
    for rel in sorted(now):
        if rel not in old:
            print("  EXTRA    %s" % rel); bad += 1
    print("verify: %d files checked, %d drift, status=%s" % (len(old), bad, man.get("status")))
    if bad:
        print("FAIL: EVIDENCE_DRIFT - re-run the run; do NOT regenerate the manifest")
        return 1
    print("OK: manifest matches the tree")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("--dir", required=True)
    m.add_argument("--command", required=True); m.add_argument("--status", default="ok")
    m.add_argument("--exit-code", type=int, default=0); m.add_argument("--omit", action="append")
    v = sub.add_parser("verify"); v.add_argument("--dir", required=True)
    a = ap.parse_args()
    return do_make(a) if a.cmd == "make" else do_verify(a)


if __name__ == "__main__":
    sys.exit(main())
