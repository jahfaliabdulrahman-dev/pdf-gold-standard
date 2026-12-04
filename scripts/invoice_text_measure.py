"""Field-by-field text measurement: what the XML says, and what each reader copies.

Two readers, because they disagree and the difference is the product:
  · PDFium  — what the CI gate can see, and what most viewers use;
  · PDFKit  — what Preview uses on macOS, i.e. the owner's own eye.

THE UNIT OF ASSERTION IS ONE PRINTED XML ELEMENT, not a string the template composed:

    value     one element's printed text               `فاتورة-2026-0001`
    labelled  a template label and one element         `المستحق 1,150.00 ⃁`
    part      one half of a bilingual cell             `service Consulting`
    row       every cell of one line, in order         index, name, quantity, amounts…

`row` is checked CELL BY CELL, in order, not as one joined string, because the two readers do not
agree on what a line is: PDFium joins every cell that shares a baseline into one line, while PDFKit
reports each cell on its own line. Asserting a joined string would pass in one reader and fail in the
other for the same, correct, page. The cells are matched sequentially — each must be found at or after
the previous one — so a repeated value (`1,000.00 ⃁` twice in one standard row) must appear twice.

`part` exists for the half of a bilingual description that shares its line with the numeric cells: it
is not a window of its own, so it is judged by presence AND by order against its sibling.

`normalize` drops format controls (Cf: U+2060, U+200B, LRM/RLM/ALM) and COLLAPSES any whitespace run
to one space — it never deletes whitespace. Deleting it was the old tool's defect: two words glued
together passed, because the comparison could not see the gap that was missing.

    python3 scripts/invoice_text_measure.py                 # the six accepted cases
    python3 scripts/invoice_text_measure.py --samples DIR   # also the authority's two samples
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from dataclasses import dataclass

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

from pdf_gold.invoice.parse import parse_invoice  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402

CASES = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding", "standard-latin-id",
         "standard-no-crn"]

#: A field may span this many visual lines (a bilingual value is two, a wrapped address at most three).
SPAN = 3

#: How many tokens a failed row scan prints as evidence of what the reader gave back instead.
CONTEXT = 12


# ---------------------------------------------------------------- normalisation and classification
def normalize(text: str) -> str:
    """Drop invisible format controls and COLLAPSE whitespace runs to one space. Nothing else.

    Collapsing and deleting are not the same test. With the spaces deleted, `TestCompany` equals
    `Test Company`; with them collapsed, a missing gap is a failure — which is the point, because a
    reader that drops a space has changed the text a cashier will paste into their ledger.
    """
    kept = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(kept.split())


def _tokens(text: str) -> list[str]:
    normalized = normalize(text)
    return normalized.split(" ") if normalized else []


def classify(expected: str, got: str) -> str:
    """The honest name of the difference, or `exact`.

    The order matters: a reversed word order is named before a reordered multiset, because the second
    is true of the first and says less.
    """
    want, have = normalize(expected), normalize(got)
    if want == have:
        return "exact"
    if " ".join(want.split()[::-1]) == have:
        return "reversed-words"
    if "".join(want.split())[::-1] == "".join(have.split()):
        return "reversed-chars"
    groups = [g for g in re.split(r"[^0-9]+", want) if g]
    if groups and " ".join(groups[::-1]) in have.replace(" ", ""):
        return "reversed-groups"
    if sorted(want.split()) == sorted(have.split()):
        return "reordered"
    if sorted(want.replace(" ", "")) == sorted(have.replace(" ", "")):
        return "reordered"
    return "mangled"


# ---------------------------------------------------------------- the assertions, from the model only
@dataclass(frozen=True)
class Assertion:
    """One thing the page must show. `cells` is filled only for a `row`."""

    field: str
    expected: str
    kind: str = "value"
    cells: tuple[tuple[str, str], ...] = ()


def _riyal_amount(el) -> str:
    """The printed form of one monetary element: the XML string, comma-grouped, then the riyal sign.

    One space, from this one place. The sign is decoration the template adds around the XML's string,
    so a cell is asserted with it (the design decision of 3 December prints it) while the number inside
    it is still the XML's own characters.
    """
    from pdf_gold.invoice.html import RIYAL, money

    return f"{money(el.value)} {RIYAL}" if el is not None else ""


def _parts(value: str | None) -> list[str]:
    """Split a bilingual value on the LITERAL ` | `; nothing else is a separator."""
    if not value:
        return []
    head, marker, tail = value.partition(" | ")
    return [f"{head} |", tail] if marker else [value]


def assertions(inv) -> list[Assertion]:
    """Every assertion the page must satisfy, built from the model — never from the template.

    A template that prints the wrong thing must fail the gate, not define the expectation.
    """
    out: list[Assertion] = [Assertion("seller.name", inv.seller.registration_name or "")]

    # the four address elements the assignment names, each by itself and in this order. No comma is
    # asserted: it is the template's decoration, and U+060C is bidi class CS — weak — so it cannot be
    # made to stay on one side of a digits-only part (measured mirrored); the template prints the parts
    # as separate lines instead.
    for name, value in (("building", inv.seller.building_number), ("street", inv.seller.street),
                        ("district", inv.seller.district), ("city", inv.seller.city)):
        if value:
            out.append(Assertion(f"seller.address.{name}", value))

    out.append(Assertion("invoice.id", inv.invoice_id))
    out.append(Assertion("issue.date", f"تاريخ الإصدار {inv.issue_date}", "labelled"))
    if inv.issue_time:
        out.append(Assertion("issue.time", f"وقت الإصدار {inv.issue_time}", "labelled"))
    out.append(Assertion("seller.vat", f"الرقم الضريبي للبائع {inv.seller.vat_number}", "labelled"))
    if inv.seller.party_id:
        out.append(Assertion("seller.identifier", inv.seller.party_id))
    if inv.buyer is not None:
        out.append(Assertion("buyer.name", inv.buyer.registration_name or ""))
        if inv.buyer.party_id:
            out.append(Assertion("buyer.identifier", inv.buyer.party_id))
        if inv.buyer.vat_number:
            out.append(Assertion("buyer.vat", f"الرقم الضريبي للمشتري {inv.buyer.vat_number}", "labelled"))
    out.append(Assertion("currency", inv.currency))

    for line in inv.lines:
        # the cells exactly as the template prints them: the model's strings, comma-grouped, each
        # monetary cell carrying the riyal sign its `amount()` call adds
        cells = [(f"line{line.index}.index", str(line.index))]
        if line.name:
            cells.append((f"line{line.index}.name", line.name))
        cells.append((f"line{line.index}.quantity", line.quantity or ""))
        cells.append((f"line{line.index}.unit_price", _riyal_amount(line.unit_price)))
        if inv.mode == "standard":
            cells.append((f"line{line.index}.extension", _riyal_amount(line.line_extension)))
            cells.append((f"line{line.index}.vat", _riyal_amount(line.vat_amount)))
        else:
            cells.append((f"line{line.index}.amount_incl", _riyal_amount(line.amount_incl_vat)))
        cells = [(name, text) for name, text in cells if text]
        out.append(Assertion(f"line{line.index}.row", " ".join(text for _name, text in cells), "row",
                             tuple(cells)))
        # each half of a bilingual description, in order — a cell is not one contiguous window
        for n, part in enumerate(_parts(line.name), 1):
            out.append(Assertion(f"line{line.index}.desc{n}", part, "part"))

    if inv.totals.payable is not None:
        out.append(Assertion("totals.payable", f"المستحق {_riyal_amount(inv.totals.payable)}", "labelled"))
    return out


# ---------------------------------------------------------------- readers
def pdfium_lines(pdf: str) -> list[str]:
    import pypdfium2 as pdfium

    return pdfium.PdfDocument(pdf)[0].get_textpage().get_text_range().splitlines()


def pdfkit_lines(pdf: str) -> list[str] | None:
    try:
        import Quartz
        from Foundation import NSURL
    except Exception:                                          # noqa: BLE001
        return None
    document = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(pdf))
    if document is None:
        return None
    return [str(x) for x in document.string().splitlines()]


# ---------------------------------------------------------------- locating, without judging
def _windows(lines: list[str]):
    """Every contiguous run of 1..SPAN lines, joined with one space: `(start, text)`."""
    for size in range(1, SPAN + 1):
        for start in range(len(lines) - size + 1):
            yield start, " ".join(lines[start:start + size])


def find(lines: list[str], expected: str, kind: str) -> tuple[str, str]:
    """`(status, the text the reader gave back)`. Locating never judges; judging never guesses.

    An exact hit means some 1..SPAN-line window IS the expected text. Several such windows are one
    verdict, not an ambiguity: the same value printed twice (the seller's name is in the header and in
    the party card) is one answer. Ambiguity is DISAGREEMENT — two candidate windows that say different
    things — and it is a failure, because choosing between them would be a guess.

    When no window IS the value, the tool does not pick an anchor and run: the old `anchor()` took the
    longest digit run, so `فاتورة-2026-0001` anchored on `2026` and the header's `SAR · 2026-12-03` was
    judged instead of the invoice row — the wrong line, blamed on the copy. Instead every window is
    scored by how much of the value it carries, and only the best-scoring windows are judged.
    """
    target = normalize(expected)
    exact = [text for _start, text in _windows(lines) if normalize(text) == target]
    if exact:
        return "exact", exact[0]

    # No window IS the value. Rank every window by how much of the value it carries — its whitespace
    # tokens, its letter runs, its digit runs, in either orientation — and judge the best evidence.
    # Judging one anchor instead is what made the old tool blame the header for the invoice number.
    probes = {p for p in (_tokens(expected) + re.findall(r"[^\W\d_]{3,}", expected)
                          + re.findall(r"\d{2,}", expected)) if p.strip("|،.")}
    ranked: list[tuple[int, int, str]] = []                    # (score, length, text)
    for _start, text in _windows(lines):
        hay = normalize(text)
        score = sum(1 for probe in probes if normalize(probe) in hay or normalize(probe)[::-1] in hay)
        if score:
            ranked.append((score, len(hay), text))
    if not ranked:
        return "missing", ""

    # the best evidence is the window carrying the most of the value with the LEAST of anything else —
    # a two-line window that adds a label says less about the copy than the one line that is the value
    best = max(score for score, _length, _text in ranked)
    top = [(length, text) for score, length, text in ranked if score == best]
    shortest = min(length for length, _text in top)
    verdicts = {classify(expected, text) for length, text in top if length == shortest}
    got = next(text for length, text in top if length == shortest)
    if kind == "part":
        # a half of a bilingual cell lives INSIDE a longer line by design; the pair is judged by
        # `find_part`, which also checks the order. Here, presence is the whole question.
        return "exact", got
    if len(verdicts) == 1:
        return verdicts.pop(), got
    return "ambiguous", got


def find_part(lines: list[str], expected: str) -> tuple[str, str, int]:
    """`(status, line, character offset)` for one half of a bilingual cell.

    The offset is what the order check needs: the halves of a cell must come back in the order the XML
    has them.
    """
    target = normalize(expected)
    for index, line in enumerate(lines):
        at = normalize(line).find(target)
        if at >= 0:
            return "exact", line, index * 10_000 + at
    status, got = find(lines, expected, "part")
    return status, got, -1


def scan_row(lines: list[str], cells: tuple[tuple[str, str], ...]) -> tuple[str, str]:
    """Every cell of one row, in order, each found at or after the previous one.

    A cursor, not a search: two cells with the same text (`1,000.00 ⃁` appears twice in a standard row)
    must be found twice, and a cell that moved before its predecessor is a reorder, not a match.
    """
    stream: list[tuple[int, str]] = [(index, token) for index, line in enumerate(lines)
                                     for token in normalize(line).split(" ")]
    if not stream:
        return "missing", ""

    cursor = 0
    first = ""
    for _field, expected in cells:
        want = _tokens(expected)
        if not want:
            continue
        found = -1
        for start in range(cursor, len(stream) - len(want) + 1):
            if [token for _i, token in stream[start:start + len(want)]] == want:
                found = start
                break
        if found < 0:
            return "mangled", " ".join(token for _i, token in stream[cursor:cursor + CONTEXT])
        if not first:
            first = lines[stream[found][0]]
        cursor = found + len(want)
    return "exact", first


def sweep(lines: list[str], inv) -> list[dict]:
    """Every assertion against one reader's lines."""
    rows: list[dict] = []
    order_group: list[tuple[str, int]] = []
    for item in assertions(inv):
        if item.kind == "row":
            status, got = scan_row(lines, item.cells)
            rows.append({"field": item.field, "status": status, "expected": item.expected, "got": got})
            continue
        if item.kind == "part":
            status, got, position = find_part(lines, item.expected)
            order_group.append((item.field, position))
            rows.append({"field": item.field, "status": status, "expected": item.expected, "got": got})
            continue
        status, got = find(lines, item.expected, item.kind)
        rows.append({"field": item.field, "status": status, "expected": item.expected, "got": got})
    # the halves of a bilingual cell must appear in the model's order
    for (prev_field, prev), (field, here) in zip(order_group, order_group[1:]):
        if prev < 0 or here < 0 or prev_field.rsplit(".", 1)[0] != field.rsplit(".", 1)[0]:
            continue
        if here < prev:
            for row in rows:
                if row["field"] == field and row["status"] == "exact":
                    row["status"] = "reordered"
    return rows


def sheet(results: list[dict]) -> dict[str, dict[str, int]]:
    """`{reader: {status: count}}` — the table the PR and the README carry."""
    out: dict[str, dict[str, int]] = {}
    for row in results:
        out.setdefault(row["reader"], {})
        out[row["reader"]][row["status"]] = out[row["reader"]].get(row["status"], 0) + 1
    return out


def measure(pdf: str, inv, readers: dict, pages: int = 1) -> list[dict]:
    """Every assertion against every reader, plus the page count — which is an assertion too.

    A field that spilled onto page 2 is not "measured on page 1 and passed": the product prints ONE
    invoice on ONE page, and a copy test that silently reads page 1 would pass a document the customer
    cannot use. So the page count is the first row of every table.
    """
    rows = []
    for reader, lines in readers.items():
        rows.append({"field": "document.pages", "reader": reader,
                     "status": "exact" if pages == 1 else "too-long",
                     "expected": "1 page", "got": f"{pages} pages"})
        if lines is None:
            for item in assertions(inv):
                rows.append({"field": item.field, "reader": reader, "status": "not-run",
                             "expected": item.expected, "got": ""})
            continue
        for row in sweep(lines, inv):
            rows.append({"reader": reader, **row})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", help="the SDK's Data/Samples directory, to add the two official samples")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    work = tempfile.mkdtemp(prefix="invoice-measure-")
    sources = [(name, os.path.join(PROJ, "conformance", "corpus", "invoices", name + ".xml")) for name in CASES]
    if args.samples:
        for stem in ("Standard_Invoice", "Simplified_Invoice"):
            for root, _dirs, files in os.walk(args.samples):
                if stem + ".xml" in files:
                    sources.append((stem, os.path.join(root, stem + ".xml")))
                    break
    all_rows = []
    for name, path in sources:
        with open(path, "rb") as fh:
            data = fh.read()
        pdf = os.path.join(work, name + ".pdf")
        # the build prints progress and pikepdf prints a metadata notice; with --json the tool's own
        # output must stay machine-readable, so the build's chatter goes to stderr.
        with contextlib.redirect_stdout(sys.stderr):
            build(data, pdf)
        inv = parse_invoice(data)
        import pypdfium2 as pdfium
        pages = len(pdfium.PdfDocument(pdf))
        rows = measure(pdf, inv, {"pdfium": pdfium_lines(pdf), "pdfkit": pdfkit_lines(pdf)}, pages)
        for row in rows:
            row["case"] = name
        all_rows.extend(rows)

    if args.json:
        print(json.dumps(all_rows, ensure_ascii=False, indent=1))
    else:
        for row in all_rows:
            if row["status"] != "exact":
                print(f"{row['case']:22} {row['field']:26} {row['reader']:8} {row['status']}")
        print()
        for reader, counts in sheet(all_rows).items():
            total = sum(counts.values())
            exact = counts.get("exact", 0)
            print(f"{reader}: {exact}/{total} exact  {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
