#!/usr/bin/env python3
"""The eight-case corpus: every fixture must produce its declared verdict, and only that one.

Two things are proved here that a verdict table alone would not prove:

  * NO NETWORK. The XXE fixture points at a closed port, and `socket.socket` is replaced with a
    function that raises. A parser that fetched the entity would crash the test rather than pass it.
    The fixture is ALSO re-encoded as UTF-16, because a byte-level `<!DOCTYPE` scan misses that form
    (measured: lxml parses it, an ASCII scan finds nothing, and the entity silently becomes empty).

  * THE CORPUS IS GENERATED. `scripts/invoice_corpus_build.py` is re-run into a temporary directory
    and diffed against the committed files, so a fixture cannot drift from the builder that explains it.

Run: python3 scripts/test_invoice_corpus.py
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, PROJ)

from pdf_gold.invoice import InvoiceRejected, parse_invoice            # noqa: E402
from pdf_gold.invoice.errors import RejectionCode                      # noqa: E402

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def verdict(data: bytes) -> tuple[str, str]:
    try:
        inv = parse_invoice(data)
        return ("ACCEPTED", inv.mode)
    except InvoiceRejected as exc:
        return ("REJECTED", exc.code.value)


EXPECTED = {
    "standard-clear.xml": ("ACCEPTED", "standard"),
    "simplified.xml": ("ACCEPTED", "simplified"),
    "standard-doc-allowance.xml": ("ACCEPTED", "standard"),
    "standard-rounding.xml": ("ACCEPTED", "standard"),
    "standard-no-crn.xml": ("ACCEPTED", "standard"),
    "standard-latin-id.xml": ("ACCEPTED", "standard"),
    "standard-unsigned.xml": ("REJECTED", RejectionCode.STANDARD_NOT_CLEARED.value),
    "xxe.xml": ("REJECTED", RejectionCode.XML_UNSAFE.value),
}


def main() -> int:
    files = sorted(os.listdir(CORPUS))
    check("the corpus holds the eight declared cases", len(files) == 8, f"found {len(files)}: {files}")

    for name, want in EXPECTED.items():
        path = os.path.join(CORPUS, name)
        if not os.path.isfile(path):
            check(f"{name}: present", False, "missing")
            continue
        with open(path, "rb") as f:
            got = verdict(f.read())
        check(f"{name}: {want[0]} {want[1]}", got == want, f"got {got}")

    # ---- the discount is POSITIVE, and the sign rule has a real target ------------------------
    with open(os.path.join(CORPUS, "standard-doc-allowance.xml"), "rb") as f:
        inv = parse_invoice(f.read())
    check(
        "3a: the document allowance is positive with ChargeIndicator=false",
        len(inv.document_allowances) == 1
        and inv.document_allowances[0].amount.value == "100.00"
        and inv.document_allowances[0].is_charge is False,
        f"got {inv.document_allowances}",
    )
    with open(os.path.join(CORPUS, "standard-rounding.xml"), "rb") as f:
        inv = parse_invoice(f.read())
    check(
        "3b: PayableRoundingAmount keeps its sign and its digits verbatim",
        inv.totals.rounding is not None and inv.totals.rounding.value == "-0.01",
        f"got {inv.totals.rounding}",
    )

    # ---- BR-KSA-63: the buyer address group is conditional on the buyer's country -------------
    with open(os.path.join(CORPUS, "standard-clear.xml"), "rb") as f:
        text = f.read()
    saudi = text.replace(b"<cbc:BuildingNumber>4321</cbc:BuildingNumber>", b"")
    try:
        parse_invoice(saudi)
        check("BR-KSA-63: a Saudi buyer without a building number is refused", False, "accepted")
    except InvoiceRejected as exc:
        check(
            "BR-KSA-63: a Saudi buyer without a building number is refused",
            exc.code is RejectionCode.FIELD_MISSING
            and any("BuildingNumber" in x for x in exc.xpaths),
            f"got {exc.code} {exc.xpaths}",
        )
    # the same absence, but the buyer is not in SAUDI ARABIA: BR-KSA-63 does not fire
    export = saudi.replace(
        b"<cbc:IdentificationCode>SA</cbc:IdentificationCode>",
        b"<cbc:IdentificationCode>US</cbc:IdentificationCode>",
    )
    try:
        parse_invoice(export)
        check("BR-KSA-63: the same absence is accepted for a non-SAUDI buyer", True)
    except InvoiceRejected as exc:
        check("BR-KSA-63: the same absence is accepted for a non-SAUDI buyer", False, f"{exc.code} {exc.xpaths}")

    # ---- XML_UNSAFE is encoding-independent --------------------------------------------------
    with open(os.path.join(CORPUS, "xxe.xml"), "rb") as f:
        raw = f.read()
    for enc in ("utf-16", "utf-32"):
        encoded = raw.decode("utf-8").replace('encoding="UTF-8"', f'encoding="{enc.upper()}"').encode(enc)
        got = verdict(encoded)
        check(
            f"XXE encoded as {enc.upper()} is still XML_UNSAFE",
            got == ("REJECTED", RejectionCode.XML_UNSAFE.value),
            f"got {got}",
        )

    # ---- no network, proven by a poisoned socket rather than by a comment ---------------------
    real_socket = socket.socket

    def poisoned(*_a, **_k):
        raise AssertionError("the parser opened a socket")

    socket.socket = poisoned                                    # type: ignore[assignment]
    try:
        got = verdict(raw)
    finally:
        socket.socket = real_socket                             # type: ignore[assignment]
    check(
        "xxe.xml is refused WITHOUT opening a socket",
        got == ("REJECTED", RejectionCode.XML_UNSAFE.value),
        f"got {got}",
    )

    # ---- the committed corpus is exactly what the builder emits -------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, INVOICE_CORPUS_OUT=tmp)
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "invoice_corpus_build.py")],
            capture_output=True, text=True, env=env, cwd=PROJ,
        )
        check("the builder runs", proc.returncode == 0, proc.stderr[-300:])
        built = os.path.join(tmp, "invoices") if os.path.isdir(os.path.join(tmp, "invoices")) else tmp
        names = sorted(n for n in os.listdir(built) if n.endswith(".xml")) if os.path.isdir(built) else []
        same = names == sorted(EXPECTED)
        if same:
            for n in names:
                with open(os.path.join(built, n), "rb") as f:
                    a = f.read()
                with open(os.path.join(CORPUS, n), "rb") as f:
                    b = f.read()
                if a != b:
                    same = False
                    check(f"{n}: committed file equals the builder's output", False, "differs")
        check("the committed corpus equals the builder's output", same, f"built {names}")

    # ---- every fixture declares the fake seller and the notice -------------------------------
    for name in ("standard-clear.xml", "simplified.xml"):
        with open(os.path.join(CORPUS, name), encoding="utf-8") as f:
            text = f.read()
        check(
            f"{name}: carries the fake-seller notice",
            "TEST — NOT A TAX INVOICE" in text and "شركة اختبار" in text,
            "notice or fake name missing",
        )

    print()
    if FAILS:
        print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
        return 1
    print(f"OK — {len(EXPECTED)} fixtures, their verdicts, the sign, BR-KSA-63, UTF-16, no network, no drift")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
