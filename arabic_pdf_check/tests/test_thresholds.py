#!/usr/bin/env python3
"""The thresholds in the package are the ones the measurement derived — and nothing else is shipped.

  · presentation forms: value == max(declared, clean maximum)
  · ToUnicode gap share: value == max(declared, clean maximum)
  · orientation: arafix's published 0.30, and it is PASSED to the detector (a value in the manifest that no
    code reads is a sentence, not a threshold)
  · every key in `values` is consumed by the code — a key nobody reads is a lie in the report's manifest
  · the metric form of reader disagreement is REFUSED: its clean minimum is recorded in `observed.refused`,
    no threshold key exists for it, and the blind report only uses the deterministic page-empty form.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
THRESHOLDS = os.path.join(REPO, "arabic_pdf_check", "thresholds.json")
MEASUREMENTS = os.path.join(REPO, "docs", "checker-v0", "measurements", "pr2", "thresholds.json")
sys.path.insert(0, REPO)

fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        fails.append(name)


th = json.load(open(THRESHOLDS, encoding="utf-8"))
observed = th.get("observed") or {}
check("measured-at", bool(th.get("measured_at")), str(th.get("measured_at")))
check("command-recorded", "checker_measure.py" in (th.get("command") or ""), str(th.get("command")))
check("clean-set-size", int(observed.get("clean_files", 0)) >= 70, str(observed.get("clean_files")))

pf = th["values"]["presentation_forms"]
check("presentation-forms-derived",
      abs(pf["value"] - round(max(pf["declared"], observed["clean_max_presentation_forms"]), 4)) < 1e-9,
      f"value {pf['value']} declared {pf['declared']} clean {observed.get('clean_max_presentation_forms')}")
gap = th["values"]["tounicode_gap_ratio"]
check("gap-ratio-derived",
      abs(gap["value"] - round(max(gap["declared"], observed["clean_max_gap_ratio"]), 4)) < 1e-9,
      f"value {gap['value']} declared {gap['declared']} clean {observed.get('clean_max_gap_ratio')}")
lex = th["values"]["lexical_validity"]
# The floor is the MIDPOINT of the two graded ends since 2026-11-30. The ends are recorded in the manifest by
# the derivation itself, so this catches a hand-edited value, and the 0.20 clean-versus-planted rule is checked
# beside it — a manifest can satisfy the midpoint and still not separate.
check("lexical-validity-derived",
      abs(lex["value"] - round((observed["lexical_pos_min"] + observed["lexical_neg_max"]) / 2, 2)) < 1e-9,
      f"value {lex['value']} ends {observed.get('lexical_neg_max')}/{observed.get('lexical_pos_min')}")
check("lexical-validity-gap-recorded",
      observed.get("lexical_gap") is not None and observed["lexical_gap"] >= 0.10,
      f"gap {observed.get('lexical_gap')} against the declared 0.10")
check("lexical-validity-names-both-ends",
      str(observed.get("lexical_neg_case")) in lex["source"] and str(observed.get("lexical_pos_case")) in lex["source"],
      f"{observed.get('lexical_neg_case')} / {observed.get('lexical_pos_case')}")
check("lexical-validity-floor-below-clean",
      lex["value"] < observed["clean_min_lexical_validity"],
      f"floor {lex['value']} vs clean minimum {observed['clean_min_lexical_validity']}")

# The orientation threshold is arafix's published default; the checker must PASS it, not merely store it.
import conformance.checks.visual_order as vo                        # noqa: E402
check("visual-order-matches-arafix",
      abs(float(th["values"]["visual_order"]["value"]) - vo.THRESHOLD) < 1e-9,
      f"manifest {th['values']['visual_order']['value']} arafix {vo.THRESHOLD}")

blind_src = open(os.path.join(REPO, "arabic_pdf_check", "blind.py"), encoding="utf-8").read()
import ast                                                            # noqa: E402
tree = ast.parse(blind_src)
subscripts = {node.slice.value for node in ast.walk(tree)
              if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
              and node.value.id == "th" and isinstance(node.slice, ast.Constant)}
unread = [k for k in th["values"] if k not in subscripts]
check("every-threshold-is-read", not unread,
      f"never subscripted as th['<key>'] in blind.py: {unread}")

check("no-disagreement-threshold", not any(k.startswith("disagreement") for k in th["values"]),
      str(sorted(th["values"])))
check("refusal-recorded", "reader-disagreement-metric" in (observed.get("refused") or {}),
      str(observed.get("refused")))
check("clean-min-pair-recorded", "clean_min_pair_f1" in observed, "")

MEASUREMENTS_DIR = os.path.join(REPO, "docs", "checker-v0", "measurements")
measured = json.load(open(MEASUREMENTS, encoding="utf-8")) if os.path.exists(MEASUREMENTS) else None
# The snapshot may be declared superseded — the same escape the loop below has always honoured, applied to the
# named file too: otherwise the ONE snapshot this check names could never be retired, and a rule change would
# have to edit a historical artifact to pass. An unmarked stale snapshot still fails (both here and below).
# A pointer, not a string: the file it names must exist in this tree. A dangling pointer is exactly the way a
# staleness guard gets silenced without a superseding measurement, so it fails here.
superseded_by = (measured or {}).get("superseded_by") or ""
superseded = bool(superseded_by) and os.path.exists(os.path.join(REPO, superseded_by))
matches = bool(measured) and measured["values"] == th["values"] and measured["observed"] == observed
check("committed-measurement-matches", superseded or matches,
      "docs/checker-v0/measurements/pr2/thresholds.json is stale and carries no superseded_by that exists — "
      "re-run scripts/checker_measure.py or name the file that supersedes it")

# A superseded snapshot proves nothing about the manifest TODAY. If every committed snapshot is retired, the
# staleness guard compares nothing and a hand-edited threshold passes: the shipped values must stay BACKED by at
# least one live record, and that record must be the newest word on the subject.
snapshots = sorted(glob.glob(os.path.join(REPO, "docs", "checker-v0", "measurements", "**", "thresholds.json"),
                             recursive=True))


def _ends_at_the_shipped_values(path: str, seen: set[str] | None = None) -> bool:
    """Follow superseded_by to the end of the chain; the last snapshot must match what ships.

    A pointer that resolves is not enough: it can point at another retired snapshot, or at a file whose values
    are three keys out of date. Only the chain's TERMINUS decides whether the manifest is backed.
    """
    seen = seen or set()
    if path in seen:
        return False
    seen.add(path)
    try:
        d = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return False          # prose is not a pointer: a chain that ends in a README backs nothing
    if "values" not in d:
        return False
    nxt = d.get("superseded_by")
    if not nxt:
        # The terminus must be a MEASUREMENT RECORD, not the manifest it is supposed to back: pointing a retired
        # snapshot at arabic_pdf_check/thresholds.json would make it compare the manifest to itself and retire
        # without any superseding measurement — the exact hole this check exists to close.
        inside = os.path.abspath(path).startswith(os.path.abspath(MEASUREMENTS_DIR) + os.sep)
        return inside and d["values"] == th["values"]
    return _ends_at_the_shipped_values(os.path.join(REPO, nxt), seen)


def _load(p: str):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        return None          # reported by name in the loop below, not as a traceback here


live = [p for p in snapshots if (_load(p) or {}).get("superseded_by") is None and _load(p) is not None]
check("the shipped values are still backed by a live snapshot", bool(live),
      "every committed snapshot is marked superseded_by — nothing then compares the manifest to a measurement, "
      "so a hand-edited thresholds.json would pass")
for p in snapshots:
    if (_load(p) or {}).get("superseded_by"):
        check(f"superseded-chain-{os.path.relpath(p, REPO)}", _ends_at_the_shipped_values(p),
              f"{os.path.relpath(p, REPO)} is retired, and following superseded_by does not end at the shipped "
              f"values — a pointer to a retired or out-of-date snapshot proves nothing")
for p in snapshots:
    try:
        d = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # A malformed snapshot must fail BY NAME here: a traceback fails closed but loses the diagnostic this
        # check exists to give, and the chain walk would report the same file as «does not end at the shipped
        # values» — two different problems with one message.
        check(f"unmarked-measurement-{os.path.relpath(p, REPO)}", False,
              f"{os.path.relpath(p, REPO)} is not readable JSON ({type(exc).__name__})")
        continue
    if d.get("superseded_by"):
        continue
    check(f"unmarked-measurement-{os.path.relpath(p, REPO)}", d["values"] == th["values"],
          f"{p} is neither the shipped values nor marked superseded_by")

print()
if fails:
    print(f"THRESHOLDS FAILED — {fails}")
    raise SystemExit(1)
print("THRESHOLDS PASSED — the shipped values are the measured ones")
