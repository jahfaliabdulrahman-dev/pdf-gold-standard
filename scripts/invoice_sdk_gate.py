"""F-G10 — the authority's own SDK on the XML we embedded.

The gate is not "our file looks right"; it is "the authority's validator, run on the bytes we attached,
prints `GLOBAL VALIDATION RESULT = PASSED`". It reads the XML back OUT of the PDF we produced, so it
measures the payload the buyer would actually extract.

Local only, by design: the SDK is 200 MB, it is not ours to redistribute, and the CI job declares
«غير مُشغَّلة هنا» rather than a green it did not earn. `install.sh` is never run — it writes to the shell's
rc file; `SDK_CONFIG` and `FATOORA_HOME` are set for this one command, and Java 11 is selected through
`JAVA_HOME` for this process only.

    python3 scripts/invoice_sdk_gate.py --samples <sdk>/Data/Samples --sdk <sdk-root>
    python3 scripts/invoice_sdk_gate.py --payload built.pdf --sdk <sdk-root>   # one built file, one verdict

`--payload` validates the XML embedded in ONE produced PDF — the reproduction command for a type the
six `CASES` do not carry (a `386` built from a mutated sample, the self-billing sample, …). It reads
`/AF[0]`, writes the bytes to its own directory and runs the same validator; it is not a shortcut around
`--samples`, it is the same measurement with the input named explicitly.
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import pikepdf  # noqa: E402

from pdf_gold.invoice.render import build  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402

PASS_LINE = "GLOBAL VALIDATION RESULT = PASSED"
CASES = (
    "Standard_Invoice", "Simplified_Invoice",
    "Standard_Credit_Note", "Standard_Debit_Note",
    "Simplified_Credit_Note", "Simplified_Debit_Note",
)


def java11() -> str | None:
    """JAVA_HOME for 11, or None. The SDK is built for 11 and fails on newer runtimes in ways that look
    like validation failures."""
    try:
        out = subprocess.run(["/usr/libexec/java_home", "-v", "11"], capture_output=True, text=True)
        return out.stdout.strip() or None
    except OSError:
        return None


def run_sdk(jar: str, sdk_home: str, xml_path: str, work: str) -> str:
    home = java11()
    if not home:
        raise RuntimeError("no Java 11 found (/usr/libexec/java_home -v 11 returned nothing)")
    # `config.local.json` is the SDK's own POSIX variant; `config.json` ships Windows paths and every schema
    # lookup then fails with `could not find the document` — measured, and it looks like a validation failure.
    config = os.path.join(sdk_home, "Configuration", "config.local.json")
    if not os.path.exists(config):
        config = os.path.join(sdk_home, "Configuration", "config.json")
    env = dict(os.environ, JAVA_HOME=home, FATOORA_HOME=sdk_home, SDK_CONFIG=config)
    # the flag ORDER is the contract, not a style choice: `-invoice <file> -validate` prints the result,
    # `-validate -invoice <file>` silently parses the file's DIRECTORY and fails on the first non-XML byte.
    result = subprocess.run([os.path.join(home, "bin", "java"), "-jar", jar, "-invoice", xml_path, "-validate"],
                            capture_output=True, text=True, env=env, cwd=os.path.dirname(xml_path), timeout=300)
    return (result.stdout or "") + (result.stderr or "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", help="the SDK's Data/Samples directory (the six-case run)")
    parser.add_argument("--sdk", required=True, help="the unpacked SDK root (holds the jar and Apps/)")
    parser.add_argument("--pdf", action="append", default=[], help="use this PDF instead of building one")
    parser.add_argument("--payload", metavar="PDF",
                        help="validate the XML embedded in ONE built PDF, once (no --samples needed)")
    args = parser.parse_args(argv)
    if args.payload and (args.samples or args.pdf):
        parser.error("--payload is the one-file mode; it does not combine with --samples/--pdf")
    if not args.payload and not args.samples:
        parser.error("--samples is required unless --payload is given")

    jar = (glob.glob(os.path.join(args.sdk, "**", "*.jar"), recursive=True) or [None])[0]
    if not jar:
        print("F-G10 NOT RUN — no SDK jar found; this is not a pass")
        return 2

    if args.payload:
        pdf = args.payload
        work = tempfile.mkdtemp(prefix="invoice-sdk-payload-")
        try:
            with pikepdf.open(pdf) as doc:
                payload = doc.Root["/AF"][0]["/EF"]["/F"].read_bytes()
                name = str(doc.Root["/AF"][0]["/F"])
            room = os.path.join(work, "room-payload")
            os.makedirs(room, exist_ok=True)
            xml_path = os.path.join(room, name if name.endswith(".xml") else "payload.xml")
            with open(xml_path, "wb") as fh:
                fh.write(payload)
            out = run_sdk(jar, args.sdk, xml_path, work)
            ok = PASS_LINE in out
            import hashlib as _h
            with open(pdf, "rb") as fh:
                _digest = _h.sha256(fh.read()).hexdigest()[:16]
            print(f"F-G10 payload: {'PASS' if ok else 'FAIL'} — "
                  f"{PASS_LINE if ok else 'the line is absent'} — {os.path.basename(pdf)} sha256:{_digest}")
            if not ok:
                print("\n".join(out.strip().splitlines()[-8:]))
            return 0 if ok else 1
        finally:
            shutil.rmtree(work, ignore_errors=True)

    failures = 0
    work = tempfile.mkdtemp(prefix="invoice-sdk-")
    try:
        for stem in CASES:
            if args.pdf:
                pdf = args.pdf[0]
            else:
                found = [os.path.join(root, stem + ".xml")
                         for root, _dirs, files in os.walk(args.samples) if stem + ".xml" in files]
                if not found:
                    print(f"F-G10 {stem}: NOT RUN — the sample is not on this machine")
                    continue
                pdf = os.path.join(work, stem + ".pdf")
                with open(found[0], "rb") as fh:
                    build(fh.read(), pdf)

            with pikepdf.open(pdf) as doc:
                payload = doc.Root["/AF"][0]["/EF"]["/F"].read_bytes()
            name = str(doc.Root["/AF"][0]["/F"]) if os.path.exists(pdf) else stem
            # one file in its own directory: the SDK resolves a relative `-invoice` against the folder
            room = os.path.join(work, "room-" + stem)
            os.makedirs(room, exist_ok=True)
            xml_path = os.path.join(room, name if name.endswith(".xml") else stem + ".xml")
            with open(xml_path, "wb") as fh:
                fh.write(payload)

            out = run_sdk(jar, args.sdk, xml_path, work)
            ok = PASS_LINE in out
            # The log names its INPUT: a PASSED line that does not say which bytes were validated cannot
            # prove anything about the build it is filed under.
            import hashlib as _h
            with open(pdf, "rb") as fh:
                _digest = _h.sha256(fh.read()).hexdigest()[:16]
            print(f"F-G10 {stem}: {'PASS' if ok else 'FAIL'} — {PASS_LINE if ok else 'the line is absent'}"
                  f" — built {os.path.basename(pdf)} sha256:{_digest}")
            if not ok:
                failures += 1
                print("\n".join(out.strip().splitlines()[-8:]))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
