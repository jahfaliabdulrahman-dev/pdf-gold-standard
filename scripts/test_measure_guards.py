#!/usr/bin/env python3
"""The two guards the audit of 2026-11-25 asked for, each with the case that must fail.

  1. `--tolerance` is PER KEY: a drift inside its own key's tolerance passes, a drift outside it fails, and a
     key with no tolerance is exactly zero. The audit's finding was one absolute 0.05 over keys whose scales
     run from 0.01 to 0.67.
  2. a missing clean document is a REFUSAL that names it. `--allow-missing doc=<reason>` is the only way past
     it, and the gap is carried into the artifact.

Every check below drives the function the script actually uses; none of them re-implements the rule.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)

import checker_measure as cm                                                     # noqa: E402
from conformance.checks import lexical                                           # noqa: E402

passed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed
    if not condition:
        print(f"FAIL {name} — {detail}")
        raise SystemExit(1)
    passed += 1
    print(f"PASS {name}")


def values(**kw) -> dict:
    return {k: {"value": v} for k, v in kw.items()}


def main() -> int:
    base = values(lexical_validity=0.67, presentation_forms=0.02, tounicode_gap_ratio=0.01)

    # ---- the per-key tolerance -----------------------------------------------------------------
    within = values(lexical_validity=0.64, presentation_forms=0.02, tounicode_gap_ratio=0.01)
    check("tolerance: -0.03 on lexical passes at its own 0.03",
          cm.unexplained_deltas(within, base, {"lexical_validity": 0.03}) == {},
          str(cm.unexplained_deltas(within, base, {"lexical_validity": 0.03})))
    check("tolerance: -0.031 on lexical fails at 0.03",
          cm.unexplained_deltas(values(lexical_validity=0.639), base, {"lexical_validity": 0.03})
          == {"lexical_validity": -0.031})
    inflated = values(lexical_validity=0.67, presentation_forms=0.08, tounicode_gap_ratio=0.07)
    caught = cm.unexplained_deltas(inflated, base, {"lexical_validity": 0.03})
    check("tolerance: presentation_forms +0.06 and gap +0.06 fail WITHOUT their own tolerance",
          caught == {"presentation_forms": 0.06, "tounicode_gap_ratio": 0.06}, str(caught))
    check("tolerance: the same drift passes only when its own key is given one",
          cm.unexplained_deltas(inflated, base, {"lexical_validity": 0.03, "presentation_forms": 0.06,
                                                 "tounicode_gap_ratio": 0.06}) == {})
    check("tolerance: identical manifests are empty", cm.unexplained_deltas(base, base, {}) == {})
    check("tolerance: an unknown key is refused",
          cm.unknown_tolerance_keys({"lexical_validty": 0.03}, base) == ["lexical_validty"])
    check("tolerance: a known key is not",
          cm.unknown_tolerance_keys({"lexical_validity": 0.03}, base) == [])
    check("tolerance: a bare token is refused", _raises(lambda: cm._tolerances(["0.05"])))
    check("tolerance: a non-number is refused", _raises(lambda: cm._tolerances(["lexical_validity=abc"])))

    # ---- the missing document ------------------------------------------------------------------
    missing_doc = os.path.join(tempfile.mkdtemp(prefix="docs-"), "absent.pdf")
    check("missing doc: the file really is absent (the control can produce the defect)",
          not os.path.exists(missing_doc))

    real_repo, real_docs, real_load = cm.REPO, cm.DOCS, cm.corpus_cases.load_all
    cm.REPO = os.path.dirname(missing_doc)
    cm.DOCS = {"absent": os.path.basename(missing_doc)}
    cm.corpus_cases.load_all = lambda: []
    try:
        try:
            cm.clean_files(tempfile.mkdtemp(prefix="cases-"))
            check("missing doc: undeclared is refused", False, "clean_files returned instead of refusing")
        except SystemExit as exc:
            check("missing doc: undeclared is refused by name", "absent" in str(exc), str(exc))
        rows, missing = cm.clean_files(tempfile.mkdtemp(prefix="cases-"), allow_missing={"absent": "not built here"})
        check("missing doc: declared is recorded, not silent",
              rows == [] and missing == {"absent": "not built here"}, f"{rows} {missing}")
        check("missing doc: a key that is not a document is refused",
              _raises(lambda: cm.clean_files(tempfile.mkdtemp(prefix="cases-"), allow_missing={"nope": "x"})))
    finally:
        cm.REPO, cm.DOCS, cm.corpus_cases.load_all = real_repo, real_docs, real_load

    # ---- the two-sided lexical floor (2026-11-30): both ends move the value, and a narrow gap is refused -------
    check("threshold: the midpoint of the two graded ends",
          cm.derive_lexical_threshold(0.429, 0.5713) == 0.5, str(cm.derive_lexical_threshold(0.429, 0.5713)))
    check("threshold: the deceptive end is READ, not decorative",
          cm.derive_lexical_threshold(0.30, 0.5713) == 0.44, str(cm.derive_lexical_threshold(0.30, 0.5713)))
    check("threshold: the sound end is READ too",
          cm.derive_lexical_threshold(0.429, 0.70) == 0.56, str(cm.derive_lexical_threshold(0.429, 0.70)))
    check("threshold: a gap of exactly 0.10 passes",
          cm.derive_lexical_threshold(0.40, 0.50) == 0.45, str(cm.derive_lexical_threshold(0.40, 0.50)))
    check("threshold: a gap of 0.099 is REFUSED", _raises(lambda: cm.derive_lexical_threshold(0.40, 0.499)))
    check("threshold: the refusal names the gap",
          "does not separate" in _message(lambda: cm.derive_lexical_threshold(0.40, 0.499)))
    check("threshold: 0.00 vs 0.00 is refused (an unmeasured end)",
          _raises(lambda: cm.derive_lexical_threshold(0.0, 0.0)))

    # ---- the committed anchors: readable, current, and stale the moment the rule or the lexicon moves ----------
    anchors = cm.load_anchors()
    check("anchors: the committed file matches the lexicon and the rule",
          anchors["lexicon_sha256"] == cm._sha256(lexical.SHIPPED_DATA)
          and anchors["lexical_py_sha256"] == cm._sha256(cm.LEXICAL_PY))
    check("anchors: the shipped variant is one of the measured ones", anchors["shipped_variant"] in ("a", "b"))
    for end in ("negatives", "positives"):
        for label, row in anchors[end].items():
            check(f"anchors: {label} carries both variants",
                  set(row["by_reader"]) == {"a", "b"} and row["by_reader"]["a"] and row["by_reader"]["b"],
                  str(row.keys()))
    check("anchors: calibration-55 is excluded, with a reason",
          "calibration-55" in anchors["excluded"] and "symptom" in anchors["excluded"]["calibration-55"]["owner_verdict"],
          str(list(anchors["excluded"])))
    stale = json.loads(json.dumps(anchors))
    stale["lexical_py_sha256"] = "0" * 64
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(stale, fh)
        stale_path = fh.name
    check("anchors: a stale hash is REFUSED by name",
          "stale" in _message(lambda: cm.load_anchors(stale_path)))
    os.unlink(stale_path)

    print(f"\nMEASURE GUARDS PASSED — {passed} check(s); the tolerance is per key and a missing document is a refusal")
    return 0


def _message(fn) -> str:
    """The refusal's own words: a guard that only fails is half a guard — it must say which end, which file."""
    try:
        fn()
    except SystemExit as exc:
        return str(exc)
    return ""


def _raises(fn) -> bool:
    try:
        fn()
    except SystemExit:
        return True
    return False


if __name__ == "__main__":
    sys.exit(main())
