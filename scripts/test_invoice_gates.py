"""The stage-B gates, each with the fixture that must DROP it.

A gate that cannot fail is a green on the wrong data — the lesson of round 1. So every gate here is run
twice: once on the honest build (must pass) and once on a deliberately broken copy (must fail), and the
script reports the pair. F-G1..F-G3, F-G5, F-G6, F-G9, F-G11 run wherever Chrome for Testing and veraPDF exist;
F-G10 is local-only and is a separate script by design.

    python3 scripts/test_invoice_gates.py
"""
from __future__ import annotations

import hashlib
import json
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
from pdf_gold.invoice import embed, html, spec  # noqa: E402
from pdf_gold.invoice.format import is_note  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402
from invoice_text_measure import EXPECTED_PAGES  # noqa: E402  (the DECLARED page counts)

EXPECTED_CERT_CHECKS = [
    'one filespec in /AF',
    'one entry in the EmbeddedFiles name tree',
    '/AF[0] is the object the name tree names',
    '/AFRelationship is /Data',
    '/Subtype is the Name application/xml',
    '/F equals /UF',
    'the embedded name is ASCII .xml',
    '/Params /Size equals the payload length',
    '/Params carries /ModDate',
    '/Desc names what the file is',
    'sha256(extracted) equals sha256(input)',
    'no signature field',
    'no /ByteRange',
    'XMP carries no fx: namespace',
    'XMP declares PDF/A-3B',
    'XMP declares PDF/UA-1',
    'the document is marked',
    'a structure tree is present',
    'no Type3 font',
    'every font is embedded',
]

CORPUS = os.path.join(PROJ, "conformance", "corpus", "invoices")
ACCEPTED = ["standard-clear.xml", "simplified.xml", "standard-doc-allowance.xml", "standard-rounding.xml",
            "standard-latin-id.xml", "standard-no-crn.xml",
            # F3a — the five notes: 381/383 in both modes, each carrying BT-25 and KSA-10, plus one
            # Latin-led credit note whose reason and item name start in Latin (the shape PDFKit swaps)
            "standard-credit-note.xml", "standard-debit-note.xml",
            "simplified-credit-note.xml", "simplified-debit-note.xml", "standard-credit-note-latin.xml",
            # F3b — the five multi-page documents. Their page counts are DECLARED in
            # `invoice_text_measure.EXPECTED_PAGES`; `gate_11` holds them to it.
            "standard-multipage.xml", "simplified-multipage.xml",
            "standard-credit-note-multipage.xml", "standard-wrapped-multipage.xml",
            "standard-multipage-60.xml",
            # F3c — 386 in both subtypes and self-billing as 388 + KSA-2 position 7 = 1.
            "standard-prepayment.xml", "simplified-prepayment.xml", "standard-self-billed.xml"]
#: The multi-page subset, by stem: the documents that must carry a repeated table header and a page
#: number, and whose last page alone owns the QR and the totals.
#: Derived from the DECLARED page counts, not from a filename substring: a fixture named "*multipage*"
#: that declared one page would have been treated as multi-page by the gate and single-page by the
#: measurer. One source — `EXPECTED_PAGES` — for "how many pages this document has".
MULTIPAGE = [name for name in ACCEPTED if EXPECTED_PAGES.get(name.removesuffix(".xml"), 1) > 1]
REJECTED = {"standard-unsigned.xml": "STANDARD_NOT_CLEARED",
            "simplified-unsigned.xml": "SIMPLIFIED_NOT_SIGNED",
            "xxe.xml": "XML_UNSAFE"}

FAILS: list[str] = []
PASSES: list[str] = []

#: How many checks the suite is expected to run. A gate that silently stops running takes its PASS with it,
#: and `len(PASSES)/len(PASSES)` would still read `N/N`; this number is the guard against that.
#: F3c: 254 + 6 (F-G1 veraPDF × two flavours × three new cases) + 3 (F-G6 declared page count × three)
#: + 3 (F-G1 XMP title: two new cases + the simplified 388 parity) + 1 (F-G1 title differentiation)
#: + 2 (the two title mutations) + 1 (the certificate reads identity from the XML) + 1 (simplified 386
#: XMP parity) = 271. Every increment is a named check in this file.
#: P3 hardening: + 3 — the closed facts contract (missing key · extra key · open dict). = 274.
#: Review round: + 3 — the contract is closed one level down too (a dict in place of AttachmentFacts,
#: an undeclared attachment key, and the certificate publishing exactly the five declared keys). = 277.
#: P-1 round 2: + 1 — a parser that lies about `type_code` must drop the identity check. = 278.
EXPECTED_CHECKS = 278
#: Per-family counts. The total alone cannot see a check that moved from one gate to another; these can.
EXPECTED_BY_FAMILY = {"F-G0 selftest": 7, "F-G6 block": 13, "F-G6 tail rule": 26, "F-G6 stream": 8}
#: The NAMES, sealed. Counts cannot see one check replaced by another of the same family, and
#: 254 - 7 - 13 - 26 - 8 = 200 of the checks are guarded by the total alone. `--seal` writes this file; every ordinary run compares against it,
#: so a rename, an addition and a swap all have to be said out loud in the diff.
NAMES_SEAL = os.path.join(PROJ, "docs", "invoice", "gate-names.json")
REL_SEAL = "docs/invoice/gate-names.json"


def seal_from_git():
    """The seal as COMMITTED, so deleting the working file is not a way to start over.

    `--seal` used to write a fresh seal whenever the file was absent ("0 compared"): the guard was one `rm`
    away from being switched off. The committed blobs are the record, so the comparison reads them.
    """
    try:
        out = subprocess.run(["git", "show", f"HEAD:{REL_SEAL}"], capture_output=True, text=True, cwd=PROJ)
    except OSError:
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    try:
        data = json.loads(out.stdout)
    except ValueError:
        return None
    if isinstance(data, dict) and "checks" in data and "test_sha256" in data:
        return data
    return None
#: The block checks that must DROP the block — the mutation controls. They are named here because the
#: published count used to be a subtraction (`13 - 5`), and a number nobody can print is a number nobody can
#: check. A renamed fixture stops matching and the count says so.
BLOCK_MUTATIONS = (
    "F-G6 block fixture: four elements from the header plus two from the card are NOT exact",
    "F-G6 block fixture: the same six elements without the card's label are NOT the block",
    "F-G6 block fixture: a heading that starts with the label is NOT the card's label",
    "F-G6 block fixture: the six spread over four lines are NOT exact",
    "F-G6 block fixture: the tail in visual order (`SA` before `23333`) is REORDERED",
    "F-G6 block fixture: `23333` inside a total `123333` is not a postal code",
    "F-G6 block fixture: a country printed `SAR` is not read as `SA`",
    "F-G6 block fixture: a dropped postal code is MISSING (the class is named, not just «not exact»)",
)
WORK = tempfile.mkdtemp(prefix="invoice-gates-")


def pdfkit_dump(pdf: str, lines, limit: int = 45) -> str:
    """The environment and the reader's literal lines — printed on FAILURE only.

    A gate that fails without showing what the reader actually returned costs a whole CI round-trip: the two
    PDFKit checks below failed on macos-15 and the log said `header at 13, label at 9` with no way to see the
    lines themselves. This is diagnosis, not a change of logic: `check()` prints `detail` only when it fails.
    """
    import platform
    try:
        from Foundation import NSProcessInfo
        version = str(NSProcessInfo.processInfo().operatingSystemVersionString())
    except Exception as exc:                                   # noqa: BLE001
        version = f"({exc})"
    try:
        # the SAME version string the conformance ratchet files floors under (`PDFKit 15.8.2`), so a CI log
        # can be compared with `conformance/ratchet.json` without translation
        from conformance.readers import pdfkit as _pdfkit_reader
        kit = _pdfkit_reader.version().replace("PDFKit ", "")
    except Exception as exc:                                   # noqa: BLE001
        kit = f"? ({str(exc)[:60]})"
    body = "\n".join(f"  {index:>3}| {line}" for index, line in enumerate(list(lines)[:limit]))
    more = f"\n  … {len(list(lines)) - limit} more line(s)" if len(list(lines)) > limit else ""
    return (f"\n  environment: {version} · PDFKit {kit} · {os.path.basename(pdf)}\n"
            f"  pdfkit_lines ({len(list(lines))} line(s)):\n{body}{more}")


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)
    else:
        PASSES.append(name)
    return ok


# -----------------------------------------------------------------------------------------------------------
# THE GUARDS, EXTRACTED SO THEY CAN BE ATTACKED
#
# Ten review rounds kept finding one defect class: a guard that cannot fail. A count compared with its own
# producer, a table compared with a different table, a seal compared with itself. Fixing one instance per
# round never ended, so the predicates live here — the checks below call them, and `gate_0` mutates their
# INPUTS and requires the answer to change. A guard whose answer does not move is a green on the wrong data,
# and now it prints as FAIL instead of waiting for a reviewer to notice.
# -----------------------------------------------------------------------------------------------------------

def readers_ok(rows: list[dict], expected=("pdfium", "pdfkit")) -> bool:
    """Both readers measured the same `(case, field)` cells — not just "some rows were counted".

    The old guard summed partitions of `rows` and compared the sum with `len(rows)`: true by construction.
    """
    if not rows:
        return False
    if {row["reader"] for row in rows} != set(expected):
        return False
    cells = {reader: frozenset((row["case"], row["field"]) for row in rows if row["reader"] == reader)
             for reader in expected}
    return len(set(cells.values())) == 1


def cert_composition_ok(applied: list[str], fixed_lines: list[str], declared: int) -> bool:
    """The certificate applies the FIXED lines first, then exactly `declared` measured ones.

    `len(applied) == 5 + declared` was a SUM: dropping a fixed line and adding a declaration kept it at 22.
    """
    return applied[:len(fixed_lines)] == list(fixed_lines) and len(applied) - len(fixed_lines) == declared


def seal_matches(sealed: dict, names: list[str], body: str) -> bool:
    """The committed seal names this file's checks AND this file's body."""
    return sorted(sealed.get("checks", [])) == sorted(names) and sealed.get("test_sha256") == body


def expected_pages(name: str) -> int:
    """The DECLARED page count for a corpus case, by stem (`standard-multipage.xml` → 2)."""
    return EXPECTED_PAGES.get(name.removesuffix(".xml"), 1)


def pages_ok(name: str, pages: int, table: dict | None = None) -> bool:
    """The page count the file carries against the count DECLARED for it.

    `table` is a parameter so the gate's fixture runs the SAME predicate with an emptied declaration:
    a check that cannot be made to fail is theatre, and comparing a number with itself is the most
    common way it becomes one.
    """
    declared = EXPECTED_PAGES if table is None else table
    return pages == declared.get(name.removesuffix(".xml"), 1)


def gate_0():
    """SELFTEST — the checks about the checks. Each guard must answer differently when its input changes."""
    import types

    from fix_text_layer import is_tail as _is_tail
    from fix_text_layer import stream_glyphs as _stream
    from fix_text_layer import tail_extents as _tail_extents

    # The row carries its label: `in_block` is "a strong RTL letter in this line or its neighbours", so a
    # rows of pure Latin would answer `[]` for the honest reason and make the selftest vacuous.
    def _rows(text, marks):
        body = ("\u200f" + text + "\u200f") if marks else text
        glyphs, x = [], 100.0
        for ch in "العنوان " + body:
            glyphs.append((ch, x, 10.0, 6.0))
            x += 6.0
        return [(700.0, glyphs, "العنوان " + body)]

    live = check("F-G0 selftest: tail_extents finds the tail when unmarked and nothing when marked",
                 len(_tail_extents(_rows("SA ،12345 ،Riyadh", False), 0)) == 1
                 and _tail_extents(_rows("SA ،12345 ،Riyadh", True), 0) == [],
                 f"unmarked {_tail_extents(_rows('SA ،12345 ،Riyadh', False), 0)}, "
                 f"marked {_tail_extents(_rows('SA ،12345 ،Riyadh', True), 0)}")
    live &= check("F-G0 selftest: is_tail needs two parts and an RTL block",
                  _is_tail(["SA", "12345"], True) and not _is_tail(["SA"], True)
                  and not _is_tail(["SA", "12345"], False))
    _two = [{"reader": r, "case": c, "field": f, "status": "exact"}
            for r in ("pdfium", "pdfkit") for c in ("a", "b") for f in ("x",)]
    _one = [row for row in _two if row["reader"] == "pdfium"]
    _short = [row for row in _two if row["case"] == "a"]
    live &= check("F-G0 selftest: readers_ok refuses a dropped reader (a truncated run is --expect's job)",
                  readers_ok(_two) and not readers_ok(_one) and not readers_ok([])
                  and readers_ok(_short))
    _fixed = ["one page: N=9", "no copy is dropped", "the xml rides along"]
    live &= check("F-G0 selftest: the certificate count catches a fixed line traded for a declaration",
                  cert_composition_ok(_fixed + ["d1"], _fixed, 1)
                  and cert_composition_ok(_fixed, _fixed, 0)
                  and not cert_composition_ok(_fixed[:-1] + ["d0", "d1"], _fixed, 2))
    _seal = {"checks": ["a", "b"], "test_sha256": "00"}
    live &= check("F-G0 selftest: the seal comparison catches a swapped name and a changed body",
                  seal_matches(_seal, ["b", "a"], "00")
                  and not seal_matches(_seal, ["a", "c"], "00")
                  and not seal_matches(_seal, ["a", "b"], "11"))
    _font = types.SimpleNamespace(map={0x41: "A"}, width={}, dw=1000, base=lambda c: "A", neww={0x41: 600})
    _fm = {"/F1": {"/Subtype": "/Type0"}}
    def _read(stream):
        try:
            return len(_stream(stream, _fm, lambda f: _font))
        except RuntimeError:
            return "refused"
    live &= check("F-G0 selftest: the stream reader reads a Chrome object and refuses one with no `Tm`",
                  _read(b"BT /F1 12 Tf 1 0 0 -1 50 700 Tm <0041> Tj ET") == 1
                  and _read(b"BT /F1 12 Tf <0041> Tj ET") == "refused")
    # The registry: every guard that carries a product claim must appear above. A new guard without a mutant
    # is the defect class itself, so it is printed by name instead of hoped for.
    unguarded = sorted(set(GUARDS) - set(SELFTESTED))
    check("F-G0 selftest: every guard has a mutant that moves it (no UNGUARDED)",
          not unguarded, f"UNGUARDED — {unguarded}")
    print(f"SELFTEST — {len(SELFTESTED)} guard(s) attacked, {len(unguarded)} unguarded")


GUARDS = ["tail_extents", "is_tail", "readers_ok", "cert_composition_ok", "seal_matches", "stream_glyphs"]
SELFTESTED = ["tail_extents", "is_tail", "readers_ok", "cert_composition_ok", "seal_matches", "stream_glyphs"]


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
    # ---- ONE inventory. `ACCEPTED` is what the gates BUILD; the directory is what the corpus HOLDS.
    # A fixture added to the directory and to EXPECTED but forgotten here used to be accepted by the
    # suite and never built by any gate — the unmeasured-document hole the corpus exists to close.
    _on_disk = {name for name in os.listdir(CORPUS) if name.endswith(".xml")}
    _declared = set(ACCEPTED) | set(REJECTED)
    check("F-G1 every XML in the corpus directory is declared by the gates",
          _on_disk == _declared,
          f"on disk only: {sorted(_on_disk - _declared)}; declared only: {sorted(_declared - _on_disk)}")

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

    # The metadata's title is the PAGE's title: `format.xmp_title` is the one construction, and these two
    # checks are what stops `spec.make` from growing a second one (a bound would silently leave an edited
    # title on the page and the old wording in the XMP). F3c adds the two type documents, because their
    # XMP title is exactly where a `388`-only construction would regress.
    from pdf_gold.invoice.format import DOCUMENT_TITLE, document_title, xmp_title

    def _dc_title(pdf_path: str) -> str:
        import pikepdf

        with pikepdf.open(pdf_path) as pdf:
            with pdf.open_metadata() as meta:
                return str(meta.get("dc:title", ""))

    for name in ("standard-clear.xml", "simplified.xml", "standard-credit-note.xml",
                 "standard-prepayment.xml", "simplified-prepayment.xml", "standard-self-billed.xml"):
        inv = parse_invoice(built()[name]["xml"])
        expected = xmp_title(inv)
        check(f"F-G1 XMP title is the declared title for {name}", _dc_title(built()[name]["pdf"]) == expected,
              repr(_dc_title(built()[name]["pdf"])))
    # And for a note the declared title must START WITH the map the page prints — the claim `format.py`
    # makes ("the template, the XMP, the assertion table and the gate all read this map"). An invoice keeps
    # `main`'s string on purpose (a 388's metadata does not move in F3a), so it is exempt BY KIND, not by
    # accident: `xmp_title` says so and this pair of checks is the difference between a documented
    # exception and a silent second source.
    _note_inv = parse_invoice(built()["standard-credit-note.xml"]["xml"])
    _note_xmp = built()["standard-credit-note.xml"]
    check("F-G1 a note's dc:title begins with the map's title, not a second wording",
          _dc_title(_note_xmp["pdf"]).startswith(DOCUMENT_TITLE[(_note_inv.kind, _note_inv.mode)]),
          repr(_dc_title(_note_xmp["pdf"])))

    # F3c — the new types must not fall back to the 388 title. The exact loop above would catch a wrong
    # string, but a construction that returned the generic title for BOTH type documents would have to
    # have it in its expectation too; this check names the differentiation itself: three types, three
    # strings, none of them the 388 title.
    _titles = {name: document_title(parse_invoice(built()[name]["xml"]))
               for name in ("standard-prepayment.xml", "simplified-prepayment.xml",
                            "standard-self-billed.xml")}
    _generic = {DOCUMENT_TITLE[("invoice", "standard")], DOCUMENT_TITLE[("invoice", "simplified")]}
    check("F-G1 the 386/self-billed titles are distinct from the 388 titles and from each other",
          len(set(_titles.values())) == 3 and not (set(_titles.values()) & _generic), str(_titles))

    # the fixture: move the title in the MAP and prove the two production readers follow it — `spec.make`
    # must build a different XMP title, and the file already built must now disagree with it. A mutation
    # that only restated the comparison would prove nothing about `spec`; this one calls it.
    _key = (_note_inv.kind, _note_inv.mode)
    _keep = DOCUMENT_TITLE[_key]
    DOCUMENT_TITLE[_key] = "عنوان مغيَّر"
    try:
        _moved = spec.make(_note_inv)
        check("F-G1 fixture: a title moved in the map moves `spec.make`'s XMP title, and the built file no longer matches",
              _moved.XMP_TITLE.startswith("عنوان مغيَّر")
              and f"عنوان مغيَّر {_note_inv.mode} {_note_inv.invoice_id}" == _moved.XMP_TITLE
              and _dc_title(_note_xmp["pdf"]) != _moved.XMP_TITLE,
              f"{_moved.XMP_TITLE!r} vs dc:title {_dc_title(_note_xmp['pdf'])!r}")
    finally:
        DOCUMENT_TITLE[_key] = _keep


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

    raised = ""
    copy = os.path.join(WORK, "copy.pdf")
    try:
        embed.attach(copy, b"x", "with space.xml", kind="invoice",
                     mode="standard", when=__import__("datetime").datetime.now())
    except ValueError as exc:
        raised = str(exc)
    check("F-G2 fixture: a name with a space is refused by the writer, and the reason is the name",
          "ASCII" in raised and "with space.xml" in raised, raised or "no error was raised")
    check("F-G2 fixture: the refused attach wrote no file", not os.path.exists(copy))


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
def _barcode_texts(pdf: str, page_index: int) -> list[str]:
    """Every barcode zxing decodes on ONE page, at 150 dpi — the only authority on what a scanner sees."""
    import zxingcpp

    doc = pdfium.PdfDocument(pdf)
    image = doc[page_index].render(scale=int(150 / 72 * 100) / 100).to_pil()
    return [result.text for result in zxingcpp.read_barcodes(image)]


def gate_5() -> None:
    """The QR is the XML's own string, it is on the LAST page, and it is on no earlier page.

    F3b moved the QR to the last page of a multi-page invoice (it sits with the totals). A gate that
    read page 0 would have certified a single-page document and never opened the page that owns the
    code — so the checks below read `doc[-1]` by name, and the absence check is the other half: a
    barcode repeated on an intermediate page is a second, unmeasured QR.
    """
    item = built()["standard-clear.xml"]
    inv = parse_invoice(item["xml"])
    decoded = _barcode_texts(item["pdf"], 0)
    check("F-G5 the QR on the page decodes to the XML's own reference string",
          bool(decoded) and decoded[0] == inv.qr_base64, f"{decoded[:1]} vs {str(inv.qr_base64)[:32]!r}")

    # The five codes must be DIFFERENT, or the per-document comparison below cannot fail: the corpus
    # used one literal for every fixture until this check existed (`qr_ref_for` names each document).
    _codes = {name: parse_invoice(built()[name]["xml"]).qr_base64 for name in MULTIPAGE}
    check("F-G5 the multi-page fixtures carry FIVE different QR strings",
          len({code for code in _codes.values() if code}) == len(MULTIPAGE),
          str({name: (code or "")[:12] for name, code in _codes.items()}))

    for name in MULTIPAGE:
        own = parse_invoice(built()[name]["xml"])
        doc = pdfium.PdfDocument(built()[name]["pdf"])
        pages = len(doc)
        last = _barcode_texts(built()[name]["pdf"], pages - 1)
        earlier = [text for index in range(pages - 1) for text in _barcode_texts(built()[name]["pdf"], index)]
        # `own`, not the invoice parsed above: every corpus fixture carries the same QR literal, so
        # comparing a document's code with ANOTHER document's string proves nothing. The check must
        # read this document's XML and compare with this document's model.
        check(f"F-G5 {name}: the QR is on the LAST page and decodes to the XML's string",
              bool(last) and last[0] == own.qr_base64, f"{last[:1]}")
        check(f"F-G5 {name}: no earlier page carries a decodable barcode",
              not earlier, str(earlier[:2]))

    # fixture: a QR drawn from the template's own data instead of the XML must drop the gate
    original = html._qr_data_uri
    html._qr_data_uri = lambda text: original(text + "TAMPERED")
    try:
        out = os.path.join(WORK, "qr-mutated.pdf")
        build(item["xml"], out)
    finally:
        html._qr_data_uri = original
    got = _barcode_texts(out, 0)
    check("F-G5 fixture: a QR generated from anything but the XML decodes differently",
          (got[0] if got else "") != inv.qr_base64)

    # fixture: the SAME code copied onto page 1 of a multi-page invoice must drop the absence check.
    # The mutation is a real page: `html.render` is wrapped so the QR image is injected after `<body>`,
    # and the file goes through the production build like any other.
    sample = "standard-wrapped-multipage.xml"
    sample_inv = parse_invoice(built()[sample]["xml"])
    original_render = html.render

    def with_early_qr(inv, display=None, **kwargs):
        markup = original_render(inv, display, **kwargs)
        if inv.qr_base64:
            image = html._qr_data_uri(inv.qr_base64)
            # 20 mm: the per-document payloads are longer than the old shared literal, so the code is
            # denser and 8 mm was below zxing's decode size at 150 dpi (measured — the fixture failed).
            markup = markup.replace("<body>", f'<body><img class="qr" style="height:20mm;width:20mm" '
                                               f'src="{image}" />', 1)
        return markup

    html.render = with_early_qr
    try:
        early = os.path.join(WORK, "qr-on-page-one.pdf")
        build(built()[sample]["xml"], early)
    finally:
        html.render = original_render
    doc = pdfium.PdfDocument(early)
    leaked = [text for index in range(len(doc) - 1) for text in _barcode_texts(early, index)]
    check("F-G5 fixture: a QR copied onto an earlier page of a multi-page invoice is DETECTED",
          bool(leaked) and sample_inv.qr_base64 in leaked, str(leaked[:1]))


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
    from invoice_text_measure import measure, normalize, pdfium_lines, scan_row, sweep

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

    # ---- the page count is an assertion too, and it is read from the file against a DECLARED number
    check("F-G6 the accepted set carries the five multi-page documents", len(MULTIPAGE) == 5, str(MULTIPAGE))
    for name in ACCEPTED:
        pages = len(pdfium.PdfDocument(built()[name]["pdf"]))
        check(f"F-G6 {name} prints its declared page count", pages_ok(name, pages),
              f"{pages} page(s), declared {expected_pages(name)}")
    # fixture: the same predicate with the declaration emptied must DROP on a multi-page document
    check("F-G6 fixture: a multi-page document declared as one page drops the page check",
          not pages_ok("standard-multipage.xml", 2, {}), "the predicate ignores its table")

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

    # ---- (e) the address elements in the wrong order: the real values, read from the model
    ordered_inv = gate_6.cases["standard-clear.xml"][0]     # type: ignore[attr-defined]
    from pdf_gold.invoice.expected import assertions as _assertions

    from invoice_text_measure import find_in_block

    wanted = [item.expected for item in _assertions(ordered_inv) if item.field.startswith("seller.address.")]
    rendered = "، ".join(wanted)                             # the six elements, in the model's own order
    check("F-G6 fixture: the address printed in the model's order is exact",
          find_in_block(["العنوان " + rendered], wanted)[0] == "exact",
          str(find_in_block(["العنوان " + rendered], wanted)))
    shuffled = wanted[:4] + [wanted[5], wanted[4]]           # the tail in VISUAL order: country، postal
    check("F-G6 fixture: the address with its tail read in visual order drops the gate",
          find_in_block(["، ".join(shuffled)], wanted)[0] != "exact", str(find_in_block(["، ".join(shuffled)], wanted)))
    # ... and the same line WITHOUT the card's label is not a card's block: the label is the identity, so a
    # page that prints the six elements under another heading is not this assertion's business.
    check("F-G6 block fixture: the same six elements without the card's label are NOT the block",
          find_in_block([rendered], wanted)[0] == "extra-text", str(find_in_block([rendered], wanted)))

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
    six = ["2322", "الامير سلطان | Prince Sultan", "المربع | Al-Murabba", "الرياض | Riyadh", "23333", "SA"]
    label = ["العنوان"]                                   # the card prints its address under this label
    card = ["2322، الامير سلطان | Prince Sultan، المربع | Al-Murabba،",
            "الرياض | Riyadh، 23333،",
            "SA"]
    check("F-G6 block: the card's own three lines carry the six elements, in order, in one window",
          find_in_block(label + card, six)[0] == "exact", str(find_in_block(label + card, six)))
    check("F-G6 block: the same six on ONE line are exact too (a wider card)",
          find_in_block([label[0] + " " + " ".join(card)], six)[0] == "exact")
    # (g1) the tail printed in VISUAL order — the defect this phase exists for: `SA ،23333` on the last
    # line, exactly what Chrome writes and what Preview copied until F2D. The two elements are swapped and
    # the class must be `reordered`, not "anything but exact": the gate has to NAME the defect.
    visual = label + [card[0], "الرياض | Riyadh", "SA ،23333"]
    check("F-G6 block fixture: the tail in visual order (`SA` before `23333`) is REORDERED",
          find_in_block(visual, six)[0] == "reordered", str(find_in_block(visual, six)))
    # (g2) one element missing
    dropped = label + [card[0], "الرياض | Riyadh،", "SA"]
    check("F-G6 block fixture: a dropped postal code is MISSING (the class is named, not just «not exact»)",
          find_in_block(dropped, six)[0] == "missing", str(find_in_block(dropped, six)))
    # (g3) the six spread over four lines — outside the window, even though every element is present. The
    # class is `mangled` because the docstring of that class is "letters changed, OR the block is
    # scattered": a block that no 1..3-line window carries is not the block the assertion is about.
    spread = label + ["2322، الامير سلطان | Prince Sultan،", "المربع | Al-Murabba،",
                      "الرياض | Riyadh، 23333،", "SA"]
    check("F-G6 block fixture: the six spread over four lines are NOT exact",
          find_in_block(spread, six)[0] == "mangled", str(find_in_block(spread, six)))
    # (g4) borrowing, in the shape a seat actually broke: THE FOUR ADDRESS ELEMENTS THE PAGE HEADER PRINTS
    # (building, street, district, city — `html.render` puts them under the logo, with no label) followed by
    # the card's last two. Both halves are real; only the block identity is missing, and the label the card
    # prints (`<dt>العنوان</dt>`) is what supplies it. The first version of this fixture used a title and a
    # tax number — a header that carries no address at all — so it proved nothing.
    header = ["، ".join(six[:4])]                          # what `html.render` prints under the logo
    borrowed = find_in_block(header + ["، ".join(six[4:])], six)
    check("F-G6 block fixture: four elements from the header plus two from the card are NOT exact",
          borrowed[0] != "exact", str(borrowed))
    # THE RESIDUAL, PINNED SO IT CANNOT GROW QUIETLY: put the card's own label on a line above and the same
    # The label must be the CELL, not a word inside a longer line: `العنوان الوطني …` is a section heading,
    # `العنوان | Address` and `العنوان:` are the same cell. Both directions pinned, because a label test that
    # accepts a prefix hands ANY window the card's identity.
    check("F-G6 block fixture: a heading that starts with the label is NOT the card's label",
          find_in_block(["العنوان الوطني " + card[0]] + card[1:], six)[0] == "extra-text",
          "the label matches a prefix")
    check("F-G6 block fixture: the bilingual label cell (`العنوان | Address`) IS the label",
          find_in_block(["العنوان | Address"] + card, six)[0] == "exact")
    check("F-G6 block fixture: the label with a colon (`العنوان:`) IS the label",
          find_in_block(["العنوان:"] + card, six)[0] == "exact")

    # window IS exact, because all six elements really are printed, four in the header and two in the card.
    # That is the honest limit of a text-level block check — it asserts a BLOCK, and a document whose card
    # prints only its label and its tail is a broken card that this assertion cannot see. The template in
    # this repository puts the header at the top of the page and the card in its column, so the two are
    # never adjacent; the limit is declared in `docs/invoice/README.md`, not hidden here.
    residual = find_in_block(label + header + ["، ".join(six[4:])], six)[0]
    from fix_text_layer import is_tail  # noqa: PLC0415  (the writer lives in scripts/)
    print(f"LIMIT — the block check's residual: label + header + tail is {residual!r} "
          f"(declared in docs/invoice/README.md item 10; a geometry-based block would close it)")
    # The block is the line AND its neighbours, so the rule has ONE condition for every length: a tail
    # without an RTL block is not a tail, whether it has two segments or three. Both directions pinned.
    check("F-G6 tail rule: a three-segment run in a LATIN paragraph is not a tail",
          is_tail(["Riyadh", "12345", "SA"], False) is False, "the block condition became length-dependent")
    check("F-G6 tail rule: the same three segments inside an RTL block ARE a tail",
          is_tail(["Riyadh", "12345", "SA"], True) is True)
    # (g5) a label the reader put on the same line, and the comma the template prints, must not be read as
    # an address error — otherwise the check blames the page for its own decoration.
    check("F-G6 block fixture: a leading `العنوان` label does not break the block",
          find_in_block([card[0].replace("2322", "العنوان 2322")] + card[1:], six)[0] == "exact")
    # (g6) the two classes that used to hide behind `reordered` when tokens were compared as substrings:
    # a country printed `SAR`, and a postal that only exists inside a total. Both must be refused, and
    # neither may come back as `reordered` — that is the class the address fields declare.
    printed_sar = [card[0], "الرياض | Riyadh، 23333،", "SAR"]
    check("F-G6 block fixture: a country printed `SAR` is not read as `SA`",
          find_in_block(printed_sar, six)[0] != "reordered", str(find_in_block(printed_sar, six)))
    totals_substring = [card[0], "الرياض | Riyadh،", "المجموع 123333 SAR"]
    check("F-G6 block fixture: `23333` inside a total `123333` is not a postal code",
          find_in_block(totals_substring, six)[0] != "reordered", str(find_in_block(totals_substring, six)))

    # ---- (t) the TAIL RULE itself, on glyph lists: the five ways it must stay quiet, and the one it must
    # fire on twice. These are the rule's own guards — before this block not one of them was tested, so
    # deleting `has_latin`, `STRONG_RTL` or the gap threshold went unnoticed.
    import fix_text_layer
    from fix_text_layer import is_tail, tail_extents

    def glyphs(text: str, start: float = 100.0, size: float = 12.8) -> list[tuple[str, float, float, float]]:
        out, x = [], start
        for ch in text:
            wide = 0.0 if ch == "\u200f" else 6.0
            out.append((ch, x, size, wide))
            x += wide
        return out

    # The rule reads a PAGE TABLE now, so the fixtures are rows: `[(y, glyphs, text)]`. `spans` returns the
    # TEXT of each site, because an index count is exactly the kind of assertion that passes by accident.
    def one_row(*runs, y=0.0):
        items = [glyph for run in runs for glyph in run]
        return [(y, items, "".join(glyph[0] for glyph in items))]

    def spans(rows):
        items = rows[0][1]
        return ["".join(glyph[0] for glyph in items[first:last + 1])
                for first, last in tail_extents(rows, 0)]

    label = glyphs("العنوان ", start=100.0)
    tail = glyphs("SA ،12345 ،Riyadh", start=100.0 + 6.0 * len(label))
    check("F-G6 tail rule: a three-segment tail inside an RTL row is one site",
          spans(one_row(label, tail)) == ["SA ،12345 ،Riyadh"], str(spans(one_row(label, tail))))
    check("F-G6 tail rule: the same three segments in a LATIN row are NOT a tail",
          spans(one_row(tail)) == [], str(spans(one_row(tail))))
    check("F-G6 tail rule: a bare list of digits is NOT a tail",
          spans(one_row(label, glyphs("١٢٣ ،٤٥٦ ،٧٨٩", start=100.0 + 6.0 * len(label)))) == [])
    # A strong RTL letter ENDS the run instead of joining it: the mark belongs on the LTR remainder, not on
    # the Arabic word in front of it. The span is asserted as TEXT, so an off-by-one in the indices shows.
    check("F-G6 tail rule: a strong RTL letter CUTS the run — the mark lands on the tail only",
          spans(one_row(glyphs("الرياض ،12345 ،SA"))) == ["12345 ،SA"],
          str(spans(one_row(glyphs("الرياض ،12345 ،SA")))))
    two_cards = one_row(label,
                        glyphs("SA ،12345 ،Riyadh", start=100.0 + 6.0 * len(label)),
                        glyphs("SA ،54321 ،Jeddah", start=400.0))
    check("F-G6 tail rule: two cards on one baseline are two sites, not one",
          len(spans(two_cards)) == 2, str(spans(two_cards)))
    marked = one_row(label,
                     [("\u200f", 100.0 + 6.0 * len(label) - 6.0, 12.8, 0.0)],
                     tail,
                     [("\u200f", tail[-1][1] + 6.0, 12.8, 0.0)])
    check("F-G6 tail rule: a tail that already carries its marks is left alone (the writer is idempotent)",
          spans(marked) == [], str(spans(marked)))
    wrapped = glyphs("SA ،12222", start=100.0 + 6.0 * len(label))
    check("F-G6 tail rule: a two-segment tail inside an RTL row is a site (the buyer card wraps)",
          spans(one_row(label, wrapped)) == ["SA ،12222"], str(spans(one_row(label, wrapped))))
    check("F-G6 tail rule: the same two segments in a LATIN row are NOT a tail",
          spans(one_row(wrapped)) == [])
    # A mark the writer planted must not be its own evidence: RLM is class R and ALM is class AL, so a
    # row made only of the marks the first pass wrote made `in_block` true on the second pass — the
    # idempotency guard would then fail exactly on the lines it had just fixed.
    check("F-G6 tail rule: the marks alone are NOT an RTL block (a second pass sees its own work)",
          spans(one_row([("\u200f", 100.0, 12.8, 0.0)] + wrapped)) == []
          and spans(one_row([("\u061c", 100.0, 12.8, 0.0)] + wrapped)) == [])

    # ... and the block is found by its EDGE, not by row order: the two party cards interleave, so the
    # buyer's own line can be four rows below its tail while the rows in between belong to the seller.
    # `glyphs()` advances 6 pt per character, so the buyer's line starts where its RIGHT edge lands at 202.
    buyer_text = "1111، صلاح الدين | Salah Al-Din"
    rows = [(0.0, glyphs("SA ،12222", start=148.0), "SA ،12222"),
            (0.0, glyphs("Prince Sultan | سلطان الأمير", start=400.0), "seller"),
            (0.0, glyphs("العنوان", start=660.0), "label"),
            (0.0, glyphs(buyer_text, start=202.0 - 6.0 * len(buyer_text)), "buyer")]
    above, below = fix_text_layer.block_neighbours(rows, 0)
    check("F-G6 tail rule: the block is the line FLUSH with the tail, not the row above it",
          below == "buyer" and above == "", f"above={above!r} below={below!r}")
    tail_only = rows[:1]
    for offset, wanted in ((1.4, True), (1.6, False)):
        moved = glyphs(buyer_text, start=202.0 + offset - 6.0 * len(buyer_text))
        got = fix_text_layer.block_neighbours(tail_only + [(0.0, moved, "near")], 0)[1]
        check(f"F-G6 tail rule: a line {offset} pt off the edge is {'a' if wanted else 'NOT a'} neighbour",
              (got == "near") is wanted, f"got={got!r}")
    # Both ends of the real measurement AND the constant itself: the buyer's wrapped line is 2.90x the tail
    # and IS the block, the totals row is 9.14x and is NOT, and the threshold sits at 4.00 — 3.99 in, 4.01
    # Both ends of the real measurement AND the constant itself: the buyer's wrapped line is 2.90x the
    # tail's 60.57 pt and IS the block; the totals row is 9.14x and is NOT; the threshold sits at 4.00 —
    # 3.99 in, 4.01 out. Pinning only points far from the threshold would let it drift unobserved.
    def sized(count: int, width: float, right: float = 208.93):
        step = width / count
        return [("x", right - width + index * step, 12.8, step) for index in range(count)]

    tail_row = (0.0, sized(9, 60.57), "tail")
    for ratio, wanted in ((2.90, True), (3.99, True), (4.01, False), (9.14, False)):
        row = (0.0, sized(48, 60.57 * ratio), "row")
        got = fix_text_layer.block_neighbours([tail_row, row], 0)[1]
        check(f"F-G6 tail rule: a row {ratio}x the tail's width is {'a' if wanted else 'NOT a'} neighbour",
              (got == "row") is wanted, f"ratio {ratio} -> {got!r}")

    # `reach` is a constant like the others: the buyer's own line is 4 rows below its tail on
    # `Standard_Invoice`, so 4 must be found and 7 — past the window — must not. Without this, changing
    # `reach` to 20 would break nothing.
    def table_with_flush_at(distance: int):
        # the tail is `SA 12222` ending at 208.93 — the right margin the buyer's row is flush with
        text = "SA 12222"
        tail_items = [(ch, 208.93 - 6.0 * len(text) + 6.0 * i, 12.8, 6.0) for i, ch in enumerate(text)]
        table = [(0.0, tail_items, text)]
        for step in range(1, distance):
            table.append((float(step), [("x", 400.0 + 6.0 * i, 12.8, 6.0) for i in range(6)], "filler"))
        # flush RIGHT: the buyer's row ends where the tail ends, which is what "flush" means in an RTL card
        table.append((float(distance), [("العنوان", 208.93 - 42.0 + 6.0 * i, 12.8, 6.0) for i in range(7)],
                      "buyer"))
        return table

    check("F-G6 tail rule: a flush row 4 rows away is the block (the cards interleave)",
          fix_text_layer.block_neighbours(table_with_flush_at(4), 0)[1] == "buyer")
    check("F-G6 tail rule: a flush row 7 rows away is past `reach` and is NOT the block",
          fix_text_layer.block_neighbours(table_with_flush_at(7), 0)[1] == "")

    # ---- (h) the label contract: the identity the measurement imports must be the one the template PRINTS.
    # Without this, a rename in `html._party` would turn ninety address cells into `missing` while every
    # fixture kept passing — the failure would look like a product defect, not a measurement one.
    from invoice_text_measure import BLOCK_LABELS, SPAN, pdfkit_lines

    clear_xml = built()["standard-clear.xml"]["xml"]
    clear_pdf = built()["standard-clear.xml"]["pdf"]
    clear_inv = parse_invoice(clear_xml)
    check("F-G6 the label the measurement imports is the template's own constant",
          BLOCK_LABELS == (html.ADDRESS_LABEL,), str(BLOCK_LABELS))
    check("F-G6 the template prints that label before the address",
          f">{html.ADDRESS_LABEL}<" in html.render(clear_inv), "the label moved in the template")
    kit = pdfkit_lines(clear_pdf)
    building = clear_inv.seller.building_number
    header_at = next((i for i, line in enumerate(kit) if building in line and html.ADDRESS_LABEL not in line), -1)
    label_at = next((i for i, line in enumerate(kit) if html.ADDRESS_LABEL in line), -1)
    # ABSOLUTE distance, not `label after header`: PDFKit 15.8.2 emits the buyer's label (9) BEFORE the
    # seller's summary line (13) while 27.2.1 emits it after (30 vs 1), so an order-dependent comparison
    # failed on macos-15 for a page whose label was exactly where the template puts it. Measured on the two
    # readers: |30 - 1| = 29 here, |9 - 13| = 4 on macOS 15 — both above SPAN = 3.
    # The FIRST occurrence pair is the one this check has always compared; taking the minimum over ALL pairs
    # would be wrong, because the seller's card legitimately prints its label at 30 and its own address line
    # at 31 — a distance of 1 that is the layout working, not the label drifting into the address.
    _span_ok = header_at >= 0 and label_at >= 0 and abs(label_at - header_at) > SPAN
    if not _span_ok:
        print(pdfkit_dump(clear_pdf, kit))
    check("F-G6 on the built page the header is further than SPAN lines from the card's label",
          _span_ok, f"header at {header_at}, label at {label_at}")

    # ---- the writer's 12-field shape, and the two guards around it
    # Every fixture above builds `(char, x, size, advance)`. That is the shape of the TESTS, not of the page:
    # production rows carry twelve fields, and until this check the branch that runs on every real document
    # had no test at all — swapping fields 9 and 10 would have passed the whole package.
    from types import SimpleNamespace
    state = SimpleNamespace(neww={c: 600 for c in range(0x10000)}, width={}, dw=1000)
    # The row must carry a strong RTL letter, or BOTH shapes return `[]` and `[] == []` passes without
    # testing anything — which is exactly what the first version of this check did.
    rtl_prefix = "العنوان "
    real, view, x = [], [], 100.0
    total = len(rtl_prefix + "SA ،12222 ،Riyadh")
    for index, ch in enumerate(rtl_prefix + "SA ،12222 ،Riyadh"):
        # field 1 is the legacy ORDER key (`ox + px`, mixed units) and field 10 is the position in points;
        # they are deliberately far apart here, or a regression to `item[1]` would pass unnoticed.
        real.append((0.0, x * 10.0 + 3.0, ch, state, 0, index, total, 0, "/F1", 10.0, x, ord(ch)))
        view.append((ch, x, 10.0, 6.0))
        x += 6.0
    got_real = ["".join(item[2] for item in real[a:b + 1])
                for a, b in tail_extents([(0.0, real, "".join(i[2] for i in real))], 0)]
    got_view = ["".join(item[0] for item in view[a:b + 1])
                for a, b in tail_extents([(0.0, view, "".join(i[0] for i in view))], 0)]
    check("F-G6 tail rule: the 12-field page row and its 4-field view give the SAME site",
          got_real == got_view == ["SA ،12222 ،Riyadh"], f"12-field {got_real} · 4-field {got_view}")
    check("F-G6 tail rule: `_view` reads 2, 10, 9 and the width table, and says so",
          fix_text_layer._view(real[0]) == ("ا", 100.0, 10.0, 6.0), str(fix_text_layer._view(real[0])))
    try:
        fix_text_layer._view(("a", 1.0, 2.0, 3.0, 4.0))
        refused = False
    except ValueError as error:
        refused = "fields" in str(error)
    check("F-G6 tail rule: a glyph of any other length is refused BY NAME, not by an IndexError deeper in",
          refused)

    # ---- the reader the writer's own table comes from, exercised on a real page. No gate touched
    # `page_rows` before: the rule's table was only ever built by hand-made rows, while production builds it
    # from a PDF. This opens the built document and asks the writer's reader for the tail it must find.
    import pikepdf as _pikepdf
    from fix_text_layer import FontState as _FontState
    from fix_text_layer import page_rows as _page_rows
    with _pikepdf.open(built()["standard-clear.xml"]["pdf"]) as _pdf:
        _states = {}

        def _state_of(F):
            # get-then-insert: `setdefault(k, _FontState(F))` builds a whole FontState on every call
            # and keeps only the first — the same defect `fix_text_layer.process` had (1,709 discarded
            # constructions on the one-page invoice). This reader kept a second copy of it.
            st = _states.get(F.objgen)
            if st is None:
                st = _states[F.objgen] = _FontState(F)
            return st

        _rows = _page_rows(_pdf.pages[0], _state_of)
    _texts = [row[2] for row in _rows]
    check("F-G6 tail rule: the writer's own reader reads a BUILT page and sees the tail's row",
          any("SA" in text and "12345" in text and "Riyadh" in text for text in _texts),
          f"{len(_rows)} row(s), none carrying the tail")
    # The document was built BY the writer, so its tail already carries the marks: the rule must find nothing
    # left to mark. That is the idempotency claim measured on a real page instead of on a fixture row.
    _found = ["".join(item[2] for item in _rows[index][1][a:b + 1])
              for index in range(len(_rows)) for a, b in tail_extents(_rows, index)]
    check("F-G6 tail rule: on the writer's own output the rule finds nothing left to mark",
          _found == [], str(_found))
    # ... and the positive control on the SAME production row: take the marks away and the rule must see the
    # tail again. Without this, a rule that stopped seeing production rows entirely would also print `[]`.
    # The row's TEXT must be rebuilt from the filtered glyphs: keeping the original string left the marks in
    # field 3, and `block_neighbours` reads that field — so the fixture's neighbours would testify to marks
    # that are not in their own glyphs.
    _stripped = []
    for y, items, _text in _rows:
        kept = [glyph for glyph in items if glyph[2] not in ("\u200f", "\u200e", "\u061c")]
        _stripped.append((y, kept, "".join(glyph[2] for glyph in kept)))
    _again = ["".join(item[2] for item in _stripped[index][1][a:b + 1])
              for index in range(len(_stripped)) for a, b in tail_extents(_stripped, index)]
    # TWO tails share this baseline (the seller's card and the buyer's), separated by the 20-em gap the
    # threshold was measured on — so the exact list is the assertion, not just "something was found".
    check("F-G6 tail rule: strip the marks from that same row and the rule finds BOTH tails again",
          _again == ["SA ،54321 ،Jeddah", "SA ،12345 ،Riyadh"], str(_again))

    # ---- the reader that certifies the writer has its own fixtures. These six streams lived only in a
    # reviewer's scratch file: a regression in `stream_glyphs` (a matrix it skips, a `BT` that inherits the
    # previous origin) would have passed every check in this file while the writer's table quietly moved.
    from fix_text_layer import stream_glyphs as _sg
    from types import SimpleNamespace as _NS
    _font = _NS(map={0x41: "A", 0x42: "B"}, width={}, dw=1000, base=lambda c: "A",
                neww={0x41: 600, 0x42: 600})
    _fm = {"/F1": {"/Subtype": "/Type0"}}
    def _reads(stream):
        return _sg(stream, _fm, lambda f: _font)
    check("F-G6 stream: a Chrome text object is read at its own matrix origin",
          [(g[2], round(g[10], 1)) for g in _reads(b"BT /F1 12 Tf 1 0 0 -1 50 700 Tm <0041> Tj ET")]
          == [("A", 50.0)])
    check("F-G6 stream: `1 0 0 -1.0` is the same matrix as `1 0 0 -1` and is read",
          len(_reads(b"BT /F1 12 Tf 1 0 0 -1.0 50 700 Tm <0041> Tj ET")) == 1)
    for _name, _stream in [
        ("a show with no `Tm` of its own", b"BT /F1 12 Tf <0041> Tj ET"),
        ("a show with no `Tf` before it", b"BT 1 0 0 -1 50 700 Tm <0041> Tj ET"),
        ("a second `BT` that inherits no origin", b"BT /F1 12 Tf 1 0 0 -1 50 700 Tm <0041> Tj ET BT <0042> Tj ET"),
        ("a rotated matrix", b"BT /F1 12 Tf 0 1 -1 0 300 400 Tm <0041> Tj ET"),
        ("a second `Tm` after Chrome's", b"BT /F1 12 Tf 1 0 0 -1 50 700 Tm 0 1 -1 0 300 400 Tm <0041> Tj ET"),
        ("a `cm` inside the text object", b"BT /F1 12 Tf 1 0 0 -1 50 700 Tm 1 0 0 1 5 5 cm <0041> Tj ET"),
    ]:
        try:
            _reads(_stream); _got = "read"
        except RuntimeError as _exc:
            _got = str(_exc)
        check(f"F-G6 stream: {_name} is refused by name", _got != "read", _got)

    # ---- the certificate's prose, read from the DOCUMENT rather than rebuilt here. `.replace` cannot fail:
    # if the placeholder is lost, the certificate prints a literal brace and every count stays green. An
    # earlier version of this check regenerated the lines from the same constant, so it could not see that.
    from pdf_gold.invoice import certificate, copy_limits
    sample = built()["standard-clear.xml"]
    c_report = certificate.inspect_pdf(sample["pdf"], sample["xml"], sample["facts"])
    applied = c_report["limitations_applied"]
    check("F-G6 the certificate's applied lines carry no leftover `{placeholder}`",
          all("{" not in line and "}" not in line for line in applied),
          str([line for line in applied if "{" in line]))
    # FIRST line, not "some line": the page count lives in the opener, and `any()` also accepted any later
    # line that carried a number — the check must prove the certificate says it where it matters.
    _pages = len(pdfium.PdfDocument(sample["pdf"]))
    check("F-G6 the certificate's FIRST line carries the FILE's page count as `pages: <n>`",
          applied[0].startswith(f"pages: {_pages} measured from the file")
          and c_report["pages"] == _pages,
          applied[0] if applied else "(no lines)")
    # COMPOSITION, not a sum: the fixed lines must be applied verbatim and in place, and exactly 17 must
    # follow. `len(applied) == 22` alone let a fixed line be traded for a declaration, and deriving 17 from
    # `declaration_lines` let a declaration that stopped printing shrink both sides of the comparison.
    _fixed = [line.replace("{pages}", str(_pages)) for line in certificate.FIXED_LIMITATION_LINES]
    check("F-G6 the certificate applies the 6 fixed lines verbatim, then exactly 17 declarations",
          cert_composition_ok(applied, _fixed, 17),
          f"{len(applied)} line(s); fixed prefix ok={applied[:len(_fixed)] == _fixed}; "
          f"declared={len(applied) - len(_fixed)}")
    check("F-G6 the first declaration begins right after the fixed lines",
          len(applied) > len(_fixed) and applied[len(_fixed)].startswith("text copy · "),
          applied[len(_fixed)] if len(applied) > len(_fixed) else "(no declaration)")

    # A MULTI-PAGE document's certificate must state ITS page count, read from ITS file — the sentence a
    # note used to get wrong when `_max_lines()` returned the invoice's number for every kind.
    _multi = built()["standard-multipage.xml"]
    _m_pages = len(pdfium.PdfDocument(_multi["pdf"]))
    _m_report = certificate.inspect_pdf(_multi["pdf"], _multi["xml"], _multi["facts"])
    check("F-G6 a multi-page certificate states its measured pages, and they are the file's",
          _m_pages == 2 and _m_report["pages"] == _m_pages
          and _m_report["limitations_applied"][0].startswith(f"pages: {_m_pages} measured from the file"),
          f"{_m_report['pages']} in the report, {_m_pages} in the file")

    # the fixture: put an UNKNOWN placeholder in the opener and prove the same production call prints it
    # literally, so both checks above — no leftover brace, and the opener's number — must drop.
    _keep_lines = certificate.FIXED_LIMITATION_LINES
    certificate.FIXED_LIMITATION_LINES = ("pages: {max_lines} measured from the file",) + _keep_lines[1:]
    try:
        _literal = certificate.inspect_pdf(_multi["pdf"], _multi["xml"], _multi["facts"])[
            "limitations_applied"][0]
    finally:
        certificate.FIXED_LIMITATION_LINES = _keep_lines
    check("F-G6 fixture: an unfilled placeholder in the certificate's opener is visible to the check",
          "{" in _literal and not _literal.startswith(f"pages: {_m_pages} measured from the file"), _literal)
    # The certificate's own twenty checks, by name and order: `all_checks_pass` is `all(c["ok"])` over this
    # list, so deleting a check leaves the verdict true and the gate green. The list IS the coverage.
    check("F-G6 the certificate runs all 20 of its checks, in order",
          [c["check"] for c in c_report.get("checks", [])] == EXPECTED_CERT_CHECKS,
          f"{len(c_report.get('checks', []))} check(s)")
    check("F-G6 the certificate's own verdict is `all_checks_pass`", c_report.get("all_checks_pass") is True)

    # ---- the bilingual cell is defined by `BILINGUAL_SUFFIX`, not by a literal next to it
    from scripts import invoice_text_measure as measure
    six = ["2322", "الامير سلطان | Prince Sultan", "المربع | Al-Murabba", "الرياض | Riyadh", "23333", "SA"]
    body = "2322، الامير سلطان | Prince Sultan، المربع | Al-Murabba،"
    tail = "الرياض | Riyadh، 23333،"
    measure.BILINGUAL_SUFFIX.add("zzz")
    try:
        widened = measure.find_in_block(["العنوان | zzz", body, tail, "SA"], six)[0]
    finally:
        measure.BILINGUAL_SUFFIX.discard("zzz")
    check("F-G6 the bilingual label cell is read from BILINGUAL_SUFFIX (widening it widens the match)",
          widened == "exact", f"got {widened}")

    # ---- (b3) the line-row declaration is judged on the ROW ITSELF, not on "the document has one
    # bilingual row somewhere": a clean Arabic row on page 2 must not inherit a page-1 row's excuse.
    import types as _types

    stub = _types.SimpleNamespace(lines=[
        _types.SimpleNamespace(index=1, name="خدمة استشارية | Consulting service"),
        _types.SimpleNamespace(index=2, name="خدمة داخلية"),
    ])
    covered_row = g6_verdict(stub, "pdfium", "line1.row", "missing", "1 خدمة استشارية", copy_limits.DECLARED_LIMITS)
    refused_row = g6_verdict(stub, "pdfium", "line2.row", "missing", "2 خدمة داخلية", copy_limits.DECLARED_LIMITS)
    check("F-G6 fixture: a bilingual line row is COVERED by the line pattern",
          covered_row == "covered", covered_row)
    check("F-G6 fixture: a clean Arabic line row is NOT excused by another row's declaration",
          refused_row in ("hidden", "undeclared"), refused_row)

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

    # ---- a PATTERN group that carries two measured classes must not print them as one value. PDFium's
    # line rows fail as `missing` when the row is one line and `mangled` when it wraps; the certificate
    # declares the class SET, and the count it prints is the rows of THAT document, not a corpus-wide union.
    # Measured on a document whose rows ARE bilingual — `standard-clear` is Arabic-only, so its
    # certificate rightly prints no line-row limit at all.
    _rows_doc = parse_invoice(built()["standard-multipage-60.xml"]["xml"])
    _row_lines = [line for line in copy_limits.declaration_lines(_rows_doc)
                  if "· pdfium · line*.row ·" in line]
    check("F-G6 the line-row limit declares the measured CLASS SET, not a per-row verdict",
          len(_row_lines) == 1 and "declared classes mangled|missing" in _row_lines[0], str(_row_lines))
    _bilingual = sum(1 for line in _rows_doc.lines if line.name and len(copy_limits.halves(line.name)) == 2)
    check("F-G6 the line-row limit counts THIS document's rows, not the corpus's",
          bool(_row_lines) and f"· {_bilingual} row(s) ·" in _row_lines[0],
          f"{_row_lines[:1]} vs {_bilingual} bilingual row(s)")

    # ---- an assertion that names a row the model does not have is a BROKEN CALL, not a document
    # defect: it must raise and name the field, never report `undeclared` (which would blame the file).
    _broken = ""
    try:
        g6_verdict(mixed, "pdfium", "line99.row", "missing", "x", copy_limits.DECLARED_LIMITS)
    except ValueError as exc:
        _broken = str(exc)
    check("F-G6 fixture: an assertion naming a missing row RAISES instead of declaring it undeclared",
          "line99.row" in _broken, _broken or "no error was raised")

    # ---- (t2) the shape of the writer's output: text objects balanced, and every `Tj` sets its own font.
    # This is why the `Tm` mark is safe — it emits `Tf … Tm … Tj` as ONE instruction and lands immediately
    # before its block's `ET`, so nothing in the object can inherit the matrix it sets. A show that inherited
    # a matrix from an earlier object would move the text it draws (Qwen's objection to `Tm`, and the reason
    # the invariant is tested rather than argued). Read from the PARSED stream: `postprocess` re-serializes
    # the page content, so a byte search for `Tm <` would miss every mark (measured — that mistake is here).
    for name in ("standard-clear", "standard-rounding"):
        with pikepdf.open(built()[name + ".xml"]["pdf"]) as pdf:
            instrs = list(pikepdf.parse_content_stream(pdf.pages[0]))
        ops = [str(ins.operator) for ins in instrs]
        check(f"F-G6 {name}: the text objects are balanced (BT == ET)",
              ops.count("BT") == ops.count("ET"), f"{ops.count('BT')} BT vs {ops.count('ET')} ET")
        orphan = []
        for index, op in enumerate(ops):
            if op != "Tj":
                continue
            back = index - 1
            while back >= 0 and ops[back] not in ("BT", "Tf"):
                back -= 1
            if back < 0 or ops[back] != "Tf":
                orphan.append(index)
        check(f"F-G6 {name}: every `Tj` has a `Tf` in its own text object", not orphan, str(orphan[:3]))
        # ... and no text object leaves a matrix for a LATER show to inherit: every object that shows text
        # ends with its last show, never with a dangling `Tm`. The mark is emitted as `Tf … Tm … Tj` and is
        # therefore last in its object; `postprocess` then gives it an artifact run of its own.
        dangling = [index for index, op in enumerate(ops)
                    if op == "ET" and index >= 1 and ops[index - 1] == "Tm"]
        check(f"F-G6 {name}: no text object ends on a `Tm` (nothing can inherit a stale matrix)",
              not dangling, str(dangling[:3]))
    # ---- (b4) an ADDRESS declaration for PDFKit is a stale excuse, and the gate refuses one — against a LIVE
    # measurement of the six documents this run just built. It used to read the COMMITTED `after.json` and
    # justify that with "a CI runner has no PDFKit": false for this repo (the build job is `macos-15`, and
    # `requirements.txt` installs pyobjc-framework-Quartz on darwin), and a regression that hurt PDFKit alone
    # changed nothing in the committed file, so nothing failed.
    from invoice_text_measure import measure as _measure, pdfium_lines as _pdfium_lines

    check("F-G6 PDFKit is available on this runner (the live measurement is the gate)", kit is not None,
          "pdfkit_lines returned None: PyObjC/Quartz missing")
    # The reader's VERSION is carried into the verdicts below: `conformance/ratchet.json` already files floors
    # per `PDFKit <version>`, and the two shipped versions disagree — 15.8.2 inserts ghosts spaces inside
    # Arabic words (`ال اختبار`, `المشت ري`, `ش ركة`) and prints the address label between the address's own
    # lines, so `exact` is unreachable there for reasons that are Apple's, not the writer's. Printing it also
    # puts the environment in the CI log without waiting for a failure.
    from conformance.readers import pdfkit as _pdfkit_reader
    _kit_version = _pdfkit_reader.version().replace("PDFKit ", "")
    _kit_major = int(_kit_version.split(".")[0]) if _kit_version.split(".")[0].isdigit() else 0
    print(f"  PDFKit version: {_kit_version} (the exact-cell verdict is required on 27+)")
    kit_address = []
    kit_rows = []
    _kit_seen: dict[str, list[str]] = {}
    _kit_models = {}
    if kit is not None:
        for _name in ACCEPTED:
            _doc = built()[_name]
            _lines = pdfkit_lines(_doc["pdf"]) or []
            _kit_seen[_name] = _lines
            _kit_models[_name] = parse_invoice(_doc["xml"])
            _rows_live = _measure(_doc["pdf"], _kit_models[_name],
                                  {"pdfium": _pdfium_lines(_doc["pdf"]), "pdfkit": _lines},
                                  expected_pages=expected_pages(_name))
            # BOUND to its document: the rows know their reader and their field, not which file they came
            # from — and the failure path below needs the file to print its lines. `row["case"]` here was a
            # KeyError that killed the suite before the summary (run 47614071788 on macos-15).
            kit_address += [{**row, "_doc": _name} for row in _rows_live
                            if row["reader"] == "pdfkit" and ".address." in row["field"]]
            # EVERY PDFKit row, not just the address cells: a limit that only the address cells can see is
            # how `note.reason` and `line1.row` stayed out of the live verdict (F3a review, finding 3).
            kit_rows += [{**row, "_doc": _name} for row in _rows_live if row["reader"] == "pdfkit"]
    # 228 = NINETEEN corpus documents x (6 seller + 6 buyer). The published count adds the SDK samples
    # (`invoice_samples.py`), which are not part of `built()` — so this check pins what it actually measured
    # instead of quoting a number that comes from a different run. The `Simplified_Invoice` sample prints no
    # buyer card, and it is not one of the nineteen.
    check("F-G6 the LIVE measurement covers all 228 PDFKit address cells of the nineteen corpus documents",
          len(kit_address) == 228, str(len(kit_address)))
    _bad = [row for row in kit_address if row["status"] != "exact"]
    if _bad:
        # Which document(s) failed drives the dump: an address cell is missing in the reader that produced
        # these lines, so those lines are the evidence.
        for _name in sorted({row["_doc"] for row in _bad})[:2]:
            print(pdfkit_dump(built()[_name]["pdf"], _kit_seen.get(_name, [])))

    # ---- the F2D claim on THIS runner, whatever the reader's version: both tails of every party card copy
    # in LOGICAL order (city, postal, country) and carry the writer's two U+200F marks. This is what the
    # branch was merged for, and it is the one thing that must hold on 15.8.2 as well — measured there at
    # lines 11 and 43 of the literal log (`‏Jeddah، 54321، ‏SA`, `‏Riyadh، 12345، ‏SA`).
    import re as _re
    _CTRL = "\u200e\u200f\u2060\u061c"
    def _bare(text: str) -> str:
        return _re.sub(r"\s+", "", "".join(ch for ch in text if ch not in _CTRL))
    _tails = []
    for _name in ACCEPTED:
        _inv = parse_invoice(built()[_name]["xml"])
        for _party, _prefix in ((_inv.seller, "seller"), (_inv.buyer, "buyer")):
            if _party is None or not (_party.city and _party.postal_code and _party.country_code):
                continue
            _tails.append((_name, _prefix,
                           f"\u060c{_party.postal_code}\u060c{_party.country_code}"))
    _tail_missed = []
    for _name, _prefix, _suffix in _tails:
        if not any(_bare(line).endswith(_suffix) and line.count("\u200f") >= 2
                   for line in _kit_seen.get(_name, [])):
            _tail_missed.append(f"{_name}:{_prefix}")
    # 38 = nineteen corpus documents (the `ACCEPTED` set — the SDK samples are NOT in `built()`) x two party
    # cards. A truncated run fails on the count, not on the verdict.
    check("F-G6 both address tails copy in logical order with both RLM marks, on this reader",
          len(_tails) == 38 and not _tail_missed,
          f"{len(_tails)} tail(s), missing {_tail_missed}")

    # An `exact` demand is honest only where the reader can carry the text: on 15.8.2 the spaces it inserts
    # inside Arabic words make `exact` unreachable, and hiding that by relaxing the comparison would hide a
    # real difference between the two systems. So the verdict is versioned — and it still cannot pass on
    # 27+ with one bad cell, nor on 15.x with a tail out of order or a stale declaration.
    _stale = [entry for entry in copy_limits.DECLARED_LIMITS
              if entry["reader"] == "pdfkit" and ".address." in entry["field"]]
    if _kit_major >= 27:
        _verdict_ok, _why = not _bad, f"PDFKit {_kit_version}: {len(_bad)} cell(s) not exact — {_bad[:2]}"
    else:
        _verdict_ok = not _tail_missed and not _stale
        _why = (f"PDFKit {_kit_version} is below 27: exact is not demanded ({len(_bad)} cell(s) differ) "
                f"because this reader inserts spaces inside Arabic words — the tails still copy in order")
    check("F-G6 every PDFKit address cell copies exactly where the reader can carry it",
          _verdict_ok and len(kit_address) == 228, _why)
    check("F-G6 no PDFKit address limit is declared while the measurement says exact",
          not any(entry["reader"] == "pdfkit" and ".address." in entry["field"]
                  for entry in copy_limits.DECLARED_LIMITS),
          str([entry for entry in copy_limits.DECLARED_LIMITS if entry["reader"] == "pdfkit"][:2]))

    # ---- every PDFKit row, not only the address cells -------------------------------------------------
    # The judgement is one function (`f_g6_kit_rows`), so the fixture at the end of this block runs the
    # SAME code on a mutated row list instead of restating its result — a second copy of these lines is how
    # a gate starts accepting what its own sweep refuses.
    _kit_bad, _kit_excused, _kit_seen = f_g6_kit_rows(kit_rows, _kit_models,
                                                      copy_limits.DECLARED_LIMITS, _kit_major)
    for _doc, _field, _status, _verdict in _kit_bad:
        print(f"    PDFKit {_kit_version} · {_doc} · {_field} → {_status} ({_verdict})")
    _reasons = {item.rsplit("(", 1)[-1].rstrip(")") for item in _kit_excused}
    # The NAME must not carry the counts: they differ per reader (0 excused on 27, hundreds on 15.8.2) and a
    # seal is a set of names, so a count inside one turns the same code into INCOMPLETE on the other macOS.
    print(f"  PDFKit {_kit_version}: {len(kit_rows)} row(s) judged, {len(_kit_excused)} excused "
          f"({', '.join(sorted(_reasons)) or '—'}), {len(_kit_seen)} declaration(s) covered")
    check("F-G6 every PDFKit row is exact or declared, on this reader", not _kit_bad,
          str([f"{doc}:{field}={status} ({verdict})" for doc, field, status, verdict in _kit_bad[:4]]))

    # A declaration that no measured row shows is an excuse for a defect that is no longer there — the same
    # dishonesty as a hidden failure, one round later. Only on 27+ is absence evidence: below 27 the reader
    # hides rows (the excused ones), so a missing triple proves nothing and the check says so by passing.
    _kit_stale = f_g6_kit_stale(_kit_seen, copy_limits.DECLARED_LIMITS, complete=_kit_major >= 27)
    check("F-G6 no PDFKit corpus declaration is stale (a limit no measured row shows)",
          not _kit_stale, str(_kit_stale[:4]))

    # ---- the two fixtures: the check above must DROP when either hand of the judgement is broken ------
    # 1. a row that is not exact and that no declaration names — injected into the SAME list, judged by the
    #    SAME function. It passes if the probe's failure count is exactly one more than the live count.
    _probe_doc = sorted(_kit_models)[0]
    _injected = list(kit_rows) + [{"_doc": _probe_doc, "field": "invoice.id", "status": "mangled",
                                   "expected": "INV-2026-001", "reader": "pdfkit"}]
    _probe_bad, _probe_excused, _ = f_g6_kit_rows(_injected, _kit_models,
                                                  copy_limits.DECLARED_LIMITS, _kit_major)
    check("F-G6 fixture: a non-exact PDFKit row that no declaration names drops the row check",
          len(_probe_bad) == len(_kit_bad) + 1 and len(_probe_excused) == len(_kit_excused),
          f"{len(_probe_bad)} vs {len(_kit_bad)}")

    # 2. a declaration written for this reader with `scope: corpus` that no measured row shows. The `seen`
    #    set is built from the declarations themselves, so the fixture answers the same on 15.8.2 and 27+.
    _seen_probe = {("pdfkit", entry["field"], entry["got_class"]) for entry in copy_limits.DECLARED_LIMITS
                   if entry["reader"] == "pdfkit" and entry.get("scope", "corpus") == "corpus"}
    _fake = {"reader": "pdfkit", "field": "seller.vat", "got_class": "mangled", "when": "always",
             "scope": "corpus"}
    _stale_probe = f_g6_kit_stale(_seen_probe, list(copy_limits.DECLARED_LIMITS) + [_fake], complete=True)
    check("F-G6 fixture: a PDFKit corpus declaration no measured row shows is stale",
          len(_stale_probe) == 1
          and not f_g6_kit_stale(_seen_probe, copy_limits.DECLARED_LIMITS, complete=True)
          and not f_g6_kit_stale(_seen_probe, list(copy_limits.DECLARED_LIMITS) + [_fake], complete=False),
          str(_stale_probe))

    # ---- (g) F3a: a NOTE page carries the title, the type and the two rows `BT-25`/`KSA-10` exist for.
    # The judgement is the sweep's own: every row `sweep` measures for a note must come back `exact` or in
    # the class its declaration names for this reader (`g6_verdict`). What this block adds is the NAME of
    # the document and of the field — the sweep reports a set, and a failing run has to say which note —
    # plus the mutations below, which is the only part the sweep cannot do.
    note_pages = {name: (parse_invoice(built()[name]["xml"]), pdfium_lines(built()[name]["pdf"]))
                  for name in ACCEPTED if is_note(parse_invoice(built()[name]["xml"]).kind)}
    check("F-G6 note: the accepted set carries six note pages (four credit, two debit)", len(note_pages) == 6,
          str(sorted(note_pages)))

    def _note_problems(inv, lines) -> list[str]:
        """The note rows that are neither exact nor covered by the declaration their class names."""
        from pdf_gold.invoice import copy_limits
        from invoice_text_measure import sweep

        out = []
        for row in sweep(lines, inv):
            if row["status"] == "exact":
                continue
            judged = g6_verdict(inv, "pdfium", row["field"], row["status"], row["expected"],
                                copy_limits.DECLARED_LIMITS)
            if judged != "covered":
                out.append(f"{row['field']} → {row['status']} ({judged})")
        return out

    for name, (inv, lines) in note_pages.items():
        check(f"F-G6 note {name}: every measured row is exact or covered by its declaration",
              not _note_problems(inv, lines), str(_note_problems(inv, lines)))

    # mutations: each claim above must drop when its source is broken. The title is swapped in the one
    # map, and the two cells are replaced in the template and the document rebuilt — the claim is about
    # the PAGE, so a string-level mutation would prove nothing about what reached the paper.
    from pdf_gold.invoice import format as _fmt

    _sample = next(iter(note_pages))
    _inv, _lines = note_pages[_sample]
    _keep = dict(_fmt.DOCUMENT_TITLE)
    _fmt.DOCUMENT_TITLE[(_inv.kind, _inv.mode)] = "فاتورة ضريبية"
    try:
        check("F-G6 note fixture: a swapped title drops the page check",
              any("doc.title" in p for p in _note_problems(_inv, _lines)), "the mutation changed nothing")
    finally:
        _fmt.DOCUMENT_TITLE.clear()
        _fmt.DOCUMENT_TITLE.update(_keep)

    _original_cell = html._reference_cell
    html._reference_cell = lambda values: '<bdi dir="ltr">ZZZ-9999</bdi>'
    try:
        _broken = os.path.join(WORK, "wrong-reference-row.pdf")
        build(built()[_sample]["xml"], _broken)
        check("F-G6 note fixture: a page whose reference row carries a different value drops the page check",
              any("billing.reference" in p for p in _note_problems(_inv, pdfium_lines(_broken))),
              "the mutation changed nothing")
    finally:
        html._reference_cell = _original_cell

    _original_reason = html._reason_cell
    html._reason_cell = lambda values: ""
    try:
        _broken = os.path.join(WORK, "no-reason-row.pdf")
        build(built()[_sample]["xml"], _broken)
        check("F-G6 note fixture: a page without the reason row drops the page check",
              any("note.reason" in p for p in _note_problems(_inv, pdfium_lines(_broken))),
              "the mutation changed nothing")
    finally:
        html._reason_cell = _original_reason

    # ---- (h) F3c: the type identity is a PAGE claim, so each new title rule gets a build that removes it.
    # The mutation patches the TEMPLATE's title function only (`html.document_title`), leaving the model's
    # expectation intact — patching `format.is_self_billed` would move BOTH sides and prove nothing.
    from pdf_gold.invoice import format as _fmt

    _original_title = html.document_title
    _self_name = "standard-self-billed.xml"
    _self_inv = gate_6.cases[_self_name][0]                  # type: ignore[attr-defined]
    html.document_title = lambda inv: _fmt.DOCUMENT_TITLE[(inv.kind, inv.mode)]
    try:
        _broken = os.path.join(WORK, "self-billed-generic-title.pdf")
        build(built()[_self_name]["xml"], _broken)
    finally:
        html.document_title = _original_title
    _self_rows = sweep(pdfium_lines(_broken), _self_inv)
    check("F-G6 fixture: a self-billed title that lost its mark drops the title check",
          any(row["field"] == "doc.title" and row["status"] != "exact" for row in _self_rows),
          str([row for row in _self_rows if row["field"] == "doc.title"]))

    _pre_name = "standard-prepayment.xml"
    _pre_inv = gate_6.cases[_pre_name][0]                    # type: ignore[attr-defined]
    html.document_title = lambda inv: "فاتورة ضريبية" if inv.type_code == "386" else _original_title(inv)
    try:
        _broken = os.path.join(WORK, "prepayment-generic-title.pdf")
        build(built()[_pre_name]["xml"], _broken)
    finally:
        html.document_title = _original_title
    _pre_rows = sweep(pdfium_lines(_broken), _pre_inv)
    check("F-G6 fixture: a 386 title that falls back to the 388 string drops the title check",
          any(row["field"] == "doc.title" and row["status"] != "exact" for row in _pre_rows),
          str([row for row in _pre_rows if row["field"] == "doc.title"]))

    # The certificate's identity block must come from the bytes it certifies, not from the builder's
    # facts. The KEY LIST is `InvoiceIdentity` — the certificate's own declaration of that block — and
    # the values are rebuilt here from the parsed XML, EXCEPT the two title claims, which stay literal
    # witnesses ("invoice", True): computing them with the same `format` helpers the certificate calls
    # would move both sides and prove nothing (the hazard named above). A new identity key in
    # `certificate.py` therefore either misses this declaration (set mismatch) or arrives without a
    # value here (dict mismatch), and this check drops.
    from pdf_gold.invoice import certificate as _certificate
    from pdf_gold.invoice.facts import AttachmentFacts as _AttachmentFacts
    from pdf_gold.invoice.facts import BuildFacts as _BuildFacts

    _xml = built()[_self_name]["xml"]
    _identity_keys = set(_certificate.InvoiceIdentity.__annotations__)
    _expected_identity = {
        "id": _self_inv.invoice_id,
        "mode": _self_inv.mode,
        "kind": "invoice",               # literal witness: the sample's BT-3 family, known from outside the parser
        "type_code": "388",              # literal witness: the sample's BT-3 code, known from outside the parser
        "document_type": "invoice",      # literal witness: the self-billed sample's declared type
        "self_billed": True,             # literal witness: KSA-2 position 7 = 1 on a standard invoice
        "lines": len(_self_inv.lines),
        "xml_sha256": hashlib.sha256(_xml).hexdigest(),
    }
    # A trace in which EVERY field lies. `lines` is the one key the identity block and the contract share;
    # a certificate that echoed the builder would print 99 here.
    _lying = _BuildFacts(lines=99, engine="lie", markup_sha256="0" * 64,
                         attachment=_AttachmentFacts(name="lie.xml", size=0, sha256="0" * 64,
                                                     afrelationship="/Data", desc="lie"))
    _cert = _certificate.inspect_pdf(built()[_self_name]["pdf"], _xml, _lying)
    check("F-G6 fixture: the certificate reads identity from the XML, not the builder's facts",
          set(_cert["invoice"]) == _identity_keys and _cert["invoice"] == _expected_identity,
          f"printed keys={sorted(_cert['invoice'])} declared={sorted(_identity_keys)} "
          f"value={_cert['invoice']}")

    # A parser that LIES must drop that check: the four literal witnesses (`kind`, `type_code`,
    # `document_type`, `self_billed`) are known from outside the parser, so a lie in any of them cannot
    # move both sides. This is the mutation the review asked for, run against the certificate itself.
    from dataclasses import replace as _replace

    _original_model = _certificate._invoice_model
    setattr(_certificate, "_invoice_model", lambda xml: _replace(_self_inv, type_code="381"))
    try:
        _lied = _certificate.inspect_pdf(built()[_self_name]["pdf"], _xml, _lying)
    finally:
        _certificate._invoice_model = _original_model
    check("F-G6 fixture: a parser that lies about type_code drops the identity check",
          _lied["invoice"] != _expected_identity and _lied["invoice"]["type_code"] == "381",
          f"value={_lied['invoice']}")

    # The builder's trace is a CLOSED contract at BOTH levels (`BuildFacts` + `AttachmentFacts`), not the
    # open dict that used to be accepted: a missing key, an extra key, a plain dict, or a dict in place
    # of the attachment must fail BEFORE a certificate is printed. The mutation is the old contract
    # itself — re-open either type and the matching check drops.
    def _refused(call) -> bool:
        try:
            call()
        except TypeError:
            return True
        return False

    check("F-G6 fixture: BuildFacts refuses a missing key",
          _refused(lambda: _BuildFacts(lines=1, engine="x", markup_sha256="0" * 64)),
          "BuildFacts was constructed without `attachment`")
    check("F-G6 fixture: BuildFacts refuses an extra key",
          _refused(lambda: _BuildFacts(lines=1, engine="x", markup_sha256="0" * 64,
                                       attachment=_AttachmentFacts(name="n", size=0, sha256="0" * 64,
                                                                   afrelationship="/Data", desc="d"),
                                       invoice_id="LIE")),
          "BuildFacts was constructed with an undeclared `invoice_id`")
    check("F-G6 fixture: BuildFacts refuses a dict in place of AttachmentFacts",
          _refused(lambda: _BuildFacts(lines=1, engine="x", markup_sha256="0" * 64,
                                       attachment={"name": "n", "size": 0, "sha256": "0" * 64,
                                                   "afrelationship": "/Data", "desc": "d"})),
          "a plain dict stood in for AttachmentFacts")
    check("F-G6 fixture: AttachmentFacts refuses an undeclared key",
          _refused(lambda: _AttachmentFacts(name="n", size=0, sha256="0" * 64, afrelationship="/Data",
                                            desc="d", invoice_id="LIE")),
          "AttachmentFacts was constructed with an undeclared `invoice_id`")
    check("F-G6 fixture: the certificate refuses an open facts dict",
          _refused(lambda: _certificate.inspect_pdf(built()[_self_name]["pdf"], _xml,
                                                    {"lines": 1, "engine": "x", "markup_sha256": "0" * 64,
                                                     "attachment": {}})),
          "a plain dict was accepted as the certificate's facts")
    check("F-G6 fixture: the certificate publishes exactly the declared attachment keys",
          set(_cert["attachment"]) == set(_AttachmentFacts.__annotations__)
          and _cert["attachment"]["name"] == "lie.xml",
          f"published keys={sorted(_cert['attachment'])}")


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


def g6_verdict(inv, reader: str, field: str, status: str, value: str, entries) -> str:
    """`covered`, `hidden` (declared, but not for this document) or `undeclared` — ONE judgement.

    Module-level because the note block below runs the SAME judgement on a rebuilt page: a second copy
    of these four lines is how a gate starts accepting what its own sweep refuses.
    """
    from pdf_gold.invoice import copy_limits

    hidden = False
    for entry in entries:
        if entry["reader"] != reader or entry["got_class"] != status:
            continue
        if not copy_limits.field_matches(entry["field"], field):
            continue
        predicate = copy_limits.WHEN.get(entry.get("when", "always"))
        if predicate is None:
            raise ValueError(f"a declared limit names an unknown predicate: {entry.get('when')!r}")
        # THE PREDICATE JUDGES THE VALUE OF THIS FIELD — for a line row, that row's OWN name (F3b).
        if predicate(inv, copy_limits.predicate_value(inv, field, value)):
            return "covered"
        hidden = True
    return "hidden" if hidden else "undeclared"


#: Arabic script, the half of a value a pre-27 PDFKit cannot copy verbatim.
_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def kit_ghost_reason(value: str, field: str, reader_major: int) -> str:
    """Why this row cannot be `exact` on a pre-27 reader — or "" when it can.

    Two mechanisms, both measured on macos-15: the reader inserts spaces INSIDE Arabic words (so any value
    that carries Arabic and a space is unreachable), and the party card's address is one block that wraps,
    so each element's window moves with the block — `seller.address.building` came back `missing` while its
    own value `1234` carries no Arabic at all. Everything else (identifiers, dates, numbers, totals, a Latin
    name) is still held to `exact` on that reader.
    """
    if reader_major >= 27:
        return ""
    if field.startswith(("seller.address.", "buyer.address.")):
        return "wrapped address block"
    if _ARABIC.search(value or "") and " " in (value or ""):
        return "spaces inside Arabic words"
    return ""


def f_g6_kit_rows(rows, models, entries, reader_major: int):
    """Judge every PDFKit row against `entries` — `(bad, excused, seen)`.

    `bad` holds the rows that are neither `exact` nor covered, `excused` the reason a pre-27 reader cannot
    carry a row at all, and `seen` the (reader, field, class) triples a declaration actually covered — the
    only thing that can tell a live limit from a stale one. Pure: the fixtures call it on a mutated list.
    """
    bad, excused, seen = [], [], set()
    for row in rows:
        verdict = g6_verdict(models[row["_doc"]], "pdfkit", row["field"], row["status"],
                             row["expected"], entries)
        ghost = kit_ghost_reason(row["expected"], row["field"], reader_major)
        if row["status"] == "exact":
            continue
        if verdict == "covered":
            seen.add(("pdfkit", row["field"], row["status"]))
        elif ghost and verdict in ("undeclared", "hidden"):
            excused.append(f"{row['_doc']}:{row['field']} ({ghost})")
        else:
            bad.append((row["_doc"], row["field"], row["status"], verdict))
    return bad, excused, seen


def f_g6_kit_stale(seen, entries, complete: bool) -> list[str]:
    """PDFKit declarations scoped to the corpus that no measured row shows.

    `complete` is the honesty switch the two readers force: on 27+ every corpus row is judged, so a
    declaration no row shows is stale and the gate fails. Below 27 the reader hides rows (the excused
    ones), so absence proves nothing and an empty list is the honest answer, not a passing guess.
    """
    if not complete:
        return []
    from pdf_gold.invoice.copy_limits import field_matches

    def covered(entry) -> bool:
        return any(reader == "pdfkit" and field_matches(entry["field"], field) and klass == entry["got_class"]
                   for reader, field, klass in seen)

    return [f"{entry['field']} → {entry['got_class']} is declared for pdfkit but no measured row shows it"
            for entry in entries
            if entry["reader"] == "pdfkit" and entry.get("scope", "corpus") == "corpus"
            and not covered(entry)]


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

    problems, seen = [], set()
    for name, (inv, lines) in cases.items():
        for row in sweep(lines, inv):
            if row["status"] == "exact":
                continue
            judged = g6_verdict(inv, "pdfium", row["field"], row["status"], row["expected"], entries)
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
        if not any(copy_limits.field_matches(entry["field"], field) and klass == entry["got_class"]
                   for reader, field, klass in seen if reader == "pdfium"):
            problems.append(f"stale: {entry['field']} is declared for pdfium but no case shows it")
    return problems, seen


# ---------------------------------------------------------------- F-G11
def _pdfium_page_texts(pdf: str) -> list[str]:
    """The measurer's own page reader — ONE implementation for the gate and the copy sweep."""
    from invoice_text_measure import pdfium_page_texts

    return pdfium_page_texts(pdf)


def _pdfkit_page_texts(pdf: str) -> list[str] | None:
    """PDFKit, page by page — one implementation, in the measurer."""
    from invoice_text_measure import pdfkit_page_texts

    return pdfkit_page_texts(pdf)


def _chars_in_band(pdf: str, page_index: int, hi: float) -> tuple[str, float]:
    """`(text whose glyph TOP is at or below `hi` points, lowest bottom of every other glyph)`.

    The page-number band is what `postprocess` uses to call a run furniture; a band widened "to be
    safe" would let real body text be tagged `/Pagination` and hidden from a screen reader. Reading
    the glyph boxes is the only check that sees the difference.
    """
    doc = pdfium.PdfDocument(pdf)
    textpage = doc[page_index].get_textpage()
    inside: list[str] = []
    lowest_other = float("inf")
    for index in range(textpage.count_chars()):
        _left, bottom, _right, top = textpage.get_charbox(index)
        if top <= hi:
            inside.append(textpage.get_text_range(index, 1))
        else:
            lowest_other = min(lowest_other, bottom)
    return "".join(inside), lowest_other


def _squash(text: str) -> str:
    """Format controls dropped, ALL whitespace removed — the version-tolerant comparison.

    PDFKit 15.8.2 (the CI runner) inserts spaces INSIDE Arabic words; a check written on tokens would
    fail there for a reader reason, not a pagination one. Squashing keeps the letters and their order,
    which is what "is this cell on this page" needs.
    """
    from invoice_text_measure import normalize

    return "".join(normalize(text).split())


def page_number_ok(text: str, index: int, total: int) -> bool:
    """`صفحة k/n` somewhere on THIS page — not "the first line", and not another page's k.

    EITHER EXTRACTION ORDER: PDFium hands the margin box back as `k/nصفحة` on some builds (measured on
    a 7-page invoice), so the two orders of the same glyphs are the same claim. The digits still have
    to be THIS page's; no other page's k can satisfy it.
    """
    flat = _squash(text)
    return any(_squash(form) in flat
               for form in (f"صفحة {index}/{total}", f"{index}/{total}صفحة"))


def row_complete_pages(kit_pages: list[str], row) -> set[int]:
    """Pages whose text carries EVERY cell of one row, with the row's own (unique) name.

    SQUASHED text, not tokens or exact strings: a reader may hand a bilingual cell back with its halves
    swapped (`… | 1 Consulting service` for `… | Consulting service 1`) and the CI reader inserts spaces
    inside Arabic words. Those are the COPY question (F-G6); this gate is about WHERE the row is. A row's
    unique number is both its index cell and part of its name, so a split row leaves the index on one
    page and the name's tail on another, and no page carries the whole set. The corpus gives every row a
    unique name for exactly this reason.
    """
    pages = []
    cells = [_squash(text) for _name, text in row.cells if text]
    for index, text in enumerate(kit_pages):
        page = _squash(text)
        if all(cell in page for cell in cells):
            pages.append(index)
    return set(pages)


def gate_11() -> None:
    """F3b — the pagination contract of a multi-page invoice, page by page, with the mutations.

    What is asserted, per document: the page count is the DECLARED one; `صفحة k/n` is on every page and
    no page carries another page's k; the items-table header repeats on every page that carries a row;
    every line row is complete on exactly ONE page (no split); and the totals + the QR share the last
    page. And for a one-page document: no page number at all.
    """
    from pdf_gold.invoice.expected import assertions as _assertions
    from pdf_gold.invoice.format import printed_amount
    from invoice_text_measure import normalize

    check("F-G11 the multi-page set is five documents, every one with a declared count above one",
          len(MULTIPAGE) == 5 and all(expected_pages(name) > 1 for name in MULTIPAGE),
          str({name: expected_pages(name) for name in MULTIPAGE}))

    for name in MULTIPAGE:
        item = built()[name]
        inv = parse_invoice(item["xml"])
        text_pages = _pdfium_page_texts(item["pdf"])
        total = len(text_pages)
        check(f"F-G11 {name}: {total} page(s), the declared count",
              total == expected_pages(name) and total > 1, f"{total} vs {expected_pages(name)}")
        numbers = [page_number_ok(text, index, total) for index, text in enumerate(text_pages, 1)]
        check(f"F-G11 {name}: `صفحة k/{total}` is on EVERY page, each with its own k",
              all(numbers), str(numbers))
        foreign = [index for index, text in enumerate(text_pages, 1)
                   if any(other != index and page_number_ok(text, other, total)
                          for other in range(1, total + 1))]
        check(f"F-G11 {name}: no page carries another page's number", not foreign, str(foreign))
        # THE BAND IS A DECLARATION, NOT A CONVENTION. `spec.PAGE_NUMBER_BAND` is what lets postprocess
        # tag the number as furniture; an unread band can be widened until body text qualifies. Assert,
        # per page, that the glyphs inside the band ARE this page's number and nothing else is in it.
        from pdf_gold.invoice import spec as _spec
        # ONE band, and it must be read: a second declared band would be invisible to this check, so the
        # declaration itself is gated. The comparison is ORDER-FREE (sorted characters): PDFium returns a
        # reversed-margin-box number as "2/7صفحة" on some builds, and the glyphs — not their order — are
        # what the band claims.
        check(f"F-G11 {name}: exactly one furniture band is declared",
              len(_spec.PAGE_NUMBER_BAND) == 1, str(_spec.PAGE_NUMBER_BAND))
        _lo, _hi = _spec.PAGE_NUMBER_BAND[0] if _spec.PAGE_NUMBER_BAND else (0.0, 0.0)
        band_bad = []
        for page_index in range(total):
            band_text, other_bottom = _chars_in_band(item["pdf"], page_index, _hi)
            if sorted(_squash(band_text)) != sorted(_squash(f"صفحة {page_index + 1}/{total}")) or other_bottom < _hi:
                band_bad.append((page_index + 1, band_text[:24], round(other_bottom, 1)))
        check(f"F-G11 {name}: the number is the ONLY glyph set inside the declared band {(_lo, _hi)}",
              not band_bad, str(band_bad[:3]))

        kit = _pdfkit_page_texts(item["pdf"])
        if kit is None:
            check(f"F-G11 {name}: PDFKit is available for the row and header checks", False,
                  "pdfkit_lines returned None: PyObjC/Quartz missing")
            continue
        rows = [assertion for assertion in _assertions(inv) if assertion.kind == "row"]
        complete = {row.field: row_complete_pages(kit, row) for row in rows}
        split = {field: sorted(pages) for field, pages in complete.items() if len(pages) != 1}
        check(f"F-G11 {name}: every line row is complete on exactly ONE page (no split)",
              not split, str(dict(list(split.items())[:4])))
        pages_with_rows = sorted({page for pages in complete.values() for page in pages})
        # The header is a CELL SET, not one token: `_squash("الوحدة")` alone passed a page whose
        # item description happens to contain the word, and a header that lost الوصف/الكمية but kept
        # سعر الوحدة. Derive the cells from the mode the same way the template does.
        head = ["#", "الوصف", "الكمية", "سعر الوحدة"]
        head += ["قبل الضريبة", "الضريبة"] if inv.mode == "standard" else ["شامل ضريبة القيمة المضافة"]
        headerless = [page + 1 for page in pages_with_rows
                      if not all(_squash(cell) in _squash(kit[page]) for cell in head)]
        check(f"F-G11 {name}: the items-table header repeats on every page that carries a row",
              not headerless, f"{headerless}: missing of {head}")
        # the settle block: the totals and the QR share the LAST page
        values = [inv.totals.tax_exclusive, inv.totals.vat_total, inv.totals.tax_inclusive,
                  inv.totals.payable, inv.totals.prepaid, inv.totals.rounding]
        values += [allowance.amount for allowance in inv.document_allowances]
        wanted = {_squash(printed_amount(value)) for value in values if value is not None}
        missing = sorted(text for text in wanted if text not in _squash(kit[-1]))
        qr_on_last = bool(_barcode_texts(item["pdf"], total - 1))
        check(f"F-G11 {name}: the totals and the QR share the LAST page",
              not missing and qr_on_last, f"missing totals {missing}, qr={qr_on_last}")

    # ---- the mutations: each rule above must DROP when its mechanism is broken --------------------
    original_render = html.render

    def no_numbers(inv, display=None, **kwargs):
        kwargs["page_numbers"] = False
        return original_render(inv, display, **kwargs)

    html.render = no_numbers
    try:
        out = os.path.join(WORK, "no-page-numbers.pdf")
        build(built()["standard-multipage.xml"]["xml"], out)
    finally:
        html.render = original_render
    texts = _pdfium_page_texts(out)
    numbered = [page_number_ok(text, index, len(texts)) for index, text in enumerate(texts, 1)]
    check("F-G11 fixture: a multi-page build without the numbering rule drops the page-number check",
          len(texts) > 1 and not any(numbered), f"{len(texts)} page(s), numbering {numbered}")

    def flat_thead(inv, display=None, **kwargs):
        markup = original_render(inv, display, **kwargs)
        return markup.replace("</style>", "thead { display: table-row-group; }</style>")

    html.render = flat_thead
    try:
        out = os.path.join(WORK, "flat-thead.pdf")
        build(built()["standard-multipage-60.xml"]["xml"], out)
    finally:
        html.render = original_render
    kit = _pdfkit_page_texts(out)
    # the check that must drop: after page 1, a page that carries rows must carry the header.
    inv60 = parse_invoice(built()["standard-multipage-60.xml"]["xml"])
    rows60 = [assertion for assertion in _assertions(inv60) if assertion.kind == "row"]
    if kit is not None:
        complete60 = {row.field: row_complete_pages(kit, row) for row in rows60}
        pages60 = sorted({page for pages in complete60.values() for page in pages})
        head60 = ["#", "الوصف", "الكمية", "سعر الوحدة", "قبل الضريبة", "الضريبة"]
        headerless60 = [page + 1 for page in pages60
                        if not all(_squash(cell) in _squash(kit[page]) for cell in head60)]
    else:
        headerless60 = []
    check("F-G11 fixture: flattening the thead drops the repeated-header check",
          kit is not None and bool(headerless60), str(headerless60[:5]))

    # ---- the guard against a numbering rule that MOVES the paper. A mutation, not a comment: the
    # second print adds a block, so the count it returns differs from the first — `build` must refuse
    # instead of numbering a document that changed shape between the two prints.
    def numbered_and_pushed(inv, display=None, **kwargs):
        markup = original_render(inv, display, **kwargs)
        if kwargs.get("page_numbers"):
            markup = markup.replace("</body>", '<div style="height:300mm"></div></body>')
        return markup

    html.render = numbered_and_pushed
    try:
        refused = ""
        try:
            build(built()["standard-multipage.xml"]["xml"], os.path.join(WORK, "moved-number.pdf"))
        except RuntimeError as exc:
            refused = str(exc)
    finally:
        html.render = original_render
    check("F-G11 fixture: a numbering rule that changes the page count is REFUSED",
          "changed the PAGE COUNT" in refused, refused or "the build did not refuse")

    # ---- the row-split mutation. MEASURED: Chrome keeps a one-line row whole even with the guard removed
    # (it moves the row instead of cutting it), so neither corpus fixture produces a split unguarded. The
    # shape that DOES split is a boundary row six lines tall: 14 rows whose 13th is long. With the
    # product's `break-inside: avoid` the row moves whole; with it dropped, row 13 is cut between pages.
    base_text = read("standard-clear.xml").decode("utf-8")
    mark_start = base_text.index("<cac:InvoiceLine>")
    mark_end = base_text.index("</cac:InvoiceLine>") + len("</cac:InvoiceLine>")
    template = base_text[mark_start:mark_end]
    long_name = ("خدمة استشارية متخصصة في أنظمة الطاقة المتجددة والربط الكهربائي وإدارة الأحمال "
                 "وتحليل الاستهلاك وتقارير الكفاءة السنوية للمنشآت الصناعية والتجارية ومراجعة "
                 "الالتزام والتدقيق الداخلي وإعداد السياسات والتقارير الربعية والسنوية "
                 "| Specialised consulting service")
    short_head, _, short_tail = "خدمة استشارية | Consulting service".partition(" | ")
    long_head, _, long_tail = long_name.partition(" | ")
    fourteen = []
    for index in range(1, 15):
        row = re.sub(r"<cbc:ID>[^<]*</cbc:ID>", f"<cbc:ID>{index}</cbc:ID>", template, count=1)
        # the number lives INSIDE the Arabic half: after the pipe it comes back reordered by PDFKit and
        # the row would look broken for a copy reason, hiding what this fixture is about (the page break).
        if index == 13:
            name = f"{long_head} {index} | {long_tail}"
        else:
            name = f"{short_head} {index} | {short_tail}"
        row = re.sub(r"<cbc:Name>[^<]*</cbc:Name>", f"<cbc:Name>{name}</cbc:Name>", row, count=1)
        fourteen.append(row)
    split_xml = base_text.replace(base_text[mark_start:mark_end], "\n    ".join(fourteen)).encode("utf-8")
    split_inv = parse_invoice(split_xml)
    split_rows = [assertion for assertion in _assertions(split_inv) if assertion.kind == "row"]

    def split_fields(kit_pages):
        complete = {row.field: row_complete_pages(kit_pages, row) for row in split_rows}
        return {field: sorted(pages) for field, pages in complete.items() if len(pages) != 1}

    guarded_pdf = os.path.join(WORK, "guarded-boundary.pdf")
    build(split_xml, guarded_pdf)
    guarded_kit = _pdfkit_page_texts(guarded_pdf)
    guarded_split = split_fields(guarded_kit) if guarded_kit is not None else {"pdfkit": "not run"}
    check("F-G11 fixture: the PRODUCT's guard keeps the six-line boundary row on one page",
          guarded_kit is not None and not guarded_split, str(guarded_split))

    def no_guards(inv, display=None, **kwargs):
        markup = original_render(inv, display, **kwargs)
        return markup.replace("</style>", "table.lines tr { break-inside: auto !important; "
                                          "page-break-inside: auto !important; }</style>")

    html.render = no_guards
    try:
        out = os.path.join(WORK, "no-guards.pdf")
        build(split_xml, out)
    finally:
        html.render = original_render
    kit = _pdfkit_page_texts(out)
    split_ng = split_fields(kit) if kit is not None else {"pdfkit": "not run"}
    check("F-G11 fixture: dropping the break-inside guard SPLITS the boundary row and the check sees it",
          kit is not None and "line13.row" in split_ng, str(dict(list(split_ng.items())[:4])))

    # ---- one-page documents carry no number ------------------------------------------------------
    singles = [name for name in ACCEPTED if name not in MULTIPAGE]
    leaks = {name: [index + 1 for index, text in enumerate(_pdfium_page_texts(built()[name]["pdf"]))
                    if "صفحة" in _squash(text) and "/" in _squash(text)]
             for name in singles}
    leaks = {name: pages for name, pages in leaks.items() if pages}
    check("F-G11 no one-page document carries a page number", not leaks, str(leaks))

    def with_numbers(inv, display=None, **kwargs):
        kwargs["page_numbers"] = True
        return original_render(inv, display, **kwargs)

    html.render = with_numbers
    try:
        out = os.path.join(WORK, "numbered-one-page.pdf")
        build(built()["standard-clear.xml"]["xml"], out)
        numbered_single = True
    except ValueError as exc:
        # `postprocess` refuses an untagged number on a page that declared NO furniture band. That is
        # the stronger outcome and the fixture asserts it: the product cannot ship a one-page document
        # with a number even when the rule is forced on.
        numbered_single = "furniture band" not in str(exc)
    finally:
        html.render = original_render
    check("F-G11 fixture: forcing the numbering rule onto a one-page build is REFUSED by the band rule",
          numbered_single is False, "a one-page document accepted a page number")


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
        gate_0()
        gate_1()
        gate_2()
        gate_3()
        gate_4()
        gate_5()
        gate_6()
        gate_11()
        gate_9()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    print()
    total = len(PASSES) + len(FAILS)
    if FAILS:
        print(f"FAILED — {len(FAILS)} of {total} gate(s): {FAILS}")
        return 1
    names = PASSES + FAILS
    if len(set(names)) != len(names):
        repeated = sorted({name for name in names if names.count(name) > 1})
        print(f"INCOMPLETE — a check ran twice under one name: {repeated}: two runs of the same assertion "
              f"can hide a third that stopped")
        return 1
    if total != EXPECTED_CHECKS:
        print(f"INCOMPLETE — {total} check(s) ran, {EXPECTED_CHECKS} are declared: a check that stopped "
              f"running must not pass as a different number")
        return 1
    missing = [name for name in BLOCK_MUTATIONS if name not in names]
    if missing:
        print(f"INCOMPLETE — {len(missing)} named block mutation(s) did not run: {missing[:2]}: the published "
              f"count of negative controls would be a subtraction again")
        return 1
    print(f"BLOCK MUTATIONS — {len(BLOCK_MUTATIONS)} of {len(names)} checks are block fixtures that must drop "
          f"the block")
    for family, wanted in EXPECTED_BY_FAMILY.items():
        got = sum(1 for name in PASSES + FAILS if name.startswith(family))
        if got != wanted:
            print(f"INCOMPLETE — {family}: {got} check(s) running, {wanted} declared: a check left this "
                  f"family (a total that stayed the same hides the move)")
            return 1
    # The seal comes LAST and is a TWO-STEP gate: the existing seal is READ and compared before anything is
    # written, and the run must state WHY (`--because`). What it must NOT do is name a commit: `rev-parse
    # HEAD` runs before the commit that carries this file exists, so the field is always the parent — a
    # verifiable falsehood inside a committed file. Git itself is the record of which commit carries which
    # body; the seal records only what a machine can check (the names and the body's hash).
    body = hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()
    existing = None
    old_shape = None
    if os.path.exists(NAMES_SEAL):
        with open(NAMES_SEAL, encoding="utf-8") as fh:
            existing = json.load(fh)
        if not (isinstance(existing, dict) and "checks" in existing and "test_sha256" in existing):
            old_shape = type(existing).__name__
            existing = None                     # a looser shape is replaced, never read as if it matched
    if "--seal" in sys.argv:
        _at = sys.argv.index("--because") if "--because" in sys.argv else -1
        if _at >= 0 and _at + 1 >= len(sys.argv):
            print('INCOMPLETE — --because was given without a value: the seal has to record WHY the names '
                  'changed, so the reason cannot be left empty')
            return 1
        because = sys.argv[_at + 1] if _at >= 0 else ""
        if not because:
            print('INCOMPLETE — --seal needs --because "why the names changed": a seal rewritten without a '
                  'reason blesses whatever the last edit did')
            return 1
        baseline = existing
        if baseline is None and not old_shape:
            baseline = seal_from_git()
            if baseline is not None:
                print(f"SEAL READ FROM HEAD — the working file is absent or unusable; comparing against "
                      f"{REL_SEAL} as committed")
        if old_shape:
            print(f"SHAPE CHANGED — the previous seal was a {old_shape}, not {{checks, test_sha256}}: it is "
                  f"replaced, and no names can be compared against it")
            gone, born, body_note = [], [], "no previous body to compare"
        elif baseline is None:
            if "--bootstrap" not in sys.argv:
                print(f"INCOMPLETE — there is no seal in the working tree and none in HEAD: a first seal has "
                      f"nothing to compare against, so it needs --bootstrap to say so out loud.\n"
                      f"The {len(names)} names it would bless:\n  " + "\n  ".join(sorted(names)))
                return 1
            gone, born, body_note = [], [], "bootstrap: nothing to compare"
            print(f"BOOTSTRAP — {len(names)} names written, 0 compared, by explicit request")
        else:
            gone = sorted(set(baseline["checks"]) - set(names))
            born = sorted(set(names) - set(baseline["checks"]))
            if baseline["test_sha256"] != body:
                # The fact is printed, not left for the reader to infer from `0 gone · 0 new`: editing a
                # check's BODY changes nothing in the name list, and that used to look like a no-op.
                body_note = f"BODY CHANGED {baseline['test_sha256'][:12]} → {body[:12]}"
                print(body_note)
            else:
                body_note = f"body unchanged ({body[:12]})"
        with open(NAMES_SEAL, "w", encoding="utf-8") as fh:
            json.dump({"checks": sorted(names), "test_sha256": body, "because": because},
                      fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print(f"SEALED — {len(names)} names · {len(gone)} gone · {len(born)} new · {body_note} · "
              f"because: {because}")
        return 0
    if existing is None:
        if seal_from_git() is not None:
            print(f"INCOMPLETE — {REL_SEAL} is missing from the working tree although HEAD carries one: the "
                  f"seal is a committed file, and its absence here is a missing guard, not an excuse")
        else:
            print(f"INCOMPLETE — no usable name seal at {NAMES_SEAL}: without it a check can be replaced by "
                  f"another of the same family and every count still reads green. Run once with --seal "
                  f"--because \"…\" (plus --bootstrap for a first seal) and commit the file.")
        return 1
    if not seal_matches(existing, names, body):
        # the sentence below says WHICH half moved; `seal_matches` is the verdict the selftest attacks
        name_gone = sorted(set(existing["checks"]) - set(names))
        name_born = sorted(set(names) - set(existing["checks"]))
        if not (name_gone or name_born):
            print(f"INCOMPLETE — the sealed names match but this file's body does not: the seal was written "
                  f"for a different version of test_invoice_gates.py "
                  f"({existing['test_sha256'][:12]} vs {body[:12]}). Two checks can trade bodies without "
                  f"trading names; re-seal with --seal --because \"…\".")
            return 1
        print(f"INCOMPLETE — the checks no longer match the sealed names: {len(name_gone)} gone "
              f"{name_gone[:3]}, {len(name_born)} new {name_born[:3]}: a swap inside one family keeps every "
              f"count and hides both. Re-seal with --seal --because \"…\" and say why in the commit.")
        return 1
    print(f"SEAL — {len(names)} names match {body[:12]} (because: {existing.get('because', '?')})")
    print(f"{total}/{EXPECTED_CHECKS} PASS — F-G1..F-G6, F-G9 and F-G11, each with the fixture that must drop it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
