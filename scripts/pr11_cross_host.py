#!/usr/bin/env python3
"""PR-11 cross-host jury check — a FRESH four-reader measurement, compared per (file, reader).

`mac6` is the artifact of `pr11_measure.py` (every installed reader). `linux4` is the four readers a Linux
install has: pdfium, mupdf, poppler, pdfminer (pdf.js and pdfkit are not installed there). The signal is
per-reader and its reference is pdfminer's glyph boxes, so the verdict must not move when the jury shrinks:
this script measures the four readers again from the files and compares the digests with the mac6 artifact.

Population (declared): the SDK samples, the four house documents and `owner-tmp` — 34 files. The owner corpus
is not re-read here (cost); its existence does not change a per-reader verdict, and the claim is stated for the
measured population only.

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --out /tmp/pr11-linux4.json
  env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --compare /tmp/pr11-branch.json \
      --linux /tmp/pr11-linux4.json --out docs/checker-v0/measurements/pr11/cross-host.json
"""
import argparse
import glob
import json
import os
import shlex
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.checks import lexical, segment_order                               # noqa: E402
from conformance.hashing import sha256_file                                          # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate                  # noqa: E402
from pr7_measure import population                                                   # noqa: E402

JURY = ("pdfium", "mupdf", "poppler", "pdfminer")
GROUPS = ("zatca", "clean", "owner-tmp")


def _digest(page, words) -> str:
    import hashlib
    return hashlib.sha256(f"{page}\x1f{' '.join(words)}".encode()).hexdigest()[:16]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def measure(path: str) -> dict:
    ok, _missing = available()
    absent = [name for name in JURY if name not in ok]
    if absent:
        raise SystemExit(f"REFUSED — the linux4 jury is missing {absent}")
    ref = segment_order.reference_pages(isolate.boxes(GEOMETRY_READER, path))
    texts, pages = {}, {}
    for name in JURY:
        got, text = isolate.read(name, path)
        pages[name] = got or []
        texts[name] = text
    found, _stats = segment_order.evaluate(texts, lexical.lexicon(), ref, pages)
    out = {}
    for name in JURY:
        positions = found.get(name) or []
        run = [p for p in positions if (p.get("scope") or "run") == "run"]
        island = [p for p in positions if p.get("scope") == "line-across-ltr"]
        out[name] = {"run": sorted(_digest(p["page"], p["words"]) for p in run),
                     "island": sorted(_digest(p["page"], p["words"]) for p in island)}
    return out


def run(out_path: str, a) -> int:
    files = [(g, label, path) for g, label, path in population(a.owner_dir, a.cases_dir, a.docs_dir, [])
             if g in GROUPS]
    files += [("owner-tmp", f"tmp-{i:02d}", path) for i, path in
              enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1)]
    rows = []
    for i, (group, label, path) in enumerate(files, 1):
        rows.append({"group": group, "label": label, "sha256": sha256_file(path), "readers": measure(path)})
        print(f"  {i:3}/{len(files)} {group:12} {label:22} ok", flush=True)
    payload = {"generated_at": _now(), "head": os.popen(f"git -C {REPO} rev-parse HEAD").read().strip(),
               "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
               "jury": list(JURY), "note": "fresh four-reader measurement; digests only, no text",
               "rows": rows}
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(f"written: {out_path}")
    return 0


def compare(branch_path: str, linux_path: str, out_path: str) -> int:
    branch = json.load(open(branch_path, encoding="utf-8"))
    linux = json.load(open(linux_path, encoding="utf-8"))
    bmap = {(r["group"], r["label"], r["sha256"]): r for r in branch["rows"]}
    pairs = same = differ = 0
    different = []
    missing = []
    files = set()
    for row in linux["rows"]:
        key = (row["group"], row["label"], row["sha256"])
        other = bmap.get(key)
        if other is None:
            missing.append({"group": row["group"], "label": row["label"], "why": "not in the mac6 artifact"})
            continue
        files.add(key)
        for name in JURY:
            mine = row["readers"].get(name) or {}
            theirs = (other.get("readers") or {}).get(name) or {}
            pairs += 1
            if (mine.get("run") == theirs.get("run_digests")
                    and mine.get("island") == theirs.get("island_digests")):
                same += 1
            else:
                differ += 1
                different.append({"group": row["group"], "label": row["label"], "reader": name,
                                  "run_mac": len(theirs.get("run_digests") or []),
                                  "run_linux": len(mine.get("run") or []),
                                  "island_mac": len(theirs.get("island_digests") or []),
                                  "island_linux": len(mine.get("island") or [])})
    payload = {"generated_at": _now(), "mac6": branch.get("head"), "linux4": linux.get("head"),
               "population": sorted({r["group"] for r in linux["rows"]}), "files": len(files),
               "shared_readers": list(JURY), "pairs": pairs, "identical": same, "different": differ,
               "differences": different, "missing": missing,
               "verdict": "pass" if differ == 0 and not missing else "fail"}
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(json.dumps({k: payload[k] for k in ("files", "pairs", "identical", "different", "verdict")},
                     ensure_ascii=False))
    return 0 if payload["verdict"] == "pass" else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner-dir", default=os.path.expanduser(
        os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO))
    ap.add_argument("--out", required=True)
    ap.add_argument("--compare", default=None, help="the mac6 artifact to compare against")
    ap.add_argument("--linux", default=None, help="the fresh linux4 artifact")
    a = ap.parse_args()
    if a.compare and a.linux:
        return compare(a.compare, a.linux, a.out)
    return run(a.out, a)


if __name__ == "__main__":
    sys.exit(main())
