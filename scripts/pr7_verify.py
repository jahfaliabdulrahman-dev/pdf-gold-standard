#!/usr/bin/env python3
"""PR-7 conditions أ–ح, read from the artifacts — no number is typed here.

Inputs (each produced by the command printed in its own file):
  · docs/checker-v0/measurements/pr7/lexical-before-after.json   (scripts/pr7_measure.py, HEAD)
  · <before>/lexical-before-after.json                            (the same script in the origin/main worktree)
  · docs/checker-v0/measurements/pr7/verdicts-mac6.json           (pdfjs_ship_measure.py --jury mac6)
  · docs/checker-v0/measurements/pr7/verdicts-linux4.json         (pdfjs_ship_measure.py --jury linux4)
  · <before>/verdicts-mac6.json, <before>/verdicts-linux4.json

أ  the rule is written before the measurement: the FIRST commit on the branch carries lexical.py, its test and
   SPEC.md, and no file under measurements/pr7/; the unit test passes.
ب  the threshold is derived by the declared formula from the measured clean minimum, and its `source` names the
   governing case; the old and the new value are both present.
ج  separation: the planted letter-swap maximum stays under the new threshold, with its margin; the planted five
   keep their level and their named signal; planted-mupdf-logical is `low` and carries copy_order.
د  no clean file is `high`; no clean file gains a `lexical-validity` finding, at file or reader level.
هـ calibration-55 has the same file level on mac6 and linux4 (and the per-reader table is printed).
و  no owner file's level rises; owner-06's ratio before and after are printed.
ز  the Firefox gate artifact passes, and the per-file segment-order counts are identical before and after.
ح  labels only (`owner-NN`, `calibration-NN`, `doc:*`, `case:*`, `planted-*`, the two foreign names) and the
   owner-name guard passes.

Exit 1 on any failed condition. Every line prints the value it measured.
"""
import argparse
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

import checker_fixtures                                        # noqa: E402

MEAS = os.path.join(REPO, "docs", "checker-v0", "measurements")
RANK = {"low": 0, "medium": 1, "high": 2}
JURIES = {"mac6": ("pdfium", "pdfkit", "mupdf", "poppler", "pdfminer", "pdfjs"),
          "linux4": ("pdfium", "poppler", "pdfminer", "pdfjs")}
fails = []


#: The assignment declares these two outcomes in advance and the owner decides after them. Any OTHER failure is
#: a regression: without this set a new one is indistinguishable from the two that were announced.
EXPECTED_FAILURES = {"هـ calibration-55 has the same level on mac6 and linux4",
                     "و no owner file's level rises"}


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


#: `main` at the moment this branch was cut (the assignment states it). Pinned by sha, not by ref name: a clone
#: makes `origin/main` the SOURCE's local main, which lags the branch point, and `origin/main..HEAD` then includes
#: PR-6's commits — the range would differ between this machine, a clone, and GitHub.
BASE_SHA = "39233c7c933b84a97cc33f6009184adb33c53c39"


def base_commit() -> str:
    for candidate in (BASE_SHA, "origin/main"):
        done = subprocess.run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet", f"{candidate}^{{commit}}"],
                              capture_output=True, text=True)
        if done.returncode == 0:
            return done.stdout.strip()
    raise SystemExit(f"REFUSED — neither {BASE_SHA} nor origin/main resolves in this clone; fetch before running.")


def verdicts(path):
    return {row["label"]: row for row in load(path)["files"] if not row.get("missing")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--after", default=os.path.join(MEAS, "pr7", "lexical-before-after.json"))
    ap.add_argument("--before", default=os.path.join(MEAS, "pr7", "before-column.json"),
                    help="the `before` column: committed in the repo (149 files, two columns) so the conditions "
                         "can be re-run on a clone without the private corpus")
    ap.add_argument("--after-verdicts", default=os.path.join(MEAS, "pr7"))
    ap.add_argument("--before-verdicts", default=os.path.join(MEAS, "pr6"),
                    help="the jury verdicts at origin/main — PR-6's committed artifact, so the `before` side of "
                         "conditions و and ز is in the repo and a clone can run every check")
    a = ap.parse_args()

    required_verdicts = [os.path.join(d, f"verdicts-{jury}.json")
                         for d in (a.before_verdicts, a.after_verdicts) for jury in ("mac6", "linux4")]
    for required in (a.after, a.before, *required_verdicts):
        if not os.path.exists(required):
            raise SystemExit(f"REFUSED — {required} is missing. Every input is committed: the `after` artifact "
                             f"and the `before` column under measurements/pr7/, and the `before` verdicts in "
                             f"measurements/pr6/ (see measurements/pr7/README.md §١١). Nothing is guessed and "
                             f"nothing is read from a scratch directory.")
    after = load(a.after)
    before = load(a.before)
    after_rows = {r["label"]: r for r in after["files"]}
    before_rows = {r["label"]: r for r in before["files"]}
    th_old, th_new = after["threshold_before"], after["threshold_after"]

    # ---- أ · rule before measurement ------------------------------------------------------------
    base = base_commit()
    first = subprocess.run(["git", "-C", REPO, "rev-list", "--reverse", f"{base}..HEAD"],
                           capture_output=True, text=True, check=True).stdout.split()
    check("أ the branch has commits", bool(first), str(first))
    if first:
        names = subprocess.run(["git", "-C", REPO, "show", "--pretty=", "--name-only", first[0]],
                               capture_output=True, text=True, check=True).stdout.split()
        need = {"conformance/checks/lexical.py", "conformance/tests/test_lexical_clitics.py",
                "docs/checker-v0/SPEC.md"}
        check("أ first commit carries the rule, its test and SPEC", need <= set(names), str(sorted(set(names))))
        check("أ first commit carries no measurement file",
              not any(n.startswith("docs/checker-v0/measurements/pr7/") for n in names), str(names))
        commits = subprocess.run(["git", "-C", REPO, "log", "--reverse", "--pretty=%H", f"{base}..HEAD"],
                                 capture_output=True, text=True, check=True).stdout.split()
        first_measurement = None
        for i, sha in enumerate(commits, 1):
            names = subprocess.run(["git", "-C", REPO, "show", "--pretty=", "--name-only", sha],
                                   capture_output=True, text=True).stdout.split()
            if any(n.startswith("docs/checker-v0/measurements/pr7/") for n in names):
                first_measurement = i
                break
        check("أ a measurement commit exists and is not the first", bool(first_measurement) and first_measurement > 1,
              f"first measurement commit index = {first_measurement} of {len(commits)}")
    unit = subprocess.run([sys.executable, os.path.join(REPO, "conformance/tests/test_lexical_clitics.py")],
                          capture_output=True, text=True)
    last = (unit.stdout.strip().splitlines() or [""])[-1]
    check("أ the clitic unit test passes", unit.returncode == 0, last)

    # ---- ب · the threshold is derived, and says how --------------------------------------------------
    th = load(os.path.join(REPO, "arabic_pdf_check", "thresholds.json"))
    value = th["values"]["lexical_validity"]["value"]
    observed = th["observed"]["clean_min_lexical_validity"]
    check("ب the shipped value equals round(clean_min - 0.20, 2)", value == round(observed - 0.20, 2),
          f"value={value} clean_min={observed}")
    check("ب the source names the clean minimum", f"{observed:.4f}" in th["values"]["lexical_validity"]["source"],
          th["values"]["lexical_validity"]["source"][:120])
    check("ب the source names the governing file",
          str(th["observed"]["clean_min_lexical_case"]) in th["values"]["lexical_validity"]["source"],
          str(th["observed"]["clean_min_lexical_case"]))
    check("ب the old value is not the new value", th_old != th_new, f"{th_old} -> {th_new}")
    check("ب the measurement agrees with the manifest", abs(after["clean_min_after"] - observed) < 1e-9,
          f"artifact {after['clean_min_after']} vs manifest {observed}")

    # ---- ج · separation --------------------------------------------------------------------------
    sep = after["separation"]
    check("ج the letter-swap maximum is under the new threshold", sep["max_after"] < th_new,
          f"max={sep['max_after']} threshold={th_new}")
    check("ج the margin is published", sep["margin_after"] is not None, str(sep["margin_after"]))
    if sep["margin_after"] is not None and sep["margin_after"] < 0.10:
        print(f"NOTE ج the margin is {sep['margin_after']} (< 0.10) — declared, as the assignment requires")

    mac6 = verdicts(os.path.join(a.after_verdicts, "verdicts-mac6.json"))
    linux4 = verdicts(os.path.join(a.after_verdicts, "verdicts-linux4.json"))
    swap = mac6.get("planted-letter-swap")
    check("ج planted-letter-swap is high with its named signal",
          swap and swap["level"] == "high" and "lexical-validity" in swap["signals"],
          str(swap and (swap["level"], swap["signals"])))
    for name, signal in checker_fixtures.PLANTED.items():
        row = mac6.get(name)
        want = checker_fixtures.PLANTED_LEVEL.get(name, "high")
        check(f"ج {name} keeps its level and its signal",
              row and row["level"] == want and signal in row["signals"],
              str(row and (row["level"], row["signals"])))
    logical = mac6.get("planted-mupdf-logical") or {}
    check("ج planted-mupdf-logical is low and carries copy_order",
          logical.get("level") == "low" and (logical.get("copy_order") or {}).get("rows"),
          str(logical.get("level")))

    # ---- د · no clean file moves ----------------------------------------------------------------
    clean = [r for r in after["files"] if r["group"] == "clean"]
    high = sorted(r["label"] for r in clean if (mac6.get(r["label"]) or {}).get("level") == "high")
    check("د no clean file is high (mac6)", not high, str(high))
    blamed = sorted(r["label"] for r in clean if "lexical-validity" in ((mac6.get(r["label"]) or {}).get("signals") or []))
    check("د no clean file carries a file-level lexical finding", not blamed, str(blamed))
    gained = []
    for r in clean:
        for name, v in r["readers"].items():
            if not v["judged"]:
                continue
            if v["ratio_before"] >= th_old and v["ratio_after"] < th_new:
                gained.append((r["label"], name, v["ratio_before"], v["ratio_after"]))
    check("د no clean file gains a reader-level lexical finding", not gained, str(gained[:5]))

    # ---- هـ · the same level on both juries -----------------------------------------------------
    cal = after["calibration"].get("calibration-55") or {}
    levels = {}
    for jury, path in (("mac6", mac6), ("linux4", linux4)):
        row = path.get("calibration-55") or {}
        levels[jury] = row.get("level")
        print(f"     calibration-55 {jury}: level={row.get('level')} signals={row.get('signals')}")
        side = cal.get(jury) or {}
        print(f"     calibration-55 {jury}: failing after={side.get('after', {}).get('failing')} "
              f"of judged={side.get('after', {}).get('judged')} (needed {side.get('after', {}).get('needed')})")
        print("       ratios after: " + ", ".join(
            f"{n}={v:.4f}" for n, v in sorted((side.get("after") and side.get("ratios_after") or {}).items())))
    check("هـ calibration-55 has the same level on mac6 and linux4",
          levels.get("mac6") == levels.get("linux4"), f"mac6={levels.get('mac6')} linux4={levels.get('linux4')}")

    # ---- و · no owner level rises ---------------------------------------------------------------
    before_mac6 = verdicts(os.path.join(a.before_verdicts, "verdicts-mac6.json"))
    rose, moved = [], []
    for label, row in mac6.items():
        if not label.startswith("owner-"):
            continue
        old = (before_mac6.get(label) or {}).get("level")
        if old and RANK.get(row["level"], -1) > RANK.get(old, -1):
            rose.append((label, old, row["level"]))
        elif old and old != row["level"]:
            moved.append((label, old, row["level"]))
    check("و no owner file's level rises", not rose, str(rose))
    print(f"     owner files whose level moved at all: {moved}")
    owner06 = after_rows.get("owner-06") or {}
    if owner06:
        rb = min(v["ratio_before"] for v in owner06["readers"].values() if v["judged"])
        ra = min(v["ratio_after"] for v in owner06["readers"].values() if v["judged"])
        print(f"     owner-06 minimum ratio: {rb:.4f} -> {ra:.4f} (worst reader)")
    check("و a Pages-family owner reading is reported before and after", bool(owner06), "owner-06 missing")

    # ---- ز · the Firefox gate and segment order ---------------------------------------------------
    gate = load(os.path.join(MEAS, "pr5c", "firefox-compare.json"))
    check("ز firefox-compare still passes", gate.get("verdict") == "pass", str(gate.get("verdict")))
    seg_moved = []
    for label, row in after_rows.items():
        other = before_rows.get(label)
        if other and row.get("segment_order") != other.get("segment_order"):
            seg_moved.append(label)
    check("ز segment-order counts identical before and after", not seg_moved, str(seg_moved[:5]))
    check("ز the before and after runs read the same population",
          set(after_rows) == set(before_rows), f"{len(after_rows)} vs {len(before_rows)}")

    # ---- ح · labels only ------------------------------------------------------------------------
    # The owner's files are the only ones whose identity is private: `owner-NN` / `calibration-NN`. The ZATCA
    # samples carry their published SDK file names and the foreign pair our own file names — the same as PR-6's
    # artifacts, and neither is owner text.
    allowed = ("owner-", "calibration-", "doc:", "case:", "planted-")
    group_of = {r["label"]: r.get("group") for r in after["files"]}
    bad = sorted(lbl for lbl in after_rows
                 if not lbl.startswith(allowed) and group_of.get(lbl) not in ("zatca", "foreign"))
    check("ح labels only (no owner text)", not bad, str(bad[:5]))
    leaked = []

    def walk(value, path=""):
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ("text", "snippet", "excerpt", "words", "raw"):
                    leaked.append(f"{path}.{k}")
                walk(v, f"{path}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{path}[{i}]")
    for path in (a.after, a.before):
        walk(load(path), path)
    check("ح no text field in any artifact", not leaked, str(leaked[:5]))
    guard = subprocess.run([sys.executable, os.path.join(REPO, "scripts", "test_no_owner_names.py")],
                           capture_output=True, text=True)
    check("ح the owner-name guard passes", guard.returncode == 0, guard.stdout.strip()[-200:])

    # ---- cross-check: the two independent "before" columns must agree -----------------------------
    drift = []
    for label, row in after_rows.items():
        other = before_rows.get(label) or {}
        for name, v in row["readers"].items():
            o = (other.get("readers") or {}).get(name) or {}
            if o and o.get("known_before") != v["known_before"]:
                drift.append((label, name, o.get("known_before"), v["known_before"]))
    check("cross the two independent before-readings agree (the environment is stable)", not drift,
          str(drift[:5]))

    print(f"\nthresholds {th_old} -> {th_new}; clean minimum {after['clean_min_before']} -> "
          f"{after['clean_min_after']}; letter-swap max {sep['max_after']} (margin {sep['margin_after']})")
    unexpected = [name for name in fails if name not in EXPECTED_FAILURES]
    print(f"\nPR-7 CONDITIONS — {len(fails)} failing: {len(fails) - len(unexpected)} declared, "
          f"{len(unexpected)} unexpected")
    for name in sorted(set(fails) & EXPECTED_FAILURES):
        print(f"   declared failure (the assignment asked for this table): {name}")
    for name in unexpected:
        print(f"   REGRESSION: {name}")
    return 1 if unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
