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
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import pikepdf  # noqa: E402

from pdf_gold.invoice.render import build  # noqa: E402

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


def run_sdk(home: str, jar: str, sdk_home: str, xml_path: str) -> str:
    """Run the authority's validator with `home` as JAVA_HOME. The caller resolves Java 11 once per
    validation and reports its absence as NOT RUN; raising here would make one missing environment two
    behaviours."""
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


def validate_pdf(jar: str, sdk_home: str, pdf: str, label: str, work: str) -> tuple[bool | None, str]:
    """Validate the XML embedded in ONE produced PDF — the same body both modes use.

    Returns `(None, reason)` when the ENVIRONMENT cannot run the validator — no Java 11, no `/AF`
    payload, an unreadable file — as one contract, not two: NOT RUN in both modes, and the process exit
    is 2 (`--payload` returns directly; the six-case run counts it and returns 2 after the loop). A PDF
    that was built without its payload and a machine without Java 11 are both environment failures —
    The `/AF` payload is a property of THIS file and is read first: on a machine without Java, an invoice
    built without its payload must report the build defect (`no /AF entry`), not the missing environment.
    Both are NOT RUN, but the reason names the thing the build can fix.
    """
    try:
        with pikepdf.open(pdf) as doc:
            af = doc.Root.get("/AF")
            if af is None or len(af) != 1:
                return None, "no /AF entry"
            fs = af[0]
            stream = (fs.get("/EF") or {}).get("/F")
            if stream is None:
                return None, "no /EF/F stream"
            payload = stream.read_bytes()
            name = str(fs.get("/F", "")) or "payload.xml"
    except Exception as exc:  # pikepdf's error classes are not ours to enumerate
        return None, f"{type(exc).__name__}: {exc}"

    # Resolved only after the file's own payload was read, so its absence cannot mask a build defect.
    home = java11()
    if not home:
        return None, "no Java 11 found (/usr/libexec/java_home -v 11 returned nothing)"

    # one file in its own directory: the SDK resolves a relative `-invoice` against the folder
    room = os.path.join(work, "room-" + label)
    os.makedirs(room, exist_ok=True)
    xml_path = os.path.join(room, name if name.endswith(".xml") else label + ".xml")
    with open(xml_path, "wb") as fh:
        fh.write(payload)

    out = run_sdk(home, jar, sdk_home, xml_path)
    ok = PASS_LINE in out
    # The log names its INPUT: a PASSED line that does not say which bytes were validated cannot
    # prove anything about the build it is filed under.
    with open(pdf, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()[:16]
    print(f"F-G10 {label}: {'PASS' if ok else 'FAIL'} — {PASS_LINE if ok else 'the line is absent'}"
          f" — built {os.path.basename(pdf)} sha256:{digest}")
    if not ok:
        print("\n".join(out.strip().splitlines()[-8:]))
        return False, ""
    return True, ""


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
        work = tempfile.mkdtemp(prefix="invoice-sdk-payload-")
        try:
            ok, reason = validate_pdf(jar, args.sdk, args.payload, "payload", work)
            if ok is None:
                print(f"F-G10 payload: NOT RUN — {reason}; this is not a pass")
                return 2
            return 0 if ok else 1
        finally:
            shutil.rmtree(work, ignore_errors=True)

    failures = 0
    not_run = 0
    work = tempfile.mkdtemp(prefix="invoice-sdk-")
    try:
        for stem in CASES:
            if args.pdf:
                pdf = args.pdf[0]
            else:
                found = [os.path.join(root, stem + ".xml")
                         for root, _dirs, files in os.walk(args.samples) if stem + ".xml" in files]
                if not found:
                    print(f"F-G10 {stem}: NOT RUN — the sample is not on this machine; this is not a pass")
                    not_run += 1
                    continue
                pdf = os.path.join(work, stem + ".pdf")
                with open(found[0], "rb") as fh:
                    build(fh.read(), pdf)

            ok, reason = validate_pdf(jar, args.sdk, pdf, stem, work)
            if ok is None:
                print(f"F-G10 {stem}: NOT RUN — {reason}; this is not a pass")
                not_run += 1
            elif not ok:
                failures += 1
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if failures:
        return 1
    if not_run:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
