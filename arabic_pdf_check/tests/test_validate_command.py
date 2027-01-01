#!/usr/bin/env python3
"""`arabic-pdf-check validate` and `python -m conformance validate` are one command, not two.

Compares stdout and exit code of both front doors on: a valid certificate, an edited certificate, another PDF,
a missing truth file, a missing --truth flag with --recheck, and a usage error (exit 2). The options live in
one function in conformance/cli.py (`add_validate_parser`); this guard fails if either front door drifts.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, REPO)

from conformance import certificate  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def run(module, args):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    return subprocess.run([sys.executable, "-m", module, "validate", *args], cwd=REPO, env=env,
                          capture_output=True, text=True, timeout=300)


def compare(label, args, want_rc):
    a = run("conformance", args)
    b = run("arabic_pdf_check", args)
    check(f"{label}: same exit code {want_rc}",
          a.returncode == want_rc and b.returncode == want_rc,
          f"conformance={a.returncode} arabic_pdf_check={b.returncode}")
    check(f"{label}: identical stdout",
          a.stdout == b.stdout, f"\n--- conformance\n{a.stdout}\n--- arabic_pdf_check\n{b.stdout}")
    return a


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="validate-command-")
    pdf = os.path.join(REPO, "tests", "vocalised_raw.pdf")
    truth = os.path.join(REPO, "tests", "vocalised_truth.txt")
    other_pdf = os.path.join(REPO, "conformance", "readers", "controls", "pdfium-row-order-fixture.pdf")
    truth_text = open(truth, encoding="utf-8-sig").read()
    cert = certificate.certify(pdf, truth_text=truth_text, truth_name="vocalised.txt")
    good = os.path.join(tmp, "good.cert.json")
    with open(good, "w", encoding="utf-8") as fh:
        json.dump(cert, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    edited = copy.deepcopy(cert)
    edited["verdict"] = "FAIL" if cert["verdict"] == "PASS" else "PASS"
    bad = os.path.join(tmp, "edited.cert.json")
    with open(bad, "w", encoding="utf-8") as fh:
        json.dump(edited, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    r = compare("valid certificate", [good, pdf], 0)
    check("valid certificate: names the certificate valid", "CERTIFICATE VALID" in r.stdout, r.stdout[-200:])
    r = compare("edited certificate", [bad, pdf], 1)
    check("edited certificate: names INVALID CERTIFICATE", "INVALID CERTIFICATE" in r.stdout, r.stdout[-200:])
    r = compare("another PDF", [good, other_pdf], 1)
    check("another PDF: names the file sha256 mismatch", "sha256" in r.stdout, r.stdout[-200:])
    missing_truth = os.path.join(tmp, "no-such-truth.txt")
    r = compare("missing truth file", [good, pdf, "--recheck", "--truth", missing_truth], 1)
    check("missing truth file: names the missing truth file", "truth file is missing" in r.stdout, r.stdout[-200:])
    r = compare("missing --truth with --recheck", [good, pdf, "--recheck"], 1)
    check("missing --truth with --recheck: names the missing text", "pass the same text" in r.stdout, r.stdout[-200:])
    compare("usage error (no arguments)", [], 2)

    print()
    if FAILS:
        print(f"VALIDATE COMMAND FAILED — {FAILS}")
        return 1
    print("VALIDATE COMMAND PASSED — one validate implementation behind both CLIs, stdout and exit code equal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
