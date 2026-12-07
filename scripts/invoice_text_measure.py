"""Field-by-field text measurement: what the XML says, and what each reader copies.

Two readers, because they disagree and the difference is the product:
  · PDFium  — what the CI gate can see, and what most viewers use;
  · PDFKit  — what Preview uses on macOS, i.e. the owner's own eye.

THE UNIT OF ASSERTION IS ONE PRINTED XML ELEMENT, not a string the template composed:

    value     one element's printed text               `فاتورة-2026-0001`
    labelled  a label the template prints, and one element  `المستحق 1,150.00 ⃁`
    row       every cell of one line, in order         index, name, quantity, amounts…
    block     a run of elements the card prints on one or more lines, in order
              `1234، شارع…، حي…، الرياض | Riyadh، 12345، SA`

`block` is the unit for the party card's address: six XML elements joined by `،` on ONE printed line that
wraps onto two or three, so the assertion is not "each part appears" (six parts in the wrong order are a
different address) and not "one line carries them" (the card's width forbids it) but "the six appear
consecutively, in order, inside one window of at most `SPAN` consecutive lines".

`row` is checked CELL BY CELL, in order, and the window must TILE: its tokens, in order, are exactly
the cells' tokens and no others. The two readers do not agree on what a line is — PDFium joins every
cell that shares a baseline into one line, PDFKit reports each cell on its own line — so the window is
counted in lines, never assumed to be one. Tiling is what stops a row from satisfying itself from the
totals printed below it; a repeated value (`1,000.00 ⃁` twice in one standard row) must appear twice.

`normalize` drops format controls (Cf: U+2060, U+200B, LRM/RLM/ALM) and COLLAPSES any whitespace run
to one space — it never deletes whitespace. Deleting it was the old tool's defect: two words glued
together passed, because the comparison could not see the gap that was missing.

    python3 scripts/invoice_text_measure.py                 # the nineteen accepted cases
    python3 scripts/invoice_text_measure.py --samples DIR   # also the authority's six samples
                                                            # (two invoices and four 381/383 notes)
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

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

from pdf_gold.invoice.html import ADDRESS_LABEL  # noqa: E402
from pdf_gold.invoice.parse import parse_invoice  # noqa: E402
from pdf_gold.invoice.render import build  # noqa: E402

CASES = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding", "standard-latin-id",
         "standard-no-crn",
         # F3a — the five notes. Their pages carry three assertions an invoice's does not: the title
         # (`BT-3`'s rule), the type row, and the two rows `BT-25`/`KSA-10` exist for. The last one is
         # the Latin-led shape (reason and item name start in Latin), the shape PDFKit hands back swapped.
         "standard-credit-note", "standard-debit-note",
         "simplified-credit-note", "simplified-debit-note", "standard-credit-note-latin",
         # F3b — the multi-page corpus. Their EXPECTED page counts are DECLARED in `EXPECTED_PAGES`
         # below (measured once on Chrome 157 with the shipped template, then pinned): a template change
         # that repaginates must fail the gate and be re-declared, not silently re-measured.
         "standard-multipage", "simplified-multipage",
         "standard-credit-note-multipage", "standard-wrapped-multipage", "standard-multipage-60",
         # F3c — 386 in both subtypes and self-billing as 388 + KSA-2 position 7 = 1. The title is the
         # measured difference: these are the documents a regression to the generic 388 title would fail.
         "standard-prepayment", "simplified-prepayment", "standard-self-billed"]

#: `stem -> pages` for the documents whose count is NOT one. DECLARED, not derived from the build: the
#: gate must fail when the paper repaginates, and a number read from the file it judges cannot do that.
#: A case absent from this table is expected to be one page — including every authority sample, so an
#: accidental second page there is `too-long`, exactly as it was before F3b.
EXPECTED_PAGES = {
    "standard-multipage": 2,
    "simplified-multipage": 2,
    "standard-credit-note-multipage": 2,
    "standard-wrapped-multipage": 2,
    "standard-multipage-60": 3,
}

#: The authority's own samples the `--samples` run adds: two invoices and the four notes. A note sample
#: is measured for the same reason an invoice one is — the SDK's bytes are the shape a real issuer
#: sends, and a reason written by the authority is longer than any fixture's.
SAMPLE_STEMS = ("Standard_Invoice", "Simplified_Invoice",
                "Standard_Credit_Note", "Standard_Debit_Note",
                "Simplified_Credit_Note", "Simplified_Debit_Note")

#: A field may span this many visual lines (a bilingual value is two, a wrapped address at most three).
SPAN = 3

#: The label the party card prints before its address — the block's identity. Imported from the template
#: that prints it, never re-typed here: a rename must break one named check, not ninety silent cells. The
#: page header prints the same four elements under the logo with no label at all, which is why a window can
#: only be a card's block when this label is on it or on the line immediately before it.
BLOCK_LABELS = (ADDRESS_LABEL,)
#: What may follow the label inside its own cell in a bilingual build (`العنوان | Address`). One definition,
#: here, next to the label it belongs to — not a literal inside the matcher.
BILINGUAL_SUFFIX = {"address"}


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
    if want in have:
        # the value is there and something else came with it — a neighbouring label, another cell. That
        # is a WINDOW fault and it is named as one: `mangled` is kept for letters that changed, which is
        # what the assignment means by an actual defect in the characters.
        return "extra-text"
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
# ONE definition, in the package: the certificate and the gate read it too (`pdf_gold.invoice.expected`).
from pdf_gold.invoice.expected import assertions  # noqa: E402


# ---------------------------------------------------------------- readers
def _quartz_version() -> str:
    """The PDFKit version the reader reports, in the same shape `conformance/ratchet.json` floors under."""
    try:
        from conformance.readers import pdfkit as _pdfkit_reader
        return _pdfkit_reader.version().replace("PDFKit ", "")
    except Exception as exc:                                   # noqa: BLE001
        return f"(unknown: {exc})"


def _pdfium_version() -> str:
    """The PDFium build string pypdfium2 links, so a differing reader is visible in the log."""
    try:
        import pypdfium2 as _pdfium
        for name in ("PV_PDFIUM_VERSION", "PDFIUM_INFO", "V_PYPDFIUM2"):
            value = getattr(_pdfium, name, None)
            if value:
                return str(value)
        from importlib.metadata import version as _dist_version
        return f"pypdfium2 {_dist_version('pypdfium2')}"
    except Exception as exc:                                   # noqa: BLE001
        return f"(unknown: {exc})"


#: The line that stands between two pages in `flatten()`. It is not text a reader can return, and a
#: token window that contains it cannot equal a printed value — so a window can never be built out of
#: two pages. Without it, page 1's last line and page 2's first line joined and a split field could be
#: reassembled and called `exact`.
PAGE_BREAK = "\x00PAGE\x00"


def flatten(pages: list[str]) -> list[str]:
    """Page texts -> one line list that CANNOT produce a window across a page break."""
    lines: list[str] = []
    for index, page in enumerate(pages):
        if index:
            lines.append(PAGE_BREAK)
        lines.extend(page.splitlines())
    return lines


def pdfium_page_texts(pdf: str) -> list[str]:
    """Every page, in order — the ONE PDFium page reader the measurer and the gates share."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(pdf)
    return [document[index].get_textpage().get_text_range() for index in range(len(document))]


def pdfium_pages(pdf: str) -> list[list[str]]:
    """Every page as its own line list — what `measure()` needs to sweep page by page."""
    return [text.splitlines() for text in pdfium_page_texts(pdf)]


def pdfium_lines(pdf: str) -> list[str]:
    """Every page, in order — one line list for the whole document, with page breaks marked."""
    return flatten(pdfium_page_texts(pdf))


def pdfkit_page_texts(pdf: str) -> list[str] | None:
    """PDFKit, page by page — `document.string()` merges the pages and a page-level claim needs pages."""
    try:
        import Quartz
        from Foundation import NSURL
    except Exception:                                          # noqa: BLE001
        return None
    document = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(pdf))
    if document is None:
        return None
    method = getattr(document, "pageAtIndex_", None) or getattr(document, "pageAt_", None)
    return [str(method(index).string()) for index in range(document.pageCount())]


def pdfkit_pages(pdf: str) -> list[list[str]] | None:
    pages = pdfkit_page_texts(pdf)
    return None if pages is None else [text.splitlines() for text in pages]


def pdfkit_lines(pdf: str) -> list[str] | None:
    pages = pdfkit_page_texts(pdf)
    return None if pages is None else flatten(pages)


# ---------------------------------------------------------------- locating, without judging
def _windows(lines: list[str]):
    """Every contiguous run of 1..SPAN lines, joined with one space: `(start, text)`."""
    for size in range(1, SPAN + 1):
        for start in range(len(lines) - size + 1):
            yield start, " ".join(lines[start:start + size])


def locate(lines: list[str], expected: str, times: int = 1) -> tuple[str, str, int]:
    """`(status, the text the reader gave back, the line it starts on)`. Locating never judges.

    The assignment's one-window rule (§3, «تحديد الموضع») governs the ANCHOR — the thing that locates a
    row or a value's position — because a wrong anchor makes every verdict that follows meaningless. It
    is enforced in `scan_row`, where the row's first line must be found once.

    For a VALUE, `times` is how many places the design prints it, and EVERY one of them must be exact.
    The seller's name is printed twice (header and party card); on the authority's sample the card's copy
    had lost the space between two words (`بأقصىسرعة`) and reading the header alone certified it — the
    "it exists somewhere on the page" failure the assignment forbids. A value the design prints once has
    `times=1`, and a second identical copy is not required to be absent: `الرياض | Riyadh` is printed in
    both party cards when both parties are in Riyadh, and that is the layout's own repetition.

    When no window IS the value, every window is scored by how much of the value it carries (whitespace
    tokens, letter runs, digit runs, either orientation) and only the best-scoring, shortest windows are
    judged. Judging a single anchor instead is what made the old tool blame the header for the invoice
    number: it anchored on `2026` and measured `SAR · 2026-12-03`.
    """
    target = normalize(expected)
    exact = [(start, text) for start, text in _windows(lines) if normalize(text) == target]
    if exact and len(exact) >= times:
        return "exact", exact[0][1], exact[0][0]

    probes = {p for p in (_tokens(expected) + re.findall(r"[^\W\d_]{3,}", expected)
                          + re.findall(r"\d{2,}", expected)) if p.strip("|،.")}
    ranked: list[tuple[int, int, int, str]] = []               # (score, length, start, text)
    for start, text in _windows(lines):
        hay = normalize(text)
        score = sum(1 for probe in probes if normalize(probe) in hay or normalize(probe)[::-1] in hay)
        if score:
            ranked.append((score, len(hay), start, text))
    if not ranked:
        return "missing", "", -1

    # the best evidence is the window carrying the most of the value with the LEAST of anything else —
    # a two-line window that adds a label says less about the copy than the one line that is the value
    best = max(score for score, _length, _start, _text in ranked)
    top = [(length, start, text) for score, length, start, text in ranked if score == best]
    shortest = min(length for length, _start, _text in top)
    final = [(start, text) for length, start, text in top if length == shortest]
    verdicts = {classify(expected, text) for _start, text in final}
    if len(verdicts) > 1:
        return "ambiguous", final[0][1], final[0][0]
    return verdicts.pop(), final[0][1], final[0][0]


def find_in_block(lines: list[str], values: list[str], span: int = SPAN) -> tuple[str, str]:
    """The elements of one BLOCK — a party card's address — in order, across the 1..span lines it wraps to.

    A block, not a line: the card prints its six address elements joined by `،`, and at the card's width
    they wrap onto two or three lines (measured: three, on every corpus document, in both readers). So the
    unit of assertion is the block, and the block is DEFINED as the shortest window of 1..span consecutive
    lines that carries the elements CONSECUTIVELY, in order — each element starting exactly where the
    previous one ended.

    Consecutiveness is what stops a window from borrowing: the header prints the first four elements and
    ends on the city, while the card's block opens on the building number, so a window covering both
    cannot reach the postal code without walking back through the first element. Nothing outside the
    matched token span is asserted, so a label the reader put on the same line is not an address error.

    The commas are the template's decoration — U+060C is bidi class CS, so it lands on whichever side the
    line's direction puts it — and they are stripped from both sides before comparing, so what is
    compared is the words themselves.
    """
    def bare(tokens: list[str]) -> list[str]:
        return [token.strip("،,.|") for token in tokens if token.strip("،,.|")]

    def hit(have: list[str], want: list[str], at: int) -> int:
        return at if want and have[at:at + len(want)] == want else -1

    def label_only(tokens: list[str]) -> bool:
        """A prefix that may precede the block on its first line: a short tag, never a value.

        Three tokens at most and not one digit: `العنوان` and `العنوان | Address` pass, `فاتورة ضريبية |
        Tax Invoice` (five tokens) does not. This is what makes borrowing a NEIGHBOURING block impossible:
        the window may start before the block only across a tag, never across another line's content.
        """
        return len(tokens) <= 3 and not any(ch.isdigit() for token in tokens for ch in token)

    wanted = [bare(_tokens(value)) for value in values if _tokens(value)]
    if not wanted:
        return "missing", ""
    windows = [(start, size, " ".join(lines[start:start + size]),
                bare(_tokens(" ".join(lines[start:start + size]))))
               for size in range(1, span + 1) for start in range(len(lines) - size + 1)]

    def labelled(start: int, size: int) -> bool:
        """The block is the one the CARD labels — that is the block's identity, and it is in the text.

        `_party` prints the address as a labelled row (`<dt>العنوان</dt>`); the page header prints the same
        building/street/district/city under the logo with no label at all (`html.render`). Requiring the
        label on the window or on the line immediately before it is what makes four-from-the-header plus
        two-from-the-card impossible: a seat built that window and `find_in_block` returned `exact`, because
        the four elements really do precede the two. With the label, the same window returns `extra-text`.
        """
        # The label is the CELL (`<dt>العنوان</dt>`), so the line may end with it — or CONTINUE into the
        # address when a reader merged the two cells. What it may not do is continue into a HEADING: the
        # token after the label must be part of the address being asserted (or the bilingual `Address`).
        # `العنوان الوطني 2322 …` fails that test; `العنوان 2322 …` and `العنوان: 2322 …` pass it.
        # `ADDRESS_LABEL` and `BILINGUAL_SUFFIX` are consumed, never restated: a constant nobody reads looks
        # like the owner of a rule while the rule lives somewhere else, and a re-typed label survives a rename.
        suffix = {ADDRESS_LABEL} | BILINGUAL_SUFFIX
        wanted_tokens = {token.lower() for value in wanted for token in bare(value)}

        def cells(text: str) -> list[str]:
            """The line as label-sized cells: split on spaces AND on a colon that has no space after it."""
            return [part.strip("،,.|:") for chunk in _tokens(text) for part in chunk.split(":") if part.strip("،,.|:")]

        for offset in range(max(0, start - 1), start + size):
            tokens = cells(lines[offset])
            for label in BLOCK_LABELS:
                if label not in tokens:
                    continue
                rest = tokens[tokens.index(label) + 1:]
                if not rest or rest[0].lower() in suffix:
                    return True
                if any(token.lower() in wanted_tokens for token in bare([rest[0]])):
                    return True

    for start, size, raw, have in windows:                  # (a) consecutive, in order — the assertion
        if not labelled(start, size):
            continue
        for first in range(len(have)):
            if first and not label_only(have[:first]):
                break                                        # the block starts later: this window spans two
            if hit(have, wanted[0], first) < 0:
                continue
            cursor = first + len(wanted[0])
            for want in wanted[1:]:
                if hit(have, want, cursor) < 0:
                    break
                cursor += len(want)
            else:
                return "exact", raw
    for _start, _size, raw, have in windows:                # (b) in order, with something in between
        cursor = 0
        for want in wanted:
            at = next((i for i in range(cursor, len(have)) if hit(have, want, i) >= 0), -1)
            if at < 0:
                break
            cursor = at + len(want)
        else:
            return "extra-text", raw
    # (c) and (d) compare TOKENS, not substrings. `token in other` was substring containment and it
    # collapsed two different failures into `reordered`: a country printed `SAR` instead of `SA` passed as
    # `SA` ⊂ `SAR`, and a postal `23333` found inside a total `123333` passed the same way — and `reordered`
    # is exactly the class the address fields declare, so the gate would have blessed both.
    for _start, _size, raw, have in windows:                # (c) all present, wrong order
        if all(all(token in have for token in want) for want in wanted):
            return "reordered", raw
    page = bare(_tokens(" ".join(lines)))                    # (d) letters changed, or the block is scattered
    if all(all(token in page for token in want) for want in wanted):
        return "mangled", ""
    return "missing", ""


def find(lines: list[str], expected: str, times: int = 1) -> tuple[str, str]:
    status, got, _start = locate(lines, expected, times)
    return status, got


def scan_row(lines: list[str], cells: tuple[tuple[str, str], ...]) -> tuple[str, str]:
    """Every cell of ONE row, in order — and the window must be EXACTLY those cells, nothing else.

    The row is anchored by its first cell and the window grows one line at a time until the last cell
    is found. Then the window must TILE: its tokens, in order, are the cells' tokens and no others. That
    is the guard that a growing window cannot borrow. The totals printed below the table repeat the same
    amounts in the same order, so a subsequence scan (the old tool's page-wide cursor) satisfied a row
    whose VAT cell printed `0.00` from the totals line; a tiled window cannot, because `الإجمالي` and
    `الضريبة` are tokens no cell claims.

    The two readers disagree on the shape of a row — PDFium joins every cell that shares a baseline,
    PDFKit gives each cell its own line — so the window is measured in lines, not assumed to be one.
    """
    wants = [tokens for _field, text in cells if (tokens := _tokens(text))]
    if not wants:
        return "missing", ""
    first = wants[0]
    anchors = [i for i, line in enumerate(lines) if _tokens(line)[:len(first)] == first]
    if not anchors:
        return "missing", normalize(cells[0][1]) if cells else ""
    if len(anchors) > 1:
        # the row's first cell must locate ONE line: two lines beginning with the same index is the
        # ambiguity the assignment makes a failure, and taking either would be a guess.
        return "ambiguous", lines[anchors[0]]

    anchor = anchors[0]
    for size in range(1, max(SPAN, len(wants) + 2) + 1):
        if anchor + size > len(lines):
            break
        stream = [token for chunk in lines[anchor:anchor + size] for token in _tokens(chunk)]
        cursor = 0
        for want in wants:
            if stream[cursor:cursor + len(want)] != want:
                cursor = -1
                break
            cursor += len(want)
        if cursor == len(stream):            # every token claimed by a cell, in the cells' order
            return "exact", " ".join(lines[anchor:anchor + size])

    # no window tiles. Name what actually happened: a cell that is on the page but out of place is a
    # reorder, a cell that is nowhere is missing, and a cell whose LETTERS changed is mangled — the last
    # one by comparing the best-scoring window against the cell it should carry.
    page = normalize(" ".join(lines))
    absent = [text for _field, text in cells if _tokens(text) and normalize(text) not in page]
    if absent:
        near = [line for line in lines if normalize(absent[0])[:3] and normalize(absent[0])[:3] in normalize(line)]
        if near:
            return "mangled", normalize(near[0])
        return "missing", absent[0]
    return "reordered", ""


def sweep(lines: list[str], inv) -> list[dict]:
    """Every assertion against one reader's lines.

    The `sub` assertions are judged ONE PARTY CARD AT A TIME: the six elements of a card are one block (see
    `find_in_block`), and the seller's block and the buyer's block are two different blocks — a single window
    over both would never match, and a measurement that asked for one would report every address as broken
    (measured: 42/42 `mangled` on both cards before this split).
    """
    rows: list[dict] = []
    items = assertions(inv)
    groups: dict[str, list] = {}
    for item in items:
        if item.kind == "sub":
            groups.setdefault(item.field.split(".")[0], []).append(item)     # `seller`, `buyer`
    judged = {item.field for group in groups.values() for item in group}
    for item in items:
        if item.field in judged:
            continue                      # judged as its card's block, below
        if item.kind == "row":
            status, got = scan_row(lines, item.cells)
        else:
            status, got = find(lines, item.expected, item.times)
        rows.append({"field": item.field, "status": status, "expected": item.expected, "got": got})
    for group in groups.values():
        if len(group) > 1:
            status, got = find_in_block(lines, [item.expected for item in group])
        else:
            status, got = find_in_block(lines, [group[0].expected])
        for item in group:
            rows.append({"field": item.field, "status": status, "expected": item.expected, "got": got})
    return rows


def sheet(results: list[dict]) -> dict[str, dict[str, int]]:
    """`{reader: {status: count}}` — the table the PR and the README carry.

    A reader that could not run is not a reader that failed: `not-run` is left out of the denominator,
    because a ratio whose numerator and denominator both come from a reader that never opened the file
    would read as a measurement it did not earn.
    """
    out: dict[str, dict[str, int]] = {}
    for row in results:
        if row["status"] == "not-run":
            continue
        out.setdefault(row["reader"], {})
        out[row["reader"]][row["status"]] = out[row["reader"]].get(row["status"], 0) + 1
    return out


def measure(pdf: str, inv, readers: dict, expected_pages: int = 1) -> list[dict]:
    """Every assertion against every reader, plus the page count — which is an assertion too.

    The count is read from the file that was measured, not passed in: a caller who mistypes it would
    otherwise certify a two-page invoice as one page. A field that spilled onto page 2 is not
    "measured on page 1 and passed".

    `expected_pages` defaults to ONE — the single-page documents and the six authority samples keep the
    original rule, so a second page appearing where the design says one is `too-long`, not a silently
    accepted wider table. A multi-page corpus case passes its DECLARED count (`EXPECTED_PAGES`).
    """
    import pypdfium2 as pdfium

    pages = len(pdfium.PdfDocument(pdf))
    if pages == expected_pages:
        verdict = "exact"
    elif pages > expected_pages:
        verdict = "too-long"
    else:
        verdict = "short"
    rows = []
    for reader, lines in readers.items():
        if lines is None:
            # the reader never opened the file: it contributes NO rows, so `sheet()` cannot show it as a
            # score. A `document.pages` row for a reader that read nothing was a 1/1 perfect score.
            continue
        rows.append({"field": "document.pages", "reader": reader, "status": verdict,
                     "expected": f"{expected_pages} page(s)", "got": f"{pages} page(s)"})
        if lines and isinstance(lines[0], list):
            # PAGE-AWARE: each page is a separate world. Exact on any one page wins; otherwise the first
            # non-exact status stands. A window can no longer straddle a page boundary.
            per_field: dict[str, dict] = {}
            order: list[str] = []
            for page in lines:
                for row in sweep(page, inv):
                    field = row["field"]
                    if field not in per_field:
                        order.append(field)
                        per_field[field] = row
                    elif row["status"] == "exact":
                        per_field[field] = row
            for field in order:
                rows.append({"reader": reader, **per_field[field]})
            continue
        for row in sweep(lines, inv):
            rows.append({"reader": reader, **row})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", help="the SDK's Data/Samples directory, to add the six official samples")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    work = tempfile.mkdtemp(prefix="invoice-measure-")
    sources = [(name, os.path.join(PROJ, "conformance", "corpus", "invoices", name + ".xml")) for name in CASES]
    if args.samples:
        for stem in SAMPLE_STEMS:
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
        rows = measure(pdf, inv, {"pdfium": pdfium_pages(pdf), "pdfkit": pdfkit_pages(pdf)},
                       expected_pages=EXPECTED_PAGES.get(name, 1))
        for row in rows:
            row["case"] = name
        all_rows.extend(rows)

    if args.json:
        print(json.dumps(all_rows, ensure_ascii=False, indent=1))
        # THE SNAPSHOT DOES NOT CARRY ITS OWN PROVENANCE. `after.json` is a list of rows, and the README
        # quotes a PDFKit version with it; a list cannot say which reader produced it, so the command says
        # it on stderr — a reader who pipes the JSON into a file still sees the line in their terminal, and
        # `invoice_copy_table.py` keeps reading a plain list.
        print(f"# PDFKit {_quartz_version()} · PDFium {_pdfium_version()}", file=sys.stderr)
    else:
        for row in all_rows:
            if row["status"] != "exact":
                print(f"{row['case']:22} {row['field']:26} {row['reader']:8} {row['status']}")
        print()
        ran = {row["reader"] for row in all_rows}
        for missing in [name for name in ("pdfium", "pdfkit") if name not in ran]:
            print(f"{missing}: NOT RUN on this host — no ratio, because it never opened the file")
        for reader, counts in sheet(all_rows).items():
            total = sum(counts.values())
            exact = counts.get("exact", 0)
            print(f"{reader}: {exact}/{total} exact  {counts}")
        print(f"# PDFKit {_quartz_version()} · PDFium {_pdfium_version()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
