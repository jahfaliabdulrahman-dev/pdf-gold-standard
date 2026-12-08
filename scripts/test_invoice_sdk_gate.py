#!/usr/bin/env python3
"""F-G10's missing-environment contract: no Java 11 is NOT RUN (exit 2), never a stack trace.

The mutation this check exists for: `java11()` returns None. Before, `run_sdk` raised `RuntimeError`
and the process died with a traceback, so the one fact "this machine cannot run the validator" had two
behaviours depending on what else was missing. It now takes the SAME path as a PDF without its `/AF`
payload: `validate_pdf` returns `(None, reason)`, the caller prints `NOT RUN — reason`, and the exit is
2. A machine without Java 11 must never read as PASSED (a green it did not earn) or FAILED (a document
it did not judge).

    python3 scripts/test_invoice_sdk_gate.py
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import pikepdf  # noqa: E402

import invoice_sdk_gate as gate  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    work = tempfile.mkdtemp(prefix="sdk-gate-contract-")
    original = gate.java11
    try:
        jar = os.path.join(work, "fake.jar")            # the jar lookup runs before the environment check
        with open(jar, "wb") as fh:
            fh.write(b"not a jar")
        pdf = os.path.join(work, "no-af.pdf")           # a readable PDF with no /AF payload
        with pikepdf.new() as doc:
            doc.add_blank_page()
            doc.save(pdf)
        with_af = os.path.join(work, "with-af.pdf")     # a readable PDF that DOES carry one payload
        with pikepdf.new() as doc:
            doc.add_blank_page()
            doc.attachments["payload.xml"] = b"<x/>"
            doc.save(with_af)
        with pikepdf.open(with_af) as doc:
            if doc.Root.get("/AF") is None:
                raise SystemExit("fixture failed: pikepdf did not write /AF")

        gate.java11 = lambda: None
        try:
            # The file's own property is read first: a missing payload must name the build defect even
            # on a machine with no Java, or the environment hides the thing the build can fix.
            ok, reason = gate.validate_pdf(jar, work, pdf, "payload", work)
            check("no Java 11 and no /AF ⇒ the /AF defect is named (checked before Java)",
                  ok is None and reason == "no /AF entry", f"{ok!r} {reason!r}")
            ok, reason = gate.validate_pdf(jar, work, with_af, "payload", work)
            check("no Java 11 with a payload ⇒ validate_pdf returns NOT RUN, not an exception",
                  ok is None and "Java 11" in reason, f"{ok!r} {reason!r}")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = gate.main(["--payload", with_af, "--sdk", work])
            out = buf.getvalue()
            check("no Java 11 ⇒ --payload exits 2", code == 2, f"exit={code}")
            check("no Java 11 ⇒ the log says NOT RUN and names the reason",
                  "NOT RUN" in out and "Java 11" in out, out.strip()[-300:])
            check("no Java 11 ⇒ neither PASSED nor FAILED is printed",
                  gate.PASS_LINE not in out and "FAIL" not in out, out.strip()[-300:])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = gate.main(["--payload", pdf, "--sdk", work])
            out = buf.getvalue()
            check("no Java 11 and no /AF ⇒ --payload exits 2 naming /AF",
                  code == 2 and "NOT RUN" in out and "/AF" in out and "Java 11" not in out,
                  out.strip()[-300:])
        finally:
            gate.java11 = original

        # The other environment failure keeps its own reason and does not launch Java at all: one contract,
        # two named reasons, and neither borrows the other's.
        gate.java11 = lambda: "/nonexistent-java-home"
        try:
            ok, reason = gate.validate_pdf(jar, work, pdf, "payload", work)
            check("a missing /AF still returns its own reason without launching Java",
                  ok is None and reason == "no /AF entry", f"{ok!r} {reason!r}")
        finally:
            gate.java11 = original
    finally:
        gate.java11 = original
        shutil.rmtree(work, ignore_errors=True)

    print()
    if FAILS:
        print(f"SDK GATE CONTRACT FAILED — {FAILS}")
        return 1
    print("SDK GATE CONTRACT PASSED — one NOT RUN contract, exit 2, and a named reason")
    return 0


if __name__ == "__main__":
    sys.exit(main())
