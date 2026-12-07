#!/usr/bin/env python3
"""The twenty-two-case corpus: every fixture must produce its declared verdict, and only that one.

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
from pdf_gold.invoice import fields as F                               # noqa: E402
from pdf_gold.invoice.errors import RejectionCode                      # noqa: E402
from pdf_gold.invoice.format import (                                  # noqa: E402
    DOCUMENT_TYPE_LABEL,
    document_title,
    is_self_billed,
)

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


def kind_of(data: bytes) -> str:
    return parse_invoice(data).kind


EXPECTED = {
    "standard-clear.xml": ("ACCEPTED", "standard"),
    "simplified.xml": ("ACCEPTED", "simplified"),
    "standard-doc-allowance.xml": ("ACCEPTED", "standard"),
    "standard-rounding.xml": ("ACCEPTED", "standard"),
    "standard-no-crn.xml": ("ACCEPTED", "standard"),
    "standard-latin-id.xml": ("ACCEPTED", "standard"),
    "standard-unsigned.xml": ("REJECTED", RejectionCode.STANDARD_NOT_CLEARED.value),
    "xxe.xml": ("REJECTED", RejectionCode.XML_UNSAFE.value),
    "simplified-unsigned.xml": ("REJECTED", RejectionCode.SIMPLIFIED_NOT_SIGNED.value),
    # F3a — the five notes: both modes, plus the Latin-led credit note the PDFKit limit is measured on
    "standard-credit-note.xml": ("ACCEPTED", "standard"),
    "standard-debit-note.xml": ("ACCEPTED", "standard"),
    "simplified-credit-note.xml": ("ACCEPTED", "simplified"),
    "simplified-debit-note.xml": ("ACCEPTED", "simplified"),
    "standard-credit-note-latin.xml": ("ACCEPTED", "standard"),
    # F3b — the multi-page corpus: every one of them parsed, built and measured by the gates.
    "standard-multipage.xml": ("ACCEPTED", "standard"),
    "simplified-multipage.xml": ("ACCEPTED", "simplified"),
    "standard-credit-note-multipage.xml": ("ACCEPTED", "standard"),
    "standard-wrapped-multipage.xml": ("ACCEPTED", "standard"),
    "standard-multipage-60.xml": ("ACCEPTED", "standard"),
    # F3c — 386 in both subtypes, and self-billing as 388 + KSA-2 position 7 = 1 (never 389).
    "standard-prepayment.xml": ("ACCEPTED", "standard"),
    "simplified-prepayment.xml": ("ACCEPTED", "simplified"),
    "standard-self-billed.xml": ("ACCEPTED", "standard"),
}

#: `stem -> (kind, title)` for the four note fixtures: the title is the requirement, so it is asserted
#: against the page's own text in the gates and against the format map here.
NOTES = {
    "standard-credit-note.xml": ("credit", "إشعار دائن للفاتورة الضريبية"),
    "standard-debit-note.xml": ("debit", "إشعار مدين للفاتورة الضريبية"),
    "simplified-credit-note.xml": ("credit", "إشعار دائن للفاتورة الضريبية المبسطة"),
    "simplified-debit-note.xml": ("debit", "إشعار مدين للفاتورة الضريبية المبسطة"),
    "standard-credit-note-latin.xml": ("credit", "إشعار دائن للفاتورة الضريبية"),
}


def main() -> int:
    files = sorted(os.listdir(CORPUS))
    check("the corpus holds the twenty-two declared cases", len(files) == 22, f"found {len(files)}: {files}")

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

    # ---- no network, proven by a LISTENER that must stay silent -------------------------------
    # The earlier version replaced Python's socket.socket with a raiser. libxml2 resolves entities in
    # C and does not touch Python's socket, so the check could not fail: removing `no_network=True`
    # still passed. A real local listener is an observer outside the process.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(0.3)
        port = server.getsockname()[1]
        probe = raw.replace(
            b"http://127.0.0.1:9/never-fetched", f"http://127.0.0.1:{port}/x.dtd".encode()
        )
        got = verdict(probe)
        accepted = []
        try:
            conn, _addr = server.accept()
            accepted.append(conn)
            conn.close()
        except (socket.timeout, OSError):
            pass
    check(
        "xxe.xml is refused and the local listener accepted ZERO connections",
        got == ("REJECTED", RejectionCode.XML_UNSAFE.value) and not accepted,
        f"got {got}, connections={len(accepted)}",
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
    for name in EXPECTED:
        with open(os.path.join(CORPUS, name), encoding="utf-8") as f:
            text = f.read()
        check(
            f"{name}: carries the fake-seller notice",
            "TEST — NOT A TAX INVOICE" in text and "شركة اختبار" in text,
            "notice or fake name missing",
        )

    # ---- each named fixture actually holds the property its name claims ----------------------
    with open(os.path.join(CORPUS, "standard-latin-id.xml"), "rb") as f:
        latin = parse_invoice(f.read())
    check("case 5's invoice number really is the Latin one", latin.invoice_id == "INV-2026-001",
          f"got {latin.invoice_id!r}")
    with open(os.path.join(CORPUS, "standard-clear.xml"), "rb") as f:
        clear = parse_invoice(f.read())
    check("case 1's invoice number is not the Latin one", clear.invoice_id != "INV-2026-001",
          f"got {clear.invoice_id!r}")
    with open(os.path.join(CORPUS, "standard-no-crn.xml"), "rb") as f:
        no_crn = parse_invoice(f.read())
    check("case 4's seller really uses a non-CRN scheme", no_crn.seller.scheme_id == "700",
          f"got {no_crn.seller.scheme_id!r}")
    check("case 4's party id is the 700 number", no_crn.seller.party_id == "7001234567",
          f"got {no_crn.seller.party_id!r}")

    # ---- F3a: each note really is the kind its name claims, and carries both note fields ------
    for name, (want_kind, title) in NOTES.items():
        with open(os.path.join(CORPUS, name), "rb") as f:
            note = parse_invoice(f.read())
        check(f"{name}: kind={want_kind}, both note fields present, and the title is {title!r}",
              note.kind == want_kind and bool(note.billing_references) and bool(note.note_reasons)
              and document_title(note) == title,
              f"kind={note.kind} refs={note.billing_references} reasons={note.note_reasons}")
        check(f"{name}: its profile is one of the four note profiles", note.profile in F.NOTES,
              note.profile)
        check(f"{name}: `billing_reference` is the first reference",
              note.billing_reference == note.billing_references[0], note.billing_reference)
    with open(os.path.join(CORPUS, "standard-clear.xml"), "rb") as f:
        plain = parse_invoice(f.read())
    check("the 388 fixtures carry neither note field and sit in an invoice profile",
          plain.kind == "invoice" and plain.billing_references == () and plain.note_reasons == ()
          and plain.profile in F.INVOICES,
          f"{plain.kind} {plain.billing_references} {plain.note_reasons} {plain.profile}")

    # ---- F3c: the accepted type additions, and what the "نوع الفاتورة" row actually prints -----------
    # `386` is the prepayment invoice in both subtypes; self-billing is 388 + KSA-2 position 7 (`B`) = 1.
    # The TITLE carries the type (DD row 9); the template's optional type row prints the MODE only, and
    # that is declared here instead of being left for a reader to infer from the page.
    f3c = {
        "standard-prepayment.xml": ("386", "فاتورة الدفعة المقدمة", False, "قياسية"),
        "simplified-prepayment.xml": ("386", "فاتورة الدفعة المقدمة المبسطة", False, "مبسطة"),
        "standard-self-billed.xml": ("388", "فاتورة ذاتية ضريبية", True, "قياسية"),
    }
    for name, (type_code, title, self_billed, mode_word) in f3c.items():
        with open(os.path.join(CORPUS, name), "rb") as f:
            inv = parse_invoice(f.read())
        flag = is_self_billed(inv.kind, inv.mode, inv.transaction_code)
        check(f"{name}: BT-3={type_code}, title={title!r}, self_billed={self_billed}",
              inv.type_code == type_code and document_title(inv) == title and flag is self_billed,
              f"type={inv.type_code} title={document_title(inv)!r} self={flag}")
        check(f"{name}: the نوع الفاتورة row prints the mode {mode_word!r}, not the type",
              DOCUMENT_TYPE_LABEL[(inv.kind, inv.mode)] == mode_word,
              DOCUMENT_TYPE_LABEL[(inv.kind, inv.mode)])

    print()
    if FAILS:
        print(f"FAILED — {len(FAILS)} check(s): {FAILS}")
        return 1
    print(f"OK — {len(EXPECTED)} fixtures, their verdicts, the sign, BR-KSA-63, UTF-16, no network, no drift")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
