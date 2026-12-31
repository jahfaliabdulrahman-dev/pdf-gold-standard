#!/usr/bin/env python3
"""Every report has the shape it declares — the blind report against the version `blind.SCHEMA_VERSION`
names, a free-text certificate against `certificate.v2.json`."""
import ast
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)

import jsonschema                                          # noqa: E402

from arabic_pdf_check import blind, form_field_signals, markdown  # noqa: E402
from conformance import certificate                        # noqa: E402
from conformance.checks import segment_order               # noqa: E402

FAILS = []
PDF = os.path.join(REPO, "tests", "vocalised_raw.pdf")
TRUTH = "الحمدُ لله رب العالمين.\nهذا اختبار للنص المشكول: الْحَمْدُ، شَدَّة، تَنْوِين."


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


report = blind.check(PDF, json.load(open(os.path.join(REPO, "arabic_pdf_check/thresholds.json"))))
# ---- the contract's NAME, its `const` and the scopes come from ONE place (PR-12) --------------------
# `/1` was edited in place 18 times — including two changes to what `line` MEANS (PR-8: a number inside the
# band -> band*100+run; PR-11: -> band*1000+run) — while its `const` stayed `/1`, so a consumer that pinned a
# version could not tell the shapes apart. The version now lives in `blind.SCHEMA_VERSION`, the file is named
# after it, and every copy is compared here; `scope` is defined once in `$defs` and the emitter imports it.
VERSION = blind.SCHEMA_VERSION
SCHEMA_PATH = os.path.join(REPO, "arabic_pdf_check", "schema",
                           f"report.v{VERSION.split('/')[-1]}.json")
schema = json.load(open(SCHEMA_PATH))
check("schema-const-is-the-emitted-version", schema["properties"]["schema_version"]["const"] == VERSION,
      f"{schema['properties']['schema_version']['const']} != {VERSION}")
check("schema-file-is-named-after-its-const",
      os.path.basename(SCHEMA_PATH) == f"report.v{schema['properties']['schema_version']['const'].split('/')[-1]}.json",
      os.path.basename(SCHEMA_PATH))
check("scope-enum-is-the-code's", schema["$defs"]["scope"]["enum"] == list(segment_order.SCOPES),
      f"{schema['$defs']['scope']['enum']} != {list(segment_order.SCOPES)}")
_seg_evidence = next(b for b in schema["$defs"]["signal"]["allOf"]
                     if b["if"]["properties"]["id"].get("const") == "segment-order")["then"]["properties"]["evidence"]
_counts = _seg_evidence["properties"]["scope_counts"]
check("scope-counts-forces-exactly-the-known-scopes",
      _counts.get("minProperties") == len(segment_order.SCOPES) and "properties" not in _counts
      and _counts.get("propertyNames") == {"$ref": "#/$defs/scope"},
      json.dumps(_counts)[:200])
# The seven form-field counts and the one shared evidence block: the module's COUNT_KEYS is the source.
_ff_def = schema["$defs"]["form_field_counts"]
check("form-field-counts-one-definition",
      schema["properties"]["form_fields"] == {"$ref": "#/$defs/form_field_counts"}
      and set(_ff_def["properties"]) == set(form_field_signals.COUNT_KEYS)
      and set(_ff_def["required"]) == set(form_field_signals.COUNT_KEYS),
      str(sorted(_ff_def.get("properties", {}))))
_form_branch = next(b for b in schema["$defs"]["signal"]["allOf"]
                    if "form-field-appearance" in b["if"]["properties"]["id"].get("enum", []))
check("form-field-evidence-uses-the-one-definition",
      _form_branch["then"]["properties"]["evidence"] == {"$ref": "#/$defs/form_field_counts"}
      and set(_form_branch["if"]["properties"]["id"]["enum"]) == set(form_field_signals.SIGNAL_IDS),
      str(_form_branch["then"]["properties"]["evidence"])[:120])
try:
    jsonschema.validate(report, schema)
    check("blind-report-schema", True)
except jsonschema.ValidationError as exc:
    check("blind-report-schema", False, f"{exc.message} at {list(exc.absolute_path)}")
# Every id the checker can EMIT must be in the schema's enum. The blind report built above exercises one file and
# never trips the newer signals, so it cannot see this drift: a shipped report carrying `segment-order` failed
# validation while the suite stayed green (2026-11-25). The ids are read from the SOURCE, not from a list here —
# a list would be a second registry, free to drift with the first.
def emitted_ids(path: str) -> set[str]:
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_finding"
                and node.args):
            for sub in ast.walk(node.args[0]):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and "-" in sub.value:
                    out.add(sub.value)
    return out


emitted = emitted_ids(os.path.join(REPO, "arabic_pdf_check", "blind.py"))
declared = set(schema["$defs"]["signal"]["properties"]["id"]["enum"])
check("every-emitted-signal-id-is-declared", emitted <= declared, f"undeclared: {sorted(emitted - declared)}")
check("signal-ids-are-read-from-source", len(emitted) >= 10, f"{sorted(emitted)}")
check("form-signal-ids-are-declared", set(form_field_signals.SIGNAL_IDS) <= declared,
      f"undeclared: {sorted(set(form_field_signals.SIGNAL_IDS) - declared)}")
check("form-signal-ids-are-read-from-their-module", len(set(form_field_signals.SIGNAL_IDS)) == 3,
      f"{sorted(form_field_signals.SIGNAL_IDS)}")

check("blind-mode-is-blind", report["mode"] == "blind" and "verdict" not in report, str(report.get("mode")))
check("blind-no-percentage-key", not any(k in report for k in ("score", "ratio", "percentage", "pass")), "")

# ---- `segment-order` evidence is a CONTRACT, proved in BOTH directions (PR-8) ------------------------
# The geometry reference and a place on the page replace `voters`/`agree`: the order must be the one the page
# shows, so a report may not cite a jury at all. The shape is injected into a real report because this sample
# does not trip the signal — the claim under test is the schema's, not the sample's.
SEG = {"id": "segment-order", "level": "medium", "cause": "reader", "confidence": "high",
       "detail": "line(s) whose Arabic segment reverses the order the page shows",
       "evidence": {"runs": 3, "reference": "geometry", "line": 2002, "page": 2, "band": 2,
                    "scope": "run", "scope_counts": {"run": 3, "line-across-ltr": 0},
                    "example": {"words": ["المبلغ"], "display": ["المبلغ"], "reversed_of": ["المستحق"]},
                    "threshold": 2}}
with_seg = json.loads(json.dumps(report))
first_reader = next(iter(with_seg["readers"]))
with_seg["readers"][first_reader]["signals"].append(SEG)
try:
    jsonschema.validate(with_seg, schema)
    check("segment-order-evidence: the geometric shape validates", True)
except jsonschema.ValidationError as exc:
    check("segment-order-evidence: the geometric shape validates", False, f"{exc.message} at {list(exc.absolute_path)}")
voted = json.loads(json.dumps(with_seg))
# `reference` is KEPT: popping it too would let the validation fail on a missing required key, and the test
# would pass while a vote-shaped evidence silently validated. The only change is the two vote keys.
voted["readers"][first_reader]["signals"][-1]["evidence"].update({"voters": 3, "agree": 2})
try:
    jsonschema.validate(voted, schema)
    check("segment-order-evidence: a vote-shaped evidence is refused", False,
          "a report still citing voters/agree validated — the old shape must not be legal")
except jsonschema.ValidationError as exc:
    check("segment-order-evidence: a vote-shaped evidence is refused",
          "additionalProperties" in str(exc.message) or "voters" in str(exc.message), exc.message)
missing_page = json.loads(json.dumps(with_seg))
missing_page["readers"][first_reader]["signals"][-1]["evidence"].pop("page")
try:
    jsonschema.validate(missing_page, schema)
    check("segment-order-evidence: the page is required", False, "evidence without a page validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: the page is required", True)
missing_scope = json.loads(json.dumps(with_seg))
missing_scope["readers"][first_reader]["signals"][-1]["evidence"].pop("scope")
try:
    jsonschema.validate(missing_scope, schema)
    check("segment-order-evidence: the example scope is required", False, "evidence without a scope validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: the example scope is required", True)
missing_counts = json.loads(json.dumps(with_seg))
missing_counts["readers"][first_reader]["signals"][-1]["evidence"].pop("scope_counts")
try:
    jsonschema.validate(missing_counts, schema)
    check("segment-order-evidence: scope_counts is required", False, "evidence without scope_counts validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: scope_counts is required", True)
bad_counts = json.loads(json.dumps(with_seg))
bad_counts["readers"][first_reader]["signals"][-1]["evidence"]["scope_counts"]["run"] = "3"
try:
    jsonschema.validate(bad_counts, schema)
    check("segment-order-evidence: scope_counts must be numbers", False, "a string count validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: scope_counts must be numbers", True)
# The two names are NOT repeated as `properties`: a third scope cannot be invented by a report, and both known
# scopes must be present (`minProperties` == the enum's length, bound above). This is the case that fails if a
# later edit drops `propertyNames` and goes back to spelling the keys.
third = json.loads(json.dumps(with_seg))
third["readers"][first_reader]["signals"][-1]["evidence"]["scope_counts"]["paragraph"] = 0
try:
    jsonschema.validate(third, schema)
    check("segment-order-evidence: a third scope key is refused", False, "a third scope key validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: a third scope key is refused", True)
one_key = json.loads(json.dumps(with_seg))
one_key["readers"][first_reader]["signals"][-1]["evidence"]["scope_counts"].pop("line-across-ltr")
try:
    jsonschema.validate(one_key, schema)
    check("segment-order-evidence: both scope counts are required", False, "one scope key validated")
except jsonschema.ValidationError:
    check("segment-order-evidence: both scope counts are required", True)

cert = certificate.certify(PDF, truth_text=TRUTH, truth_name="vocalised.txt")   # the current emitter: /3
cert_schema_v2 = json.load(open(os.path.join(REPO, "conformance", "schema", "certificate.v2.json")))
cert_schema_v3 = json.load(open(os.path.join(REPO, "conformance", "schema", "certificate.v3.json")))
# The FIXED /2 sample: the emitter never writes `/2` again, so the closed schema keeps a real witness. Issued
# at 1f29f07 on tests/vocalised_raw.pdf + tests/vocalised_truth.txt, WITHOUT Poppler (its limitation carries a
# measured version that would age); not a corpus case (those files are generated and governed by ratchet.json).
FIXED_V2 = os.path.join(REPO, "tests", "vocalised_certificate_v2.json")
sample2 = json.load(open(FIXED_V2, encoding="utf-8"))
check("v2-sample-is-certificate-2",
      sample2.get("schema_version") == "certificate/2"
      and sample2["file"]["sha256"] == __import__("hashlib").sha256(open(PDF, "rb").read()).hexdigest(),
      str(sample2.get("schema_version")))
try:
    jsonschema.validate(sample2, cert_schema_v2)
    check("certificate-v2-schema", True)
except jsonschema.ValidationError as exc:
    check("certificate-v2-schema", False, f"{exc.message} at {list(exc.absolute_path)}")
try:
    jsonschema.validate(cert, cert_schema_v3)
    check("certificate-v3-schema", True)
except jsonschema.ValidationError as exc:
    check("certificate-v3-schema", False, f"{exc.message} at {list(exc.absolute_path)}")
check("certificate-truth-source", cert["source"]["kind"] == "truth" and cert["claims"] is None,
      json.dumps(cert.get("source"))[:120])
check("certificate-free-text-checks", {c["id"] for c in cert["checks"]} >=
      {"tounicode-coverage", "presentation-forms", "numerals-persian", "numerals-mixed", "private-keys"},
      str(sorted(c["id"] for c in cert["checks"])))
tmp = tempfile.mkdtemp(prefix="cert-v3-")
path = os.path.join(tmp, "cert.json")
json.dump(cert, open(path, "w", encoding="utf-8"), ensure_ascii=False)
truth_path = os.path.join(tmp, "truth.txt")
with open(truth_path, "w", encoding="utf-8") as fh:
    fh.write(TRUTH)
problems = certificate.validate(path, PDF, do_recheck=True, truth_path=truth_path)
check("certificate-v3-validates-and-rechecks", not problems, "; ".join(problems[:3]))
no_truth = certificate.validate(path, PDF, do_recheck=True)
check("certificate-v3-recheck-needs-truth", any("--truth" in p for p in no_truth), "; ".join(no_truth[:3]))
# The /2 sample validates against itself (schema, file hash, recomputed verdict). It is NOT rechecked here:
# its recorded reader versions are the ones it was issued with, not this runner's.
p2 = certificate.validate(FIXED_V2, PDF)
check("certificate-v2-validates", not p2, "; ".join(p2[:3]))
p2_no_truth = certificate.validate(FIXED_V2, PDF, do_recheck=True)
check("certificate-v2-recheck-needs-truth", any("--truth" in p for p in p2_no_truth), "; ".join(p2_no_truth[:3]))

md = markdown.render_blind(report)
check("markdown-no-pass", "PASS" not in md and "pass" not in md.lower(), "")
check("markdown-no-percent", "%" not in md, "")
check("markdown-lists-missing-readers", (not report["missing_readers"]) or "لم يعمل" in md, "")
check("markdown-names-every-reader", all(name in md for name in report["readers"]), "")

# ---- the v2/v3 contract: one source, a text hash that says it is a text hash, per-reader evidence, no v1
# corpus block. The same checks run on the FIXED /2 sample (the closed schema) and on the /3 certificate.
def contract_checks(tag, c, schema, evidence_keys):
    bad = json.loads(json.dumps(c))
    bad["corpus"] = {"case": "x", "category": "y", "manifest_sha256": "0" * 64, "cases": 1}
    try:
        jsonschema.validate(bad, schema)
        check(f"{tag}-rejects-corpus", False, "a certificate carried both `source` and the v1 `corpus` block")
    except jsonschema.ValidationError:
        check(f"{tag}-rejects-corpus", True)
    legacy = json.loads(json.dumps(c))
    legacy["source"].pop("text_sha256")
    legacy["source"]["sha256"] = "0" * 64
    try:
        jsonschema.validate(legacy, schema)
        check(f"{tag}-accepts-old-truth-hash", True)
    except jsonschema.ValidationError as exc:
        check(f"{tag}-accepts-old-truth-hash", False, exc.message)
    without = json.loads(json.dumps(c))
    without["source"].pop("text_sha256")
    try:
        jsonschema.validate(without, schema)
        check(f"{tag}-requires-a-truth-hash", False, "a truth source with no hash validated")
    except jsonschema.ValidationError:
        check(f"{tag}-requires-a-truth-hash", True)
    check(f"{tag}-readers-carry-evidence",
          all(evidence_keys <= set(r) for r in c["readers"].values()),
          str({n: sorted(set(r) - evidence_keys) for n, r in c["readers"].items()}))
    # Without per-reader evidence: refused by `validate`. For /2 the new-shape guard names it; for /3 the
    # schema requires the fields (a /3 certificate has no legacy shape).
    doctored = json.loads(json.dumps(c))
    first = next(iter(doctored["readers"]))
    doctored["readers"][first].pop("confidence")
    doctored_path = os.path.join(tmp, f"{tag}-no-evidence.json")
    with open(doctored_path, "w", encoding="utf-8") as fh:
        json.dump(doctored, fh, ensure_ascii=False)
    probs = certificate.validate(doctored_path, PDF)
    check(f"{tag}-validate-requires-evidence", any("confidence" in p for p in probs), "; ".join(probs[:3]))
    # A malformed certificate is a NAMED refusal, never a traceback: `source`/`readers` of the wrong JSON type
    # reach the guard before the schema runs, so the guard must check them (extended to /3).
    for field, bad_val in (("source", "x"), ("readers", ["pdfium"])):
        broken = json.loads(json.dumps(c))
        broken[field] = bad_val
        bpath = os.path.join(tmp, f"{tag}-bad-{field}.json")
        with open(bpath, "w", encoding="utf-8") as fh:
            json.dump(broken, fh, ensure_ascii=False)
        try:
            out = certificate.validate(bpath, PDF)
            check(f"{tag}-bad-{field}-is-named", any("JSON objects" in p for p in out), "; ".join(out[:2]))
        except Exception as exc:                                 # noqa: BLE001 - the point is the absence
            check(f"{tag}-bad-{field}-is-named", False, f"{type(exc).__name__}: {exc}")


contract_checks("v2", sample2, cert_schema_v2, {"confidence", "examples"})
contract_checks("v3", cert, cert_schema_v3, {"confidence", "errors", "error_counts"})
check("v3-readers-have-no-examples", all("examples" not in r for r in cert["readers"].values()),
      str([n for n, r in cert["readers"].items() if "examples" in r]))

# ---- a BOM in the customer's truth file is a byte-order mark, not the first character of the text
bom_truth = os.path.join(tmp, "bom.txt")
with open(bom_truth, "w", encoding="utf-8-sig") as fh:
    fh.write(TRUTH)
bom_out = os.path.join(tmp, "bom.json")
bom_md = os.path.join(tmp, "bom.md")
r = __import__("subprocess").run(
    [sys.executable, "-m", "arabic_pdf_check", "verify", PDF, "--truth", bom_truth, "-o", bom_out, "--md", bom_md],
    capture_output=True, text=True, timeout=900, cwd=REPO)
ok = os.path.exists(bom_out)
bom = json.load(open(bom_out, encoding="utf-8")) if ok else {}
check("bom-cli-runs", ok, (r.stderr or r.stdout).strip()[-200:])
check("bom-not-a-character", bom.get("source", {}).get("chars") == len(TRUTH),
      f"chars {bom.get('source', {}).get('chars')} vs {len(TRUTH)}")

print()
if FAILS:
    print(f"CHECKER SCHEMA FAILED — {FAILS}")
    raise SystemExit(1)
print(f"CHECKER SCHEMA PASSED — report.v{VERSION.split('/')[-1]}, certificate/3 and the fixed /2 sample validate")
