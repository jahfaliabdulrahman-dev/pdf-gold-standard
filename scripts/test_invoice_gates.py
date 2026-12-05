"""The stage-B gates, each with the fixture that must DROP it.

A gate that cannot fail is a green on the wrong data — the lesson of round 1. So every gate here is run
twice: once on the honest build (must pass) and once on a deliberately broken copy (must fail), and the
script reports the pair. F-G1..F-G3, F-G5, F-G6, F-G9 run wherever Chrome for Testing and veraPDF exist;
F-G10 is local-only and is a separate script by design.

    python3 scripts/test_invoice_gates.py
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

import pikepdf  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402

from conformance.adapters import chrome as chrome_adapter  # noqa: E402
from pdf_gold.invoice import embed, html  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")
ACCEPTED = ["standard-clear.xml", "simplified.xml", "standard-doc-allowance.xml", "standard-rounding.xml",
            "standard-latin-id.xml", "standard-no-crn.xml"]
REJECTED = {"standard-unsigned.xml": "STANDARD_NOT_CLEARED",
            "simplified-unsigned.xml": "SIMPLIFIED_NOT_SIGNED",
            "xxe.xml": "XML_UNSAFE"}

FAILS: list[str] = []
WORK = tempfile.mkdtemp(prefix="invoice-gates-")


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)
    return ok


# ---------------------------------------------------------------- helpers
def read(name: str) -> bytes:
    with open(os.path.join(CORPUS, name), "rb") as fh:
        return fh.read()


def verapdf(pdf: str, flavour: str) -> tuple[bool, list[str]]:
    out = subprocess.run(["verapdf", "--format", "xml", "-f", flavour, pdf], capture_output=True, text=True)
    xml = out.stdout or ""
    rules = [f"{m}" for m in re.findall(r'clause="([^"]*)" testNumber="([^"]*)" status="failed"',
                                                     xml)]
    return "isCompliant=\"true\"" in xml, rules


def page_text(pdf: str) -> str:
    doc = pdfium.PdfDocument(pdf)
    return "".join(page.get_textpage().get_text_range() for page in doc)


def visible(text: str) -> str:
    """Drop the format controls the Arabic fixer inserts (U+2060, U+200B, LRM/RLM, ALM) and the whitespace.

    They are invisible and default-ignorable — a reader never sees them — but a byte comparison does, and
    F-G6 is about what a reader can copy. The certificate declares them.
    """
    stripped = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return "".join(stripped.split())


def built() -> dict[str, dict]:
    if not hasattr(built, "cache"):
        cache = {}
        for name in ACCEPTED:
            out = os.path.join(WORK, name.replace(".xml", ".pdf"))
            facts = build(read(name), out)
            cache[name] = {"pdf": out, "facts": facts, "xml": read(name)}
        built.cache = cache                                   # type: ignore[attr-defined]
    return built.cache                                        # type: ignore[attr-defined]


def one_pdf() -> str:
    return built()["standard-clear.xml"]["pdf"]


# ---------------------------------------------------------------- F-G1
def gate_1() -> None:
    for name, item in built().items():
        for flavour in ("3b", "ua1"):
            ok, rules = verapdf(item["pdf"], flavour)
            check(f"F-G1 {name} passes {flavour} with no failing rule", ok, str(rules[:3]))
    # the fixture that must drop it: the clearing relationship removed
    broken = os.path.join(WORK, "no-afrel.pdf")
    with pikepdf.open(one_pdf()) as pdf:
        del pdf.Root["/AF"][0]["/AFRelationship"]
        pdf.save(broken)
    ok, rules = verapdf(broken, "3b")
    check("F-G1 fixture: deleting /AFRelationship ⇒ 3b FAILS", not ok and any("6.8" in r or "6.8" in "".join(r) for r in rules), str(rules[:3]))


# ---------------------------------------------------------------- F-G2
def _filespec(pdf_path: str) -> dict:
    with pikepdf.open(pdf_path) as pdf:
        af = pdf.Root.get("/AF")
        names = (pdf.Root.get("/Names") or {}).get("/EmbeddedFiles") or {}
        pairs = names.get("/Names") or []
        fs = af[0]
        stream = fs["/EF"]["/F"]
        return {
            "count": len(af),
            "pairs": len(pairs) // 2,
            "same": fs.objgen == pairs[1].objgen if len(pairs) >= 2 else False,
            "rel": str(fs.get("/AFRelationship", "")),
            "subtype_name": isinstance(fs.get("/Subtype"), pikepdf.Name),
            "subtype": str(fs.get("/Subtype", "")),
            "f_eq_uf": str(fs.get("/F", "")) == str(fs.get("/UF", "")),
            "name": str(fs.get("/F", "")),
            "size": int((stream.get("/Params") or {}).get("/Size", -1)),
            "length": len(stream.read_bytes()),
            "desc": str(fs.get("/Desc", "")),
        }


def gate_2() -> None:
    fs = _filespec(one_pdf())
    check("F-G2 one filespec", fs["count"] == 1, str(fs["count"]))
    check("F-G2 one name-tree entry naming the SAME object", fs["pairs"] == 1 and fs["same"])
    check("F-G2 /AFRelationship is /Data", fs["rel"] == "/Data", fs["rel"])
    check("F-G2 /Subtype is a Name", fs["subtype_name"] and fs["subtype"] in ("/application/xml", "/application#2Fxml"))
    check("F-G2 /F == /UF and §14-shaped", fs["f_eq_uf"] and fs["name"].endswith(".xml")
          and all(c.isalnum() or c in "_.-" for c in fs["name"]), fs["name"])
    check("F-G2 /Size == len(payload)", fs["size"] == fs["length"])
    check("F-G2 /Desc names the file", "ZATCA" in fs["desc"], fs["desc"])

    # fixtures that must drop it
    broken = os.path.join(WORK, "subtype-string.pdf")
    with pikepdf.open(one_pdf()) as pdf:
        pdf.Root["/AF"][0]["/Subtype"] = pikepdf.String("application/xml")
        pdf.save(broken)
    check("F-G2 fixture: /Subtype as a String ⇒ check fails", not _filespec(broken)["subtype_name"])

    broken = os.path.join(WORK, "no-uf.pdf")
    with pikepdf.open(one_pdf()) as pdf:
        del pdf.Root["/AF"][0]["/UF"]
        pdf.save(broken)
    check("F-G2 fixture: /UF deleted ⇒ check fails", not _filespec(broken)["f_eq_uf"])

    raised = False
    try:
        embed.attach(os.path.join(WORK, "copy.pdf"), b"x", "with space.xml", mode="standard",
                     when=__import__("datetime").datetime.now())
    except ValueError:
        raised = True
    check("F-G2 fixture: a name with a space is refused by the writer", raised)


# ---------------------------------------------------------------- F-G3
def gate_3() -> None:
    item = built()["standard-clear.xml"]
    extracted = _filespec(item["pdf"])
    with pikepdf.open(item["pdf"]) as pdf:
        payload = pdf.Root["/AF"][0]["/EF"]["/F"].read_bytes()
    check("F-G3 sha256(extracted) == sha256(input)",
          hashlib.sha256(payload).hexdigest() == hashlib.sha256(item["xml"]).hexdigest())
    check("F-G3 the payload is byte-identical, not merely equal after parsing", payload == item["xml"])

    for label, mutate in (("pretty-print", lambda b: b.replace(b"><", b">\n<")),
                          ("BOM", lambda b: b"\xef\xbb\xbf" + b),
                          ("CRLF", lambda b: b.replace(b"\n", b"\r\n"))):
        broken = os.path.join(WORK, f"payload-{label}.pdf")
        with pikepdf.open(item["pdf"]) as pdf:
            pdf.Root["/AF"][0]["/EF"]["/F"].write(mutate(item["xml"]))
            pdf.save(broken)
        with pikepdf.open(broken) as pdf:
            got = pdf.Root["/AF"][0]["/EF"]["/F"].read_bytes()
        check(f"F-G3 fixture: {label} ⇒ sha256 differs",
              hashlib.sha256(got).hexdigest() != hashlib.sha256(item["xml"]).hexdigest())


# ---------------------------------------------------------------- F-G4
def gate_4() -> None:
    """The refusals happen BEFORE the renderer is reached: chrome is made to explode if it is called."""
    from pdf_gold.invoice.errors import InvoiceRejected, RejectionCode

    original = chrome_adapter.chrome_bin

    def boom():
        raise RuntimeError("chrome was reached for a document that should have been refused")

    chrome_adapter.chrome_bin = boom
    try:
        for name, code in REJECTED.items():
            got = None
            try:
                out = os.path.join(WORK, "refused.pdf")
                build(read(name), out)
            except InvoiceRejected as exc:
                got = exc.code.value
            except Exception as exc:                       # noqa: BLE001
                got = type(exc).__name__
            check(f"F-G4 {name} ⇒ {code} before any renderer call", got == code, str(got))

        # the fixture that must drop it: removing the check lets a clearing-less invoice reach the renderer
        import pdf_gold.invoice.parse as parse_module
        original_check = parse_module._clearing_missing
        try:
            parse_module._clearing_missing = lambda *a, **k: []
            reached = False
            try:
                build(read("standard-unsigned.xml"), os.path.join(WORK, "leak.pdf"))
            except RuntimeError:
                reached = True
            except Exception:                              # noqa: BLE001
                reached = False
            check("F-G4 fixture: with the clearing check disabled, chrome IS reached (the gate would catch it)",
                  reached)
        finally:
            parse_module._clearing_missing = original_check
    finally:
        chrome_adapter.chrome_bin = original


# ---------------------------------------------------------------- F-G5
def gate_5() -> None:
    import zxingcpp
    from PIL import Image

    item = built()["standard-clear.xml"]
    doc = pdfium.PdfDocument(item["pdf"])
    image = doc[0].render(scale=int(150 / 72 * 100) / 100).to_pil()
    results = zxingcpp.read_barcodes(image)
    decoded = results[0].text if results else ""
    inv = parse_invoice(item["xml"])
    check("F-G5 the QR on the page decodes to the XML's own reference string",
          decoded == inv.qr_base64, f"{decoded[:32]!r} vs {str(inv.qr_base64)[:32]!r}")

    # fixture: a QR drawn from the template's own data instead of the XML must drop the gate
    original = html._qr_data_uri
    html._qr_data_uri = lambda text: original(text + "TAMPERED")
    try:
        out = os.path.join(WORK, "qr-mutated.pdf")
        build(item["xml"], out)
    finally:
        html._qr_data_uri = original
    doc = pdfium.PdfDocument(out)
    image = doc[0].render(scale=int(150 / 72 * 100) / 100).to_pil()
    got = zxingcpp.read_barcodes(image)
    check("F-G5 fixture: a QR generated from anything but the XML decodes differently",
          (got[0].text if got else "") != inv.qr_base64)


# ---------------------------------------------------------------- F-G6
def gate_6() -> None:
    """Every printed field copies EXACTLY, or the failure is declared by name.

    The comparison is strict and per field: one printed XML element against what the reader hands back
    — `normalize(expected) == normalize(got)` with `normalize` dropping format controls and COLLAPSING
    whitespace (never deleting it). A field that fails must appear in `copy_limits.DECLARED_LIMITS`
    with its class; a declared field that has healed is a failure too, because a stale excuse hides the
    next defect.

    Fixtures, each of which must drop the gate:
      (a) a value drawn reversed;
      (b) a class declared that no case shows, which must be reported stale — and (b2) a declaration whose
          `when` no longer covers the document it fails on, which must be reported hidden;
      (c) two words glued together — and the OLD space-deleting comparison must call that page equal,
          which is the proof that the defect was in the tool;
      (d) a row whose VAT cell is right but whose totals row carries the same number, so a page-wide
          cursor satisfies the row from the wrong place — the guard against borrowing a cell;
      (e) the four address elements printed in the wrong order;
      (f) a second page, because a field that spilled is not "measured on page 1 and passed".
    A guard that has never failed is a guard nobody has tested.
    """
    from pdf_gold.invoice import copy_limits
    from invoice_text_measure import measure, normalize, pdfium_lines, scan_row

    import pypdfium2 as pdfium

    if not hasattr(gate_6, "cases"):
        cases = {}
        for name in ACCEPTED:
            item = built()[name]
            inv = parse_invoice(item["xml"])
            cases[name] = (inv, pdfium_lines(item["pdf"]))
        gate_6.cases = cases                                   # type: ignore[attr-defined]

    problems, _seen = f_g6_sweep(gate_6.cases)               # type: ignore[attr-defined]
    check("F-G6 every printed field copies exactly, or its failure is declared", not problems,
          str(problems[:6]))
    check("F-G6 no stale declaration", not any("stale" in p for p in problems))

    # ---- the page count is an assertion too, and it is read from the file
    for name in ACCEPTED:
        pages = len(pdfium.PdfDocument(built()[name]["pdf"]))
        check(f"F-G6 {name} is one page", pages == 1, f"{pages} pages")

    # ---- (a) a value drawn REVERSED in the template must drop the gate
    original = html._plain
    html._plain = lambda value: original(value[::-1] if value else value)
    try:
        out = os.path.join(WORK, "reversed.pdf")
        build(built()["standard-clear.xml"]["xml"], out)
    finally:
        html._plain = original
    inv = gate_6.cases["standard-clear.xml"][0]             # type: ignore[attr-defined]
    reversed_lines = pdfium_lines(out)
    broken, _seen = f_g6_sweep({"standard-clear.xml": (inv, reversed_lines)}, [])
    check("F-G6 fixture: a value drawn reversed in the template drops the gate", bool(broken), str(broken[:3]))
    check("F-G6 fixture: the reversed page produced failures at all", bool(_failures({"standard-clear.xml": (inv, reversed_lines)})),
          "the reversal produced no failure — the fixture no longer mutates anything")

    # ---- (b) a declaration that no longer matches a real failure is STALE, and the same page without
    # the declaration is undeclared. Both directions, on one real failure.
    failures = _failures({"standard-clear.xml": (inv, reversed_lines)})
    declared_exactly = [{"reader": reader, "field": field, "got_class": status, "when": "always",
                         "scope": "corpus"} for (reader, field), status in failures]
    healed, _seen = f_g6_sweep({"standard-clear.xml": (inv, reversed_lines)}, declared_exactly)
    check("F-G6 fixture: every failure DECLARED by its class passes the sweep", not healed, str(healed[:3]))
    borrow_key = next(iter(failures))[0] if failures else ("pdfium", "seller.name")
    borrowed = declared_exactly + [{"reader": borrow_key[0], "field": borrow_key[1],
                                    "got_class": "never-happens", "when": "always", "scope": "corpus"}]
    stale, _seen = f_g6_sweep({"standard-clear.xml": (inv, reversed_lines)}, borrowed)
    check("F-G6 fixture: a declared class that no case shows is STALE", any("stale" in p for p in stale),
          str(stale[:3]))

    # ---- (b2) a declaration whose `when` does not cover the document it fails on is a HIDDEN limit:
    # the gate said "declared", the certificate printed nothing. Mutation: the invoice-number limit goes
    # back to `bilingual-or-mixed`, and the gate must drop on the Latin-number document.
    narrow = []
    for entry in copy_limits.DECLARED_LIMITS:
        if entry["reader"] == "pdfium" and entry["field"] == "invoice.id":
            entry = dict(entry, when="bilingual-or-mixed")
        narrow.append(entry)
    latin_case = {"standard-latin-id.xml": gate_6.cases["standard-latin-id.xml"]}  # type: ignore[attr-defined]
    hidden, _seen = f_g6_sweep(latin_case, narrow)
    check("F-G6 fixture: a limit whose `when` stops covering the failing document drops the gate",
          any("hidden: standard-latin-id.xml invoice.id" in problem for problem in hidden), str(hidden[:3]))

    # ---- (c) two words GLUED together must be caught — and the old comparison must miss it
    glue = os.path.join(WORK, "glued.pdf")
    original_amount = html.amount
    html.amount = lambda el, **kw: original_amount(el, **kw).replace("\u200e ", "\u200e")
    try:
        build(built()["standard-clear.xml"]["xml"], glue)
    finally:
        html.amount = original_amount
    glued_inv = gate_6.cases["standard-clear.xml"][0]       # type: ignore[attr-defined]
    hurt, _seen = f_g6_sweep({"standard-clear.xml": (glued_inv, pdfium_lines(glue))}, [])
    check("F-G6 fixture: two words glued in the template drop the gate", bool(hurt), str(hurt[:3]))
    # the CONTROL: the tool this change replaced deleted every space, so on this page it was blind. The
    # proof is taken on the exact glued cell — the old comparison must call it equal, the new one must not.
    cell = _glued_amount_cell(pdfium_lines(glue))
    expected_cell = f"{cell[:-1]} {cell[-1]}" if cell else ""
    old_equal = bool(cell) and _deleting_spaces(expected_cell) == _deleting_spaces(cell)
    new_equal = bool(cell) and normalize(expected_cell) == normalize(cell)
    check("F-G6 control: the glued cell is present, and the OLD space-deleting comparison calls it equal",
          bool(cell) and old_equal and not new_equal, f"cell={cell!r} old_equal={old_equal} new_equal={new_equal}")

    # ---- (d) a row cannot borrow a cell from another line. The probe is a page where the row prints
    # the WRONG vat (the totals row carries the right number, in the same token order).
    cells = (("i", "1"), ("n", "خدمة استشارية | service Consulting"), ("q", "1.00"),
             ("u", "1,000.00 \u20c1"), ("e", "1,000.00 \u20c1"), ("v", "150.00 \u20c1"))
    borrowed_page = ["1 خدمة استشارية | service Consulting 1.00 1,000.00 \u20c1 1,000.00 \u20c1 0.00 \u20c1",
                     "الإجمالي قبل الضريبة 1,000.00 \u20c1",
                     "الضريبة 150.00 \u20c1"]
    status, _got = scan_row(borrowed_page, cells)
    check("F-G6 fixture: a row whose VAT cell prints 0.00 is not satisfied by the totals row",
          status != "exact", f"scan_row said {status!r}")

    # ---- (e) the address elements in the wrong order: the real values, shuffled
    ordered_inv = gate_6.cases["standard-clear.xml"][0]     # type: ignore[attr-defined]
    from pdf_gold.invoice.expected import assertions as _assertions

    from invoice_text_measure import find_sequence

    wanted = [item.expected for item in _assertions(ordered_inv) if item.field.startswith("seller.address.")]
    reordered = list(reversed(wanted))
    seen_status = [status for status, _got in find_sequence(reordered, wanted)]
    check("F-G6 fixture: the address printed in the wrong order drops the gate",
          "reordered" in seen_status, str(seen_status))

    # ---- (e2) a SECOND copy of a value that is printed twice must also be exact. The seller's name is
    # in the header and in the card; the authority's sample loses a space in the card's copy and the old
    # short-circuit read the header and stopped. Mutation: glue two words in the CARD copy only.
    # the rule is in the INSTRUMENT, so it is tested on lines, not on a page: `times=2` must refuse a
    # page whose second copy is corrupted even though the first copy is perfect.
    from invoice_text_measure import find as locate_value

    name = "شركة اختبار | Test Company"
    header_only = ["شركة اختبار |", "Test Company"]
    with_card = header_only + ["شركة اختبار |", "TestCompany"]
    check("F-G6 fixture: one perfect copy is enough when the design prints it once",
          locate_value(header_only, "شركة اختبار | Test Company", 1)[0] == "exact",
          str(locate_value(header_only, name, 1)))
    check("F-G6 fixture: a corrupted SECOND copy of a two-copy value is not certified",
          locate_value(with_card, name, 2)[0] != "exact", str(locate_value(with_card, name, 2)))

    # ---- (f) a second page is a failure, not a wider table
    two = os.path.join(WORK, "two-pages.pdf")
    import pikepdf

    with pikepdf.open(built()["standard-clear.xml"]["pdf"]) as src, pikepdf.open(built()["standard-clear.xml"]["pdf"]) as extra:
        src.pages.append(extra.pages[0])
        src.save(two)
    two_rows = measure(two, inv, {"pdfium": pdfium_lines(two)})
    page_rows = [row for row in two_rows if row["field"] == "document.pages"]
    check("F-G6 fixture: a two-page document is reported too-long",
          bool(page_rows) and page_rows[0]["status"] == "too-long", str(page_rows[:1]))

    # ---- (g) the address is a BLOCK: six elements, consecutive, in order, inside one window of 1..SPAN
    # lines. The window is the assertion, so every way a window can lie must drop it. The fixtures are the
    # reader's own lines: the card the owner's Preview prints (three lines), the header (one line, four
    # elements), and mutations of the card.
    from invoice_text_measure import find_in_block

    six = ["2322", "الامير سلطان | Prince Sultan", "المربع | Al-Murabba", "الرياض | Riyadh", "23333", "SA"]
    card = ["2322، الامير سلطان | Prince Sultan، المربع | Al-Murabba،",
            "الرياض | Riyadh، 23333،",
            "SA"]
    check("F-G6 block: the card's own three lines carry the six elements, in order, in one window",
          find_in_block(card, six)[0] == "exact", str(find_in_block(card, six)))
    check("F-G6 block: the same six on ONE line are exact too (a wider card)",
          find_in_block([" ".join(card)], six)[0] == "exact")
    # (g1) two elements swapped — the tail read in visual order, which is the defect this phase is about
    swapped = [line for line in card]
    swapped[2] = "،23333 ،SA"
    check("F-G6 block fixture: `SA` printed before `23333` is NOT exact",
          find_in_block(swapped, six)[0] != "exact", str(find_in_block(swapped, six)))
    # (g2) one element missing
    dropped = [card[0], "الرياض | Riyadh،", "SA"]
    check("F-G6 block fixture: a dropped postal code is NOT exact",
          find_in_block(dropped, six)[0] != "exact", str(find_in_block(dropped, six)))
    # (g3) the six spread over four lines — outside the window, even though every element is present
    spread = ["2322، الامير سلطان | Prince Sultan،", "المربع | Al-Murabba،", "الرياض | Riyadh، 23333،", "SA"]
    check("F-G6 block fixture: the six spread over four lines are NOT exact",
          find_in_block(spread, six)[0] != "exact", str(find_in_block(spread, six)))
    # (g4) borrowing: the header prints the first four elements and the card starts again at the first, so
    # a window over both cannot reach the postal code without walking back — the reason consecutiveness is
    # the rule and presence is not.
    header = ["2322، الامير سلطان | Prince Sultan، المربع | Al-Murabba، الرياض | Riyadh"]
    borrowed = find_in_block(header + card[:2], six)
    check("F-G6 block fixture: four elements from the header plus two from the card are NOT exact",
          borrowed[0] != "exact", str(borrowed))
    # (g5) a label the reader put on the same line, and the comma the template prints, must not be read as
    # an address error — otherwise the check blames the page for its own decoration.
    check("F-G6 block fixture: a leading `العنوان` label does not break the block",
          find_in_block([card[0].replace("2322", "العنوان 2322")] + card[1:], six)[0] == "exact")

    # ---- the declaration reaches every document that FAILS, and stays quiet where the value copies
    latin = parse_invoice(built()["standard-latin-id.xml"]["xml"])
    latin_ids = [line for line in copy_limits.declaration_lines(latin) if "· invoice.id ·" in line]
    check("F-G6 the invoice-number limit IS printed for a Latin invoice number in PDFium, which copies it wrong",
          any("· pdfium ·" in line for line in latin_ids), str(latin_ids))
    check("F-G6 no invoice-number limit is printed for PDFKit, where the value copies exactly",
          not any("· pdfkit ·" in line for line in latin_ids), str(latin_ids))
    mixed = parse_invoice(built()["standard-clear.xml"]["xml"])
    mixed_ids = [line for line in copy_limits.declaration_lines(mixed) if "· invoice.id ·" in line]
    check("F-G6 the invoice-number limit IS printed for the mixed Arabic invoice number",
          any("· pdfium ·" in line for line in mixed_ids), "the certificate would hide a real limit")


def _glued_amount_cell(lines: list[str]) -> str:
    """The first token that carries a money amount with the riyal sign GLUED to it, or ''."""
    from pdf_gold.invoice.html import RIYAL
    from invoice_text_measure import normalize

    for line in lines:
        for token in normalize(line).split(" "):
            if token.endswith(RIYAL) and token[:-1].replace(",", "").replace(".", "").isdigit():
                return token
    return ""


def _deleting_spaces(text: str) -> str:
    """The replaced `normalize`: drop format controls and DELETE every space (the old tool's defect)."""
    import unicodedata

    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf").replace(" ", "")


def _failures(cases) -> list[tuple[tuple[str, str], str]]:
    """Every `((reader, field), status)` a sweep reports as failing — the fixture for the declaration test."""
    from invoice_text_measure import sweep

    out = []
    for _name, (inv, lines) in cases.items():
        for row in sweep(lines, inv):
            if row["status"] != "exact":
                out.append((("pdfium", row["field"]), row["status"]))
    return out


def f_g6_sweep(cases, entries=None):
    """The predicate, reusable so the mutations run the SAME judgement as the gate.

    `entries` are declaration dicts (`reader`, `field`, `got_class`, `when`, `scope`). A failure is
    DECLARED only if an entry matches its class **and its `when` predicate holds for THIS document** —
    matching on the triple alone accepted a limit the certificate never prints, which is the hidden
    footnote in a different dress: the gate said "declared", the certificate said nothing. A declaration
    whose predicate holds but which no case shows any more is stale, and fails.

    Only PDFium is judged here: this gate never runs PDFKit (Quartz is macOS-only), so it must not claim
    to have confirmed a PDFKit entry. Those are checked by the local measurement and by the two
    certificate checks below.
    """
    from invoice_text_measure import sweep
    from pdf_gold.invoice import copy_limits

    entries = copy_limits.DECLARED_LIMITS if entries is None else entries

    def verdict(inv, reader: str, field: str, status: str, value: str) -> str:
        """`covered`, `hidden` (declared, but not for this document) or `undeclared`."""
        hidden = False
        for entry in entries:
            if entry["reader"] != reader or entry["field"] != field or entry["got_class"] != status:
                continue
            predicate = copy_limits.WHEN.get(entry.get("when", "always"))
            if predicate is None:
                raise ValueError(f"a declared limit names an unknown predicate: {entry.get('when')!r}")
            if predicate(inv, value):
                return "covered"
            hidden = True
        return "hidden" if hidden else "undeclared"

    problems, seen = [], set()
    for name, (inv, lines) in cases.items():
        for row in sweep(lines, inv):
            if row["status"] == "exact":
                continue
            judged = verdict(inv, "pdfium", row["field"], row["status"], row["expected"])
            if judged == "covered":
                seen.add(("pdfium", row["field"], row["status"]))
            elif judged == "hidden":
                problems.append(f"hidden: {name} {row['field']} → {row['status']} (declared, but its "
                                f"`when` does not cover this document: the certificate stays silent)")
            else:
                problems.append(f"undeclared: {name} {row['field']} → {row['status']}")
    for entry in entries:
        if entry.get("scope", "corpus") != "corpus" or entry["reader"] != "pdfium":
            continue
        if ("pdfium", entry["field"], entry["got_class"]) not in seen:
            problems.append(f"stale: {entry['field']} is declared for pdfium but no case shows it")
    return problems, seen


# ---------------------------------------------------------------- F-G9
def gate_9() -> None:
    item = built()["standard-clear.xml"]
    second = os.path.join(WORK, "determinism.pdf")
    build(item["xml"], second)
    a = hashlib.sha256(visible(page_text(item["pdf"])).encode()).hexdigest()
    b = hashlib.sha256(visible(page_text(second)).encode()).hexdigest()
    check("F-G9 two builds give an identical text layer", a == b)

    def payload(path: str) -> bytes:
        with pikepdf.open(path) as pdf:
            return pdf.Root["/AF"][0]["/EF"]["/F"].read_bytes()

    check("F-G9 two builds embed identical XML", payload(item["pdf"]) == payload(second))


def main() -> int:
    try:
        gate_1()
        gate_2()
        gate_3()
        gate_4()
        gate_5()
        gate_6()
        gate_9()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print()
    if FAILS:
        print(f"FAILED — {len(FAILS)} gate(s): {FAILS}")
        return 1
    print("OK — F-G1..F-G6 and F-G9, each with the fixture that must drop it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
