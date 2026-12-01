#!/usr/bin/env python3
"""PR-11 cross-host jury check — a FRESH four-reader measurement, compared per (file, reader).

`mac6` is the artifact of `pr11_measure.py` (every installed reader). `linux4` is the four readers a Linux
install has: pdfium, mupdf, poppler, pdfminer (pdf.js and pdfkit are not installed there). The signal is
per-reader and its reference is pdfminer's glyph boxes, so the verdict must not move when the jury shrinks:
this script measures the four readers again from the files and compares the digests with the mac6 artifact.

Population (declared): the SDK samples (16), the clean 70 (4 house documents + 66 corpus cases) and
`owner-tmp` (14) — 100 files. The owner corpus is not re-read by default (cost); `--include-owner` adds it,
and `--only` selects the island sample (the files that carry a shared-reader island position) without a
155-file run. The claim is stated for the measured population only.

Usage:
  env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --out /tmp/pr11-linux4.json
  env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --compare /tmp/pr11-branch.json \
      --linux /tmp/pr11-linux4.json --out docs/checker-v0/measurements/pr11/cross-host.json
  env -u PYTHONPATH .venv/bin/python scripts/pr11_cross_host.py --include-owner \
      --only owner-21,owner-27,owner-39,calibration-55 --label mac6-islands --out /tmp/islands-mac.json
"""
import argparse
import glob
import hashlib
import json
import os
import platform
import shlex
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.certificate import pipeline_commit                                  # noqa: E402
from conformance.checks import lexical, segment_order                               # noqa: E402
from conformance.corpus import cases as corpus_cases                                 # noqa: E402
from conformance.hashing import sha256_file                                          # noqa: E402
from conformance.readers import GEOMETRY_READER, available, isolate, version_of      # noqa: E402
from pr7_measure import DOCS, ZATCA_GLOB                                             # noqa: E402
from pr11_common import digest as _digest                                           # noqa: E402

JURY = ("pdfium", "mupdf", "poppler", "pdfminer")
GROUPS = ("zatca", "clean", "owner-tmp")


def _population(a) -> list[tuple[str, str, str]]:
    """(group, label, path) — built WITHOUT the planted fixtures: those need Chrome, and a cross-host run
    must not depend on a browser it is not measuring. The 100-file set is the four house documents + the 66
    corpus cases + the SDK samples + owner-tmp; `--include-owner` adds the owner corpus for the island sample.
    """
    out = []
    for label, rel in DOCS.items():
        path = os.path.join(a.docs_dir, rel)
        if os.path.exists(path):
            out.append(("clean", f"doc:{label}", path))
    for case in corpus_cases.load_all():
        path = os.path.join(a.cases_dir, f"{case['id']}.pdf")
        if os.path.exists(path):
            out.append(("clean", f"case:{case['id']}", path))
    for path in sorted(glob.glob(ZATCA_GLOB, recursive=True)):
        out.append(("zatca", os.path.basename(path), path))
    out += [("owner-tmp", f"tmp-{i:02d}", path) for i, path in
            enumerate(sorted(glob.glob(os.path.join(REPO, "owner-tmp", "*.pdf")), key=os.path.basename), 1)]
    if a.include_owner and os.path.isdir(a.owner_dir):
        with open(os.path.join(REPO, "docs", "checker-v0", "measurements", "calibration.json"),
                  encoding="utf-8") as fh:
            cal = {f["sha256"] for f in json.load(fh)["files"]}
        files = sorted(glob.glob(os.path.join(a.owner_dir, "*.pdf")), key=os.path.basename)
        for i, path in enumerate(files, 1):
            sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
            group = "calibration" if sha in cal else "owner"
            out.append((group, f"{group}-{i:02d}", path))
    return out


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
        run = [p for p in positions if (p.get("scope") or segment_order.SCOPE_RUN) == segment_order.SCOPE_RUN]
        island = [p for p in positions if p.get("scope") == segment_order.SCOPE_ISLAND]
        out[name] = {"run": sorted(_digest(p["page"], p["words"]) for p in run),
                     "island": sorted(_digest(p["page"], p["words"]) for p in island)}
    return out


def run(out_path: str, a) -> int:
    # The tree this run STARTED on (PR-12): read before the first file, not after the last one.
    head, dirty = pipeline_commit()
    groups = set(GROUPS) | ({"owner", "calibration"} if a.include_owner else set())
    files = [(g, label, path) for g, label, path in _population(a) if g in groups]
    if a.only:
        wanted = {label.strip() for label in a.only.split(",") if label.strip()}
        files = [row for row in files if row[1] in wanted]
    if not files:
        raise SystemExit("REFUSED — --only selected no file")
    rows = []
    zatca_no = 0
    for i, (group, label, path) in enumerate(files, 1):
        if group == "zatca":
            # The SDK samples are public, but every committed artifact speaks labels: `zatca-NN`, never the
            # vendor's file name. The order is the measured population's order.
            zatca_no += 1
            label = f"zatca-{zatca_no:02d}"
        rows.append({"group": group, "label": label, "sha256": sha256_file(path), "readers": measure(path)})
        print(f"  {i:3}/{len(files)} {group:12} {label:22} ok", flush=True)
    payload = {"generated_at": _now(), "head": head, "dirty": dirty,
               "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
               "label": a.label,
               "platform": {"system": platform.system(), "release": platform.release(),
                            "machine": platform.machine(), "python": platform.python_version()},
               "reader_versions": {name: version_of(name) for name in JURY},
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
    run_pairs = run_identical = island_pairs = island_identical = 0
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
            # The mac side may be a `pr11_measure` artifact (`run_digests`/`island_digests`) or a
            # `pr11_cross_host` artifact (`run`/`island`); both carry the same lists under different names.
            their_run = theirs.get("run_digests") if "run_digests" in theirs else theirs.get("run")
            their_island = theirs.get("island_digests") if "island_digests" in theirs else theirs.get("island")
            pairs += 1
            run_same = mine.get("run") == their_run
            island_same = mine.get("island") == their_island
            if mine.get("run") or their_run:
                run_pairs += 1
                run_identical += int(run_same)
            if mine.get("island") or their_island:
                island_pairs += 1
                island_identical += int(island_same)
            if run_same and island_same:
                same += 1
            else:
                differ += 1
                different.append({"group": row["group"], "label": row["label"], "reader": name,
                                  "run_mac": len(their_run or []),
                                  "run_linux": len(mine.get("run") or []),
                                  "island_mac": len(their_island or []),
                                  "island_linux": len(mine.get("island") or [])})
    payload = {"generated_at": _now(), "mac6": branch.get("head"), "linux4": linux.get("head"),
               "mac6_label": branch.get("label"), "linux4_label": linux.get("label"),
               "mac6_platform": branch.get("platform"), "linux4_platform": linux.get("platform"),
               "reader_versions": {"mac6": branch.get("reader_versions"),
                                   "linux4": linux.get("reader_versions")},
               "population": sorted({r["group"] for r in linux["rows"]}),
               "population_labels": sorted(f"{r['group']}:{r['label']}" for r in linux["rows"]),
               "files": len(files),
               "shared_readers": list(JURY), "pairs": pairs, "identical": same, "different": differ,
               "run_pairs": run_pairs, "run_identical": run_identical,
               "island_pairs": island_pairs, "island_identical": island_identical,
               "differences": different, "missing": missing,
               "verdict": "pass" if differ == 0 and not missing else "fail"}
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(json.dumps({k: payload[k] for k in ("files", "pairs", "identical", "different",
                                              "run_pairs", "run_identical",
                                              "island_pairs", "island_identical", "verdict")},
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
    ap.add_argument("--include-owner", action="store_true", help="add the owner corpus to the population")
    ap.add_argument("--only", default="", help="comma-separated labels to measure (the island sample)")
    ap.add_argument("--label", default="unlabelled", help="host label recorded in the artifact (mac6/linux4)")
    a = ap.parse_args()
    if a.compare and a.linux:
        return compare(a.compare, a.linux, a.out)
    return run(a.out, a)


if __name__ == "__main__":
    sys.exit(main())
