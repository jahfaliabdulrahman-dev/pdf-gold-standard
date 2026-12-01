#!/usr/bin/env python3
"""PR-7 measurement: `lexical-validity` before and after clitic stripping, on one pass over every file.

One pass, two definitions measured on the SAME reading of the SAME file:
  · before — `exact` then `reversed` only (the rule `origin/main` ships);
  · after  — `lexical.is_known` (the declared clitic rule).

Why both in one run: comparing a fresh artifact against a committed one mixes the environment's change with
the rule's change. Here the two columns differ by nothing but the rule.

What it writes (no text, no file names — `owner-NN` / `calibration-NN` only):
  · per file and reader: runs, known before/after, known_clitic, ratio before/after, reversed before/after,
    and the overlap (runs both the forward and the reversed clitic route accept);
  · the planted letter-swap, per reader, both sides — the separation the threshold must keep;
  · calibration-55 per reader against both thresholds and both juries;
  · calibration-55's still-unknown runs by SHAPE (counts only: clitic-shaped with a stem absent from the
    lexicon, reversed-and-unknown, neither);
  · the per-file `segment-order` counts (a signal that must not move, condition ز).

Owner text never leaves the process: every path is read once and only counts are stored.
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import shlex
import subprocess
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance.checks import lexical, segment_order          # noqa: E402
from conformance.certificate import pipeline_commit             # noqa: E402
from conformance.readers import available, text_many           # noqa: E402
from conformance.corpus import cases as corpus_cases           # noqa: E402
from arabic_pdf_check import blind                             # noqa: E402
from checker_measure import derive_lexical_threshold           # noqa: E402
import checker_fixtures                                        # noqa: E402

DOCS = {"guide": "guide-v2-ar.pdf", "report": "report.pdf", "najd": "najd.pdf", "print": "report-print.pdf"}
ZATCA_GLOB = os.path.expanduser("~/.cache/zatca-sdk/**/Data/Samples/PDF-A3/*.pdf")
JURIES = {"mac6": ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer", "pdfjs"),
          "linux4": ("pdfium", "poppler", "pdfminer", "pdfjs"),
          "mac5": ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer"),
          "linux5": ("pdfium", "mupdf", "poppler", "pdfminer")}


def before_rule(key: str, vocab: frozenset[str]) -> tuple[bool, str]:
    """The rule `origin/main` ships: exact, then the reversed key. No stripping."""
    if key in vocab:
        return True, "exact"
    if key[::-1] in vocab:
        return True, "reversed"
    return False, "none"


# The same script is run in the `origin/main` worktree to produce the "before" column and the segment-order
# counts from a tree that has no clitic rule at all. There `is_known` does not exist, and the honest reading of
# that tree is `before_rule` — which is what makes the two runs comparable instead of two different scripts.
#: The `after` column is the MEASURED variant: `allow_clitics=True`. The shipped judgement is
#: `lexical.CLITIC_ROUTE` (False, decided by the same measurement), so this call must be explicit — a default
#: would silently measure the shipped rule and report a gap of zero.
SHIPPED_VARIANT = "a" if not lexical.CLITIC_ROUTE else "b"
SHIPPED_COLUMN = "ratio_before" if not lexical.CLITIC_ROUTE else "ratio_after"
AFTER = ((lambda key, vocab: lexical.is_known(key, vocab, allow_clitics=True))
         if hasattr(lexical, "is_known") else before_rule)
VIA = getattr(lexical, "via_clitic", lambda key, vocab: False)


def thresholds() -> dict:
    with open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8") as fh:
        return json.load(fh)["values"]


def _shape(key: str) -> str:
    """Which declared route the word LOOKS like it needs — a shape, not a claim about the word."""
    cuts = getattr(lexical, "prefix_cuts", None)
    sufs = getattr(lexical, "suffix_cuts", None)
    if cuts is None or sufs is None:
        return "neither"
    if cuts(key) or sufs(key):
        return "clitic-shaped"
    if cuts(key[::-1]) or sufs(key[::-1]):
        return "reversed-clitic-shaped"
    return "neither"


def _restored(key: str, vocab: frozenset[str]) -> bool:
    """Counterfactual, measurement only: also accept «ال» + stem when the stripped prefix carried the article.

    Not shipped: the rule always strips the article and never restores it, and the lexicon holds both the bare
    and the definite form in most cases. The number this produces is recorded so the decision to leave it out is
    evidenced (docs/checker-v0/measurements/pr7/README.md).
    """
    def ok(rest: str) -> bool:
        return rest in vocab or (ARTICLE + rest) in vocab

    for p in getattr(lexical, "PREFIXES", ()):
        if key.startswith(p) and len(key) - len(p) >= lexical.MIN_LETTERS and ok(key[len(p):]):
            return True
    for s in getattr(lexical, "SUFFIX_ORDER", ()):
        if key.endswith(s) and len(key) - len(s) >= lexical.MIN_LETTERS and ok(key[: len(key) - len(s)]):
            return True
    for p in getattr(lexical, "PREFIXES", ()):
        if not (key.startswith(p) and len(key) - len(p) >= lexical.MIN_LETTERS):
            continue
        mid = key[len(p):]
        for s in getattr(lexical, "SUFFIX_ORDER", ()):
            if mid.endswith(s) and len(mid) - len(s) >= lexical.MIN_LETTERS and ok(mid[: len(mid) - len(s)]):
                return True
    return False


ARTICLE = "ال"


def measure(path: str, vocab: frozenset[str], min_runs: int, shapes: bool = False,
            restore: bool = False, snowball=None) -> dict:
    ok, _missing = available()
    per_reader, texts = {}, {}
    shape_counts: dict[str, int] = {}
    for name in ok:
        text = text_many(name, [path])[0] or ""
        texts[name] = text
        runs = lexical.words(text)
        known_b = known_a = clitic = back_b = back_a = overlap = restored = stemmed_hit = 0
        fallback = 0
        local_shapes: dict[str, int] = {}
        for w in runs:
            key = lexical.normalize(w)
            found_b, path_b = before_rule(key, vocab)
            found_a, path_a = AFTER(key, vocab)
            known_b += found_b
            known_a += found_a
            back_b += found_b and path_b == "reversed"
            back_a += path_a in ("reversed", "reversed_clitic")
            clitic += path_a in ("clitic", "reversed_clitic")
            if not found_b and VIA(key, vocab) and VIA(key[::-1], vocab):
                overlap += 1
            if restore:
                restored += (found_a or _restored(key, vocab) or _restored(key[::-1], vocab))
            # the docstring's claim, counted: a run reachable ONLY through a prefix shorter than a longer one
            if not found_b:
                cuts = lexical.prefix_cuts(key) if key not in vocab and key[::-1] not in vocab else []
                first = next((i for i, stem in enumerate(cuts) if stem in vocab), None)
                fallback += first is not None and first > 0
            if snowball is not None:
                stem, stemmed = snowball
                stemmed_hit += (key in vocab or key[::-1] in vocab
                                or stem(key) in stemmed or stem(key[::-1]) in stemmed)
            if shapes and not found_a:
                shape = _shape(key)
                local_shapes[shape] = local_shapes.get(shape, 0) + 1
        if shapes:
            for shape, count in local_shapes.items():
                shape_counts[shape] = shape_counts.get(shape, 0) + count
        n = len(runs)
        per_reader[name] = {"runs": n, "known_before": known_b, "known_after": known_a,
                            "known_clitic": clitic, "reversed_before": back_b, "reversed_after": back_a,
                            "ratio_before": round(known_b / n, 4) if n else 0.0,
                            "ratio_after": round(known_a / n, 4) if n else 0.0,
                            "overlap": overlap, "judged": n >= min_runs}
        if restore:
            per_reader[name]["known_restored"] = restored
            per_reader[name]["ratio_restored"] = round(restored / n, 4) if n else 0.0
        if snowball is not None:
            per_reader[name]["ratio_snowball"] = round(stemmed_hit / n, 4) if n else 0.0
        per_reader[name]["fallback_prefix_runs"] = fallback
    # PR-8 changed the rule: the geometric reference is REQUIRED, and a caller without one used to publish
    # silence as if it were a clean file. `seg` is therefore recorded as "not measured" here; the PR-7 artifact
    # on disk keeps the numbers the retired majority rule produced at the time, and the before-column that
    # pr8_measure.py regenerates is the one that measures the same reading under both rules.
    seg: dict | None = None
    out = {"readers": per_reader,
           "judged_readers": [n for n, r in per_reader.items() if r["judged"]]}
    if seg is not None:                    # only when a reference was supplied; never a false zero
        out["segment_order"] = {n: len(seg.get(n, [])) for n in per_reader}
    if shapes:
        out["unknown_shapes"] = shape_counts
    return out


def population(owner_dir: str | None, cases_dir: str, docs_dir: str | None = None,
               allow_missing: list[str] | None = None) -> list[tuple[str, str, str]]:
    """(group, label, path) — labels are the only identity that leaves this function."""
    out = []
    docs_root = docs_dir or REPO
    declared_missing = dict(item.split("=", 1) for item in (allow_missing or []))
    for label, rel in DOCS.items():
        path = os.path.join(docs_root, rel)
        if not os.path.exists(path) and label in declared_missing:
            print(f"   missing declared: {label} — {declared_missing[label]}")
            continue
        if not os.path.exists(path):
            raise SystemExit(f"REFUSED — clean document {label!r} is missing ({rel}). The clean set would "
                             f"silently shrink, and clean_min is what this artifact exists to publish. Build it, "
                             f"or declare it with --allow-missing {label}=<reason>.")
        out.append(("clean", f"doc:{label}", path))
    for case in corpus_cases.load_all():
        path = os.path.join(cases_dir, f"{case['id']}.pdf")
        if os.path.exists(path):
            out.append(("clean", f"case:{case['id']}", path))
    built = checker_fixtures.build_all()
    for name, path in built["planted"].items():
        out.append(("planted", name, path))
    foreign = os.environ.get("FOREIGN_DIR")
    if foreign and os.path.isdir(foreign):
        for path in sorted(glob.glob(os.path.join(foreign, "*.pdf"))):
            out.append(("foreign", os.path.basename(path), path))
    for path in sorted(glob.glob(ZATCA_GLOB, recursive=True)):
        out.append(("zatca", os.path.basename(path), path))
    if owner_dir and os.path.isdir(owner_dir):
        with open(os.path.join(REPO, "docs", "checker-v0", "measurements", "calibration.json"),
                  encoding="utf-8") as fh:
            cal = {f["sha256"] for f in json.load(fh)["files"]}
        files = sorted(glob.glob(os.path.join(owner_dir, "*.pdf")), key=os.path.basename)
        for i, path in enumerate(files, 1):
            sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
            group = "calibration" if sha in cal else "owner"
            out.append((group, f"{group}-{i:02d}", path))
    return out


def failing_at(reader_rows: dict, threshold: float, side: str, jury: tuple[str, ...]) -> dict:
    """{jury: (failing readers, judged readers, is a file-level finding)} at one threshold."""
    judged = [n for n in jury if n in reader_rows and reader_rows[n]["judged"]]
    failing = [n for n in judged if reader_rows[n][f"ratio_{side}"] < threshold]
    if not judged:
        return {"judged": [], "failing": [], "needed": None, "file_level": False}
    need = len(judged) // 2 + 1
    return {"judged": judged, "failing": failing, "needed": need, "file_level": len(failing) >= need}


def _two_ends(files: dict, clean_min: float | None, spread: str) -> dict:
    """The two graded ends from a set of {label: {min, max}} rows, by the same rule as `checker_measure.derive`.

    The calibration files are the population CI cannot measure, and they are also the population a variant has to
    carry on its own: a Snowball projection is only comparable if it uses the same two-sided rule.
    """
    neg = [v[spread] for k, v in files.items() if k in ("planted-letter-swap", "calibration-12")]
    pos_cal = (files.get("calibration-51") or {}).get("min")
    pos = [x for x in (clean_min, pos_cal) if x is not None]
    return {"neg_max": round(max(neg), 4) if neg else None, "pos_min": round(min(pos), 4) if pos else None}


def _restored_threshold(by_label: dict, restored_doc_min: float) -> dict:
    """The same two-sided rule applied to the restored variant's own rows — a projection, refused if it narrows."""
    per = {}
    for label in ("planted-letter-swap", "calibration-12", "calibration-51"):
        row = by_label.get(label) or {}
        ratios = [v["ratio_restored"] for v in row.get("readers", {}).values()
                  if v.get("judged") and "ratio_restored" in v]
        if ratios:
            per[label] = {"min": min(ratios), "max": max(ratios)}
    neg = [v["max"] for k, v in per.items() if k in ("planted-letter-swap", "calibration-12")]
    pos = [x for x in (restored_doc_min, (per.get("calibration-51") or {}).get("min")) if x is not None]
    if not neg or not pos:
        return {"value": None, "why": "no restored reading for both ends"}
    try:
        return {"value": derive_lexical_threshold(max(neg), min(pos)),
                "neg_max": round(max(neg), 4), "pos_min": round(min(pos), 4)}
    except SystemExit as exc:
        return {"value": None, "refused": str(exc), "neg_max": round(max(neg), 4), "pos_min": round(min(pos), 4)}


def _snowball_summary(rows: list[dict], threshold_before: float, threshold_after: float) -> dict:
    """The vendor alternative, measured FAIRLY on the same runs: exact → reversed kept, only the clitic step
    swapped (`stem(key)` / `stem(reverse)` against the stemmed lexicon). Snowball has no reversed route of its
    own, so a comparison without `exact → reversed` measures "no reversed route", not "a stemmer".

    Measurement only: `snowballstemmer` is not a shipped dependency and CI never runs this flag.
    """
    out = {"version": "snowballstemmer, arabic algorithm, BSD-3-Clause",
           "note": "exact → reversed kept; only the clitic step is Snowball's", "files": {}}
    for r in rows:
        per = {n: v["ratio_snowball"] for n, v in r["readers"].items()
               if v.get("judged") and "ratio_snowball" in v}
        if not per:
            continue
        out["files"][r["label"]] = {"min": min(per.values()), "max": max(per.values()), "per_reader": per}
    docs = [v for k, v in out["files"].items() if k.startswith("doc:")]
    if docs:
        out["clean_min"] = min(v["min"] for v in docs)
        out["ends"] = _two_ends({k: v for k, v in out["files"].items()}, out["clean_min"], "max")
        try:
            out["threshold"] = derive_lexical_threshold(out["ends"]["neg_max"], out["ends"]["pos_min"])
        except SystemExit as exc:
            out["threshold"] = None
            out["refused"] = str(exc)
    swap = out["files"].get("planted-letter-swap") or {}
    out["separation"] = {"max": swap.get("max"), "threshold": out.get("threshold"),
                         "margin": (round(out["threshold"] - swap["max"], 4)
                                    if swap.get("max") is not None and out.get("threshold") is not None else None)}
    cal = out["files"].get("calibration-55")
    if cal and out.get("threshold") is None:
        # The two-sided rule refused this variant (gap < 0.10): record the refusal instead of comparing a ratio
        # against a floor that does not exist. A vendor alternative that cannot separate is a result, not an error.
        out["calibration_55"] = {"refused": out.get("refused", "no threshold was derived")}
    elif cal:
        for jury, names in JURIES.items():
            judged = [n for n in names if n in cal["per_reader"]]
            failing = [n for n in judged if cal["per_reader"][n] < out["threshold"]]
            out.setdefault("calibration_55", {})[jury] = {
                "judged": judged, "failing": failing,
                "needed": (len(judged) // 2 + 1) if judged else None,
                "file_level": bool(judged) and len(failing) >= len(judged) // 2 + 1,
                "ratios": {n: cal["per_reader"][n] for n in judged}}
    return out


def _tree_state(out_path: str | None) -> dict:
    """Was the tree clean apart from the artifact being written? A number that claims a head must say so."""
    def paths(untracked: str) -> list[str]:
        lines = subprocess.run(["git", "-C", REPO, "status", "--porcelain", f"--untracked-files={untracked}"],
                               capture_output=True, text=True).stdout.splitlines()
        out_rel = os.path.relpath(os.path.abspath(out_path), REPO) if out_path else None
        return sorted(line.split()[-1] for line in lines if not (out_rel and out_rel in line))
    tracked = paths("no")          # uncommitted changes to TRACKED files: the thing that moves a number
    untracked = paths("all")
    untracked = [p for p in untracked if p not in tracked]
    return {"dirty": bool(tracked), "paths": tracked, "untracked": untracked}


def timing(vocab: frozenset[str], reps: int = 5) -> dict:
    """What the rule costs, measured: milliseconds per 1000 runs, before vs after, on real text.

    The added work is two `via_clitic` traversals for every run that is not exact and not reversed. PR-5b timed
    the reader matrix; this is the one number that changed inside the checker.
    """
    import statistics
    ok, _missing = available()
    name = "mupdf" if "mupdf" in ok else sorted(ok)[0]
    text = text_many(name, [os.path.join(REPO, "guide-v2-ar.pdf")])[0] or ""
    runs = [lexical.normalize(w) for w in lexical.words(text)]
    if not runs:
        return {"measured": False, "why": "no runs on guide-v2-ar.pdf"}
    before, after = [], []
    for _ in range(reps):
        t0 = time.perf_counter()
        for key in runs:
            before_rule(key, vocab)
        before.append((time.perf_counter() - t0) * 1000.0)
        t0 = time.perf_counter()
        for key in runs:
            AFTER(key, vocab)
        after.append((time.perf_counter() - t0) * 1000.0)
    per1000 = lambda ms: round(ms / len(runs) * 1000.0, 3)  # noqa: E731 - one line, named at the call
    return {"measured": True, "reader": name, "runs": len(runs), "reps": reps,
            "before_ms_per_1000": per1000(statistics.median(before)),
            "after_ms_per_1000": per1000(statistics.median(after)),
            "note": "single reader text, in-process, no extraction; the added cost is the clitic route only"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner-dir", default=os.path.expanduser(
        os.environ.get("OWNER_CORPUS_DIR", "~/Projects/.owner-corpus-55")))
    ap.add_argument("--cases-dir", default=os.environ.get("CASES_DIR", "/tmp/cases-a"))
    ap.add_argument("--docs-dir", default=os.environ.get("DOCS_DIR", REPO),
                    help="where the four built documents live (a worktree of origin/main does not build them, "
                         "so the before-run reads the same PDFs from the main checkout)")
    ap.add_argument("--out", default=None, help="where the JSON goes (default: stdout only)")
    ap.add_argument("--threshold-before", type=float, default=None,
                    help="the threshold origin/main ships (default: read from git show origin/main:…)")
    ap.add_argument("--skip-owner", action="store_true")
    ap.add_argument("--owner-tmp", default=None, metavar="DIR",
                    help="level table for a small owner directory (labels owner-NN, numbers only) — the evidence "
                         "condition و asks for on the directory it names")
    ap.add_argument("--merge-owner-tmp", nargs=2, default=None, metavar=("BEFORE", "AFTER"),
                    help="merge two --owner-tmp runs (the origin/main worktree and this tree) into one table with "
                         "the before and after level of every file")
    ap.add_argument("--extract-before", default=None, metavar="ARTIFACT",
                    help="read a before-artifact produced in the origin/main worktree and write the compact "
                         "column (known_before + segment_order per file and reader) that pr7_verify compares")
    ap.add_argument("--allow-missing", action="append", default=[], metavar="KEY=REASON")
    ap.add_argument("--snowball", action="store_true",
                    help="also measure the vendor alternative (Snowball) on the same runs — needs "
                         "`snowballstemmer` installed; recorded under `snowball_fair`")
    a = ap.parse_args()
    # The tree this run STARTED on (PR-12): read before the first file — see the note in `pr11_measure`.
    head, dirty = pipeline_commit()

    if a.merge_owner_tmp:
        before_doc, after_doc = (json.load(open(path, encoding="utf-8")) for path in a.merge_owner_tmp)
        if set(before_doc["files"]) != set(after_doc["files"]):
            raise SystemExit(
                f"REFUSED — the two runs read different file sets ({len(before_doc['files'])} vs "
                f"{len(after_doc['files'])}). Both must name the same directory, unchanged between the runs; "
                f"merging by label would pair one file's before with another file's after.")
        files, moved = {}, []
        for label, row in sorted(after_doc["files"].items()):
            old = before_doc["files"].get(label) or {}
            files[label] = {"before": {k: old.get(k) for k in ("file_level", "overall_level", "signals")},
                            "after": {k: row.get(k) for k in ("file_level", "overall_level", "signals")},
                            "reader_levels": row.get("reader_levels")}
            if old.get("file_level") != row.get("file_level") or old.get("signals") != row.get("signals"):
                moved.append(label)
        payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)]
                                         + sys.argv[1:]),
                   "why": f"condition و on the directory the assignment names: the same {len(files)} files read "
                          f"in an origin/main worktree (before) and here (after). Labels positional (owner-NN), "
                          f"levels and signals only — no file names, no text.",
                   "manifests": {"before": before_doc.get("manifest"), "after": after_doc.get("manifest")},
                   "google_docs_file": after_doc.get("google_docs_file") or before_doc.get("google_docs_file"),
                   "files_moved": moved, "files": files}
        out = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if a.out:
            os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
            open(a.out, "w", encoding="utf-8").write(out)
            print(f"written: {a.out} ({len(files)} files, {len(moved)} moved)")
        return 0

    if a.owner_tmp:
        manifest = json.load(open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), encoding="utf-8"))
        paths = sorted(glob.glob(os.path.join(os.path.expanduser(a.owner_tmp), "*.pdf")), key=os.path.basename)
        rows = {}
        for i, path in enumerate(paths, 1):
            rep = blind.check(path, manifest)
            risk = rep["risk"]
            judged = {n: r for n, r in (rep.get("readers") or {}).items() if isinstance(r, dict)}
            rows[f"owner-{i:02d}"] = {
                "file_level": risk["file"]["level"], "overall_level": risk["level"],
                "signals": sorted(f["id"] for f in rep["signals"]),
                "reader_levels": {n: risk["readers"][n] for n in risk.get("readers", {})},
            }
            print(f"   {i:02d}/{len(paths)} owner-{i:02d} file={rows[f'owner-{i:02d}']['file_level']} "
                  f"overall={rows[f'owner-{i:02d}']['overall_level']}")
        # The owner's Google Docs file is named in the assignment by a NUMBER from a different run; a number is
        # not an identity. It is found here by the PDF producer ("Skia/PDF … Google Docs Renderer") and recorded
        # as a label, so the condition can name the same file without either of us counting rows.
        google = {}
        for i, path in enumerate(paths, 1):
            try:
                import pikepdf
                with pikepdf.open(path) as pdf:
                    mark = " ".join(str(pdf.docinfo.get(k, "")) for k in ("/Producer", "/Creator"))
            except Exception:
                mark = ""
            if "google docs" in mark.lower() or ("skia" in mark.lower() and "docs" in mark.lower()):
                google = {"label": f"owner-{i:02d}", "producer": mark.strip()[:80]}
        payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)]
                                         + sys.argv[1:]),
                   "manifest": {"lexical_validity": manifest["values"]["lexical_validity"]["value"]},
                   "google_docs_file": google or None,
                   "why": "condition و on the directory the assignment names; labels are positional "
                          "(owner-NN), numbers only, no file names and no text",
                   "files": rows}
        out = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if a.out:
            os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
            open(a.out, "w", encoding="utf-8").write(out)
            print(f"written: {a.out} ({len(rows)} files)")
        return 0

    if a.extract_before:
        if a.out and os.path.abspath(a.out) == os.path.abspath(a.extract_before):
            raise SystemExit("REFUSED — --out is the same file as --extract-before; that truncates the artifact "
                             "it is reading. Give --out a different path.")
        src = json.load(open(a.extract_before, encoding="utf-8"))
        files = [{"label": row["label"],
                  "readers": {n: {"known_before": v["known_before"], "judged": v["judged"]}
                              for n, v in row["readers"].items()},
                  "segment_order": row.get("segment_order") or {}}
                 for row in src["files"]]
        out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "source": os.path.relpath(os.path.abspath(a.extract_before), REPO),
               "source_head": src.get("head"), "source_threshold": src.get("threshold_before"),
               "why": "the `before` side of PR-7, measured in an origin/main worktree by the same script; only "
                      "the two columns pr7_verify compares are kept here so a clone can re-run the conditions "
                      "without the private corpus",
               "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)]
                                     + sys.argv[1:]),
               "files": files}
        text = json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if not a.out:
            raise SystemExit("REFUSED — --extract-before without --out writes nothing; say where the column goes.")
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, "w", encoding="utf-8").write(text)
        print(f"written: {a.out} ({len(files)} files)")
        return 0

    values = thresholds()
    min_runs = int(values["lexical_min_runs"]["value"])
    threshold_after = float(values["lexical_validity"]["value"])
    if a.threshold_before is not None:
        threshold_before = a.threshold_before
    else:
        raw = subprocess.run(["git", "-C", REPO, "show", "origin/main:arabic_pdf_check/thresholds.json"],
                             capture_output=True, text=True, check=True).stdout
        threshold_before = float(json.loads(raw)["values"]["lexical_validity"]["value"])

    vocab = lexical.lexicon()
    hook = None
    if a.snowball:
        try:
            import snowballstemmer
        except ImportError:
            raise SystemExit("REFUSED — --snowball needs `snowballstemmer` (pip install snowballstemmer); it is a "
                             "measurement-only dependency and is never shipped with the checker") from None
        stem_fn = snowballstemmer.stemmer("arabic").stemWord
        hook = (stem_fn, {stem_fn(w) for w in vocab})
        print(f"snowball: lexicon {len(vocab)} -> {len(hook[1])} stems")
    owner = None if a.skip_owner else a.owner_dir
    files = population(owner, a.cases_dir, a.docs_dir, a.allow_missing)
    print(f"{len(files)} file(s); threshold {threshold_before} -> {threshold_after}; min_runs {min_runs}")

    rows, categorised = [], None
    for i, (group, label, path) in enumerate(files, 1):
        got = measure(path, vocab, min_runs, shapes=label.startswith("calibration-"),
                      restore=label.startswith("doc:") or label == "calibration-55", snowball=hook)
        row = {"group": group, "label": label, **got}
        rows.append(row)
        print(f"  {i:3}/{len(files)} {group:11} {label:22} judged={len(got['judged_readers'])}", flush=True)

    by_label = {r["label"]: r for r in rows}
    clean_docs = [r for r in rows if r["label"].startswith("doc:") and r["judged_readers"]]
    clean_min_b = min(min(v["ratio_before"] for v in r["readers"].values() if v["judged"]) for r in clean_docs)
    clean_min_a = min(min(v["ratio_after"] for v in r["readers"].values() if v["judged"]) for r in clean_docs)

    swap = by_label.get("planted-letter-swap")
    separation = None
    if swap:
        judged = [v for v in swap["readers"].values() if v["judged"]]
        separation = {"readers": len(judged),
                      "max_before": max((v["ratio_before"] for v in judged), default=None),
                      "max_after": max((v["ratio_after"] for v in judged), default=None),
                      # The two columns are the two VARIANTS, not two thresholds: `ratio_before` is main's rule
                      # (no clitic route), `ratio_after` is the declared clitic rule. Since 2026-11-30 the shipped
                      # judgement is variant (a), so the shipped per-reader ratio is the `before` column — named
                      # here so no reader has to infer it.
                      "threshold_after": threshold_after,
                      "margin_after": (round(threshold_after - max(v["ratio_after"] for v in judged), 4)
                                       if judged else None),
                      "shipped_variant": SHIPPED_VARIANT, "shipped_column": SHIPPED_COLUMN,
                      "per_reader": {n: {"before": v["ratio_before"], "after": v["ratio_after"]}
                                     for n, v in swap["readers"].items()}}

    calibration = {}
    for label, row in by_label.items():
        if not label.startswith("calibration-"):
            continue
        calibration[label] = {}
        for jury, names in JURIES.items():
            calibration[label][jury] = {
                "before": failing_at(row["readers"], threshold_before, "before", names),
                "after": failing_at(row["readers"], threshold_after, "after", names),
                "ratios_before": {n: row["readers"][n]["ratio_before"] for n in names if n in row["readers"]},
                "ratios_after": {n: row["readers"][n]["ratio_after"] for n in names if n in row["readers"]},
            }

    # how far the clean minimum would rise if the article were restored — the counterfactual, as a number
    restored_doc_min = min(min(v["ratio_restored"] for v in r["readers"].values() if v["judged"])
                           for r in clean_docs)
    cal55 = by_label.get("calibration-55")
    restoration = {
        "clean_min_before": round(clean_min_b, 4),
        "clean_min_after": round(clean_min_a, 4),
        "clean_min_if_restored": round(restored_doc_min, 4),
        "threshold_if_restored": _restored_threshold(by_label, restored_doc_min),
        "calibration_55_min_if_restored": (
            round(min(v["ratio_restored"] for v in cal55["readers"].values() if v["judged"]), 4)
            if cal55 else None),
        "verdict": "not shipped: the rule always strips the article and never restores it, and restoring would "
                   "be a one-case exception for «لل». Recorded here as a consequence, not as a reason.",
    }

    overlap = {"files_with_overlap": {}, "total": 0}
    for r in rows:
        hits = {n: v["overlap"] for n, v in r["readers"].items() if v["overlap"]}
        if hits:
            overlap["files_with_overlap"][r["label"]] = hits
            overlap["total"] += sum(hits.values())

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # ONE definition of "which tree produced this" (PR-12): the shell call here read a head and no state at
        # all, so a dirty tree was indistinguishable from a clean one in this artifact.
        "head": head, "dirty": dirty,
        "file": "docs/checker-v0/measurements/pr7/lexical-before-after.json",
        "note": "counts only: no text, no file names. before = the rule origin/main ships (exact, then the "
                "reversed key); after = lexical.is_known with the declared clitic rule. Both columns come from "
                "the SAME reading of the same file in this one run.",
        "command": shlex.join(["python3", os.path.relpath(os.path.abspath(__file__), REPO)] + sys.argv[1:]),
        "after_rule": {"is_known": f"{AFTER.__module__}.{getattr(AFTER, '__name__', AFTER)}",
                       "via_clitic": f"{getattr(VIA, '__module__', '?')}.{getattr(VIA, '__name__', VIA)}",
                       "before_rule": "exact then reversed only (the origin/main rule)"},
        "thresholds_sha256": hashlib.sha256(
            open(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"), "rb").read()).hexdigest(),
        "tree_dirty": (_state := _tree_state(a.out))["dirty"], "tree_dirty_paths": _state["paths"],
        "tree_untracked": _state["untracked"],
        "threshold_before": threshold_before, "threshold_after": threshold_after,
        "shipped_variant": SHIPPED_VARIANT, "shipped_column": SHIPPED_COLUMN,
        "clean_min_before": round(clean_min_b, 4), "clean_min_after": round(clean_min_a, 4),
        "derivation": "derive_lexical_threshold(neg_max, pos_min) = round((pos_min + neg_max) / 2, 2) — the "
                      "midpoint of the two graded ends, refused below a 0.10 gap (checker_measure.py)",
        "files": rows, "separation": separation, "calibration": calibration,
        "overlap": overlap, "article_restoration": restoration, "timing": timing(vocab),
    }
    if a.snowball:
        payload["snowball_fair"] = _snowball_summary(rows, threshold_before, threshold_after)
    text = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"written: {a.out}")
    print(f"clean minimum {clean_min_b:.4f} -> {clean_min_a:.4f}; "
          f"threshold {threshold_before} -> {threshold_after}")
    if separation:
        print(f"letter-swap max {separation['max_before']} -> {separation['max_after']} "
              f"(margin under {threshold_after}: {separation['margin_after']})")
    for label, juries in calibration.items():
        for jury, sides in juries.items():
            print(f"  {label:16} {jury:7} before={sides['before']['failing']} "
                  f"after={sides['after']['failing']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
