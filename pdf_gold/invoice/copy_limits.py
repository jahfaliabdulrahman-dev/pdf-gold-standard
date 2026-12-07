"""The copy limits we have MEASURED, declared one field at a time.

`scripts/invoice_text_measure.py` compares every printed XML element with what each reader hands back,
and names the difference (`reordered`, `reversed-words`, `reversed-groups`, `missing`, `mangled`,
`extra-text`).

A limit is only legitimate once it is named here. The gate fails on any failing field this list does not
carry, and it fails on a line this list carries that no longer fails — a stale excuse is as bad as a
hidden one. `reader` is one of `pdfium` (Chrome, Edge, Android — and what CI can see) or `pdfkit`
(Preview on macOS and iOS).

**Why these and not a template change.** The page's SHAPE is the owner's: one visible line per value, the
facts as label/value rows. (F3b retired the one-page cap; a long invoice now continues on another page,
and `line*.row` declares every row of it.) A bilingual value on one line is a line with two strong
directions, and PDFium decides one direction per line by COUNTING segments (`core/fxcrt/fx_bidi.cpp`,
`nR2L > nL2R`, then the whole segment list is reversed at `:104`) — so the outcome depends on the line,
not on the value's markup. The measurement below is what that costs: every field that still copies wrong
is listed here instead of being hidden behind a re-shaped page.

The reader defect behind the two mixed-line classes is filed with Chromium:
<https://issues.chromium.org/issues/593531962> — "Two or more LTR segments on an RTL-majority line, OR
`nR2L <= nL2R` on an RTL line", with a Chrome-only minimal repro and PDFKit/poppler as the counter-witness.
The issue is a REPORT, not a fix: these limits stand until PDFium changes, and the gate re-measures them
on every build.
"""
from __future__ import annotations

import re
from fnmatch import fnmatchcase

from .format import first_strong_is_latin, halves, is_mixed_identifier

#: Filled from `scripts/invoice_text_measure.py`, one entry per (reader, field, class) that really fails.
#:
#: The numbers are the 22-document run the README carries (16 corpus + 6 authority samples). `when` says
#: which documents the limit is about, so a certificate never prints a limit for a value it was not
#: measured on: `always` is used only for fields that failed on EVERY document that printed them.
#: `scope` says where the class was OBSERVED: `corpus` entries are the ones the gate can re-measure and
#: must see again, `samples` entries were seen only on the authority's six samples — the gate does not see
#: those, so it must not claim to have checked them (that caveat is printed in the README, not hidden).
DECLARED_LIMITS: list[dict[str, str]] = [
    # ---- PDFium, observed on the sixteen corpus documents (the gate's own set)
    {"reader": "pdfium", "field": "seller.name", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.name", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "currency", "got_class": "reversed-words", "when": "always", "scope": "corpus"},
    # EVERY invoice number copies wrong in PDFium, Latin ones included: `INV-2026-001` came back
    # `-2026-001INV` on `standard-latin-id`. The predicate said `bilingual-or-mixed`, so the certificate
    # stayed silent for exactly the documents that fail — a hidden footnote. It is `always` now, and the
    # gate refuses a declaration whose `when` does not cover the document it is failing on.
    {"reader": "pdfium", "field": "invoice.id", "got_class": "mangled", "when": "always", "scope": "corpus"},
    # The row's cells are now separated by real spaces (0041e93 repaired the space the span had renamed), so
    # the failure is no longer a reflow of glued tokens: the whole row comes back MIRRORED (the R segment count
    # wins on that line, `fx_bidi.cpp:102-106` reverses the segment list once), and a mirrored row cannot be
    # tiled by a token window at all — the classifier names that `missing`. Measured at F2d on the eight
    # documents of that run: `mangled` 6/6 before the space repair, `missing` 6/6 after it, and the authority's
    # two samples (a shorter row) copied exactly. F3a widened the run to sixteen: the corpus documents all
    # come back `missing`, and so do the authority's FOUR NOTES — their rows are the same mirrored block, and
    # this declaration names it for them too (`bilingual-line` is true of every row that carries two scripts
    # across a `|`). The two authority INVOICES still copy exactly. `scope: corpus` stays because the gate only
    # re-measures the corpus; the samples' rows are named in the README rather than claimed as checked here.
    #
    # F3b — A PATTERN, NOT ONE ROW, AND THE PREDICATE IS THE ROW'S OWN. A multi-page invoice carries
    # `line1.row … lineN.row`; declaring only `line1.row` left every later row undeclared. `line*.row`
    # matches each of them, and `predicate_value` hands the predicate THAT row's own name — a bilingual
    # row on page 1 must not excuse a clean Arabic row on page 2 whose letters the reader mangled for a
    # different reason. A row the predicate does not cover is an undeclared failure, by design.
    #
    # TWO CLASSES, because the reader's row failure has two measured shapes and both are declared by
    # their own case: a one-line bilingual row comes back MIRRORED (`missing`: the twelve/ten/sixty-row
    # fixtures), and a bilingual row whose description WRAPS onto three lines comes back `mangled`
    # (`standard-wrapped-multipage`). PDFKit copies both exactly — no PDFKit row limit for these shapes.
    # A class no corpus document shows would be refused as stale, so `reordered` is NOT declared here.
    {"reader": "pdfium", "field": "line*.row", "got_class": "missing", "when": "bilingual-line", "scope": "corpus"},
    {"reader": "pdfium", "field": "line*.row", "got_class": "mangled", "when": "bilingual-line", "scope": "corpus"},
    # THE ADDRESS IS ONE BLOCK: six elements joined by `،` that wrap onto two or three lines in the card.
    # PDFium reverses the block (the R segment count wins on the tail's line, `fx_bidi.cpp:89-91`) while the
    # hyphenated Latin halves inside it keep their own order, so all six elements come back in the wrong
    # place at once — measured on all eight documents, the two authority samples included, and the class is
    # `reordered` on every one of them (`docs/invoice/f2d/after.json`). ONE declaration per element, `always`,
    # because the samples show the same class: the earlier split into `mangled` (corpus) + `reordered`
    # (samples) was two names for one measurement.
    {"reader": "pdfium", "field": "seller.address.building", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.street", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.district", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.city", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.postal", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "seller.address.country", "got_class": "reordered", "when": "always", "scope": "corpus"},
    # THE BUYER'S CARD carries the same run in a narrower column, so the same defect: measured
    # `reordered` on all seven documents whose buyer has an address (the authority's `Simplified_Invoice`
    # prints no buyer address, so no assertion and no limit). PDFKit copies all six exactly — no entry.
    {"reader": "pdfium", "field": "buyer.address.building", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.address.street", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.address.district", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.address.city", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.address.postal", "got_class": "reordered", "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "buyer.address.country", "got_class": "reordered", "when": "always", "scope": "corpus"},
    # PDFKit HAS NO ADDRESS LIMIT ANY MORE. It read the tail in visual order (`SA ،12345 ،Riyadh`) until
    # F2D planted one RLM at each edge of the run (`fix_text_layer.direction_marks`, `tail_extents`); it now
    # copies all six elements exactly on every document of the F3b run — `docs/invoice/f3b/after.json`
    # (the file carries 668 assertions per reader: 22 documents, every printed value once).
    # An entry here would be a stale excuse, and the gate refuses one — against a LIVE PDFKit measurement of
    # the documents that run just built (`test_invoice_gates.py` measures the sixteen corpus documents on every
    # run — the SIXTEEN corpus documents, notes included; the runner's macOS carries PDFKit, and
    # `requirements.txt` installs pyobjc-framework-Quartz on darwin), with the committed `after.json` kept as
    # the published table. That table is a `PDFKit 27.2.1`
    # reading: on 15.8.2 the reader itself inserts spaces inside Arabic words and prints the address label
    # between the address's own lines, so the gate demands the tails' logical order there instead of `exact`
    # (`test_invoice_gates.py`, the versioned verdict, and `run 47614071788` for the literal evidence).
    # the label carries a parenthesised code (`الرقم الموحد (700)`): in an RTL line the brackets mirror,
    # so the label comes back as `)700(`. Only that label — a CRN or a licence label has no brackets.
    {"reader": "pdfium", "field": "seller.identifier", "got_class": "reordered",
     "when": "parenthesised-scheme", "scope": "corpus"},
    # ---- seen on the authority's samples and not re-measurable by the gate: the same field, a different
    # defect on that page (the samples print bigger line rows, so the mirror lands in groups rather than on
    # the whole row). Six samples: the two invoices and the four notes.
    {"reader": "pdfium", "field": "invoice.id", "got_class": "reversed-groups",
     "when": "always", "scope": "samples"},
    # ---- F3a: the two rows a note adds ----------------------------------------------------------
    # `BT-25` is printed as an LTR-isolated identifier, so it inherits the invoice number's classes —
    # PDFium hands it back reordered on the five corpus notes and reversed by group on the four official
    # ones, while PDFKit copies it exactly on all nine (measured: 9/9 `exact`).
    {"reader": "pdfium", "field": "billing.reference", "got_class": "reordered",
     "when": "always", "scope": "corpus"},
    {"reader": "pdfium", "field": "billing.reference", "got_class": "reversed-groups",
     "when": "always", "scope": "samples"},
    # `KSA-10` is free text. PDFium reorders its halves on every note (9/9). PDFKit copies it exactly when
    # the value starts with Arabic — the four corpus notes, and any issuer who writes the reason in Arabic
    # first — and hands the halves back in the other order when it starts with a Latin run, which is how
    # the authority wrote all four of its samples (`In case of goods or services refund | …`) and how the
    # corpus's `standard-credit-note-latin` is written. That case exists so this limit is re-measured by
    # the gate on every run (`scope: corpus`) instead of resting on the samples alone.
    {"reader": "pdfium", "field": "note.reason", "got_class": "reordered",
     "when": "always", "scope": "corpus"},
    {"reader": "pdfkit", "field": "note.reason", "got_class": "reordered",
     "when": "latin-led-reason", "scope": "corpus"},
    # The line row is the same defect one level down: a Latin-led item name (`Pencil | قلم`) makes the whole
    # row come back `mangled` in PDFKit, measured on the Latin-led corpus note. PDFium mirrors the row
    # instead (`missing`, declared above), so the two readers get two classes for one table. The pattern
    # covers every row of a multi-page document; the predicate reads the row's OWN name (F3b).
    {"reader": "pdfkit", "field": "line*.row", "got_class": "mangled",
     "when": "latin-led-line", "scope": "corpus"},
]

#: The predicates a declaration's `when` may name. The two LINE predicates judge the VALUE THEY ARE
#: GIVEN — for a line row that is the row's own name (`predicate_value` below), never "any line in the
#: document": one bilingual row must not excuse a different row that fails for another reason.
WHEN = {
    "always": lambda inv, value: True,
    "mixed-arabic-identifier": lambda inv, value: is_mixed_identifier(value),
    # the number mixes scripts (or carries Arabic and digits) and the line therefore has two directions
    "bilingual-or-mixed": lambda inv, value: len(halves(value)) == 2 or is_mixed_identifier(value),
    # a line item whose description is bilingual: the one row-level limit, judged on that row's name
    "bilingual-line": lambda inv, value: len(halves(value)) == 2,
    # a scheme label the table prints with brackets around the code, e.g. `الرقم الموحد (700)`
    "parenthesised-scheme": lambda inv, value: "(" in value,
    # the document's own reason starts with a Latin run and carries Arabic later — the shape both readers
    # hand back with its halves swapped. Read from the MODEL, not from the assertion's text: a `labelled`
    # window begins with the Arabic label, so the window would never answer for the value inside it.
    "latin-led-reason": lambda inv, value: any(first_strong_is_latin(r) for r in inv.note_reasons),
    # a line whose NAME starts with a Latin run — the row-level twin of the reason's predicate
    "latin-led-line": lambda inv, value: first_strong_is_latin(value),
}

#: `line7.row` — the field a row assertion carries, with the row's own index in the middle.
_LINE_FIELD = re.compile(r"^line([^.]+)\.row$")


def field_matches(pattern: str, field: str) -> bool:
    """`line*.row` matches `line7.row` and `line1.row`; every other pattern matches itself.

    ONE matcher, used by the gate, the certificate and `invoice_copy_table.py`: a second spelling of
    "what this declaration covers" is how a gate starts accepting what its own sweep refuses.
    """
    return pattern == field or ("*" in pattern or "?" in pattern) and fnmatchcase(field, pattern)


def predicate_value(inv, field: str, fallback: str) -> str:
    """The value a `when` predicate must judge for THIS field.

    For a line row it is that ROW's own name — read from the model by the index in the field name, so
    the verdict is about the row that failed. For every other field it is the assertion's value.

    A line field whose index is not in the model is a BROKEN ASSERTION, not an empty value: returning
    "" would make the predicate false and report the row as `undeclared` — blaming the document for a
    name the caller typed. It raises instead, so the failure names the field.
    """
    match = _LINE_FIELD.match(field)
    if match is None:
        return fallback
    wanted = match.group(1)
    for line in inv.lines:
        if str(line.index) == wanted:
            return line.name or ""
    raise ValueError(f"no line {wanted} in this document, but an assertion names `{field}`")


def declaration_lines(inv) -> list[str]:
    """The certificate's copy lines, one per (reader, field, predicate) group this document prints.

    Two shapes, and the difference is deliberate:

      * `text copy · {reader} · {field} · expected {value!r} · got_class {class}` — one measured class.
      * `… · declared classes {class}|{class}` — the declarations for this (reader, field, predicate)
        group carry more than one measured class. A row whose name has two scripts comes back `missing`
        (one line) or `mangled` (a wrapped row); a Latin invoice number and a mixed one fail two ways.
        The certificate states the SET it was measured with and does not claim which member this
        document exhibited — only the F-G6 gate, re-measuring, can say that.
    """
    from .expected import assertions

    expected: dict[str, str] = {}
    for item in assertions(inv):
        expected.setdefault(item.field, item.expected)

    grouped: dict[tuple[str, str, str], set[str]] = {}
    for item in DECLARED_LIMITS:
        grouped.setdefault((item["reader"], item["field"], item["when"]), set()).add(item["got_class"])
    lines = []
    for (reader, field, when), classes in sorted(grouped.items()):
        predicate = WHEN.get(when)
        if predicate is None:
            raise ValueError(f"a declared limit names an unknown predicate: {when}")
        if "*" in field or "?" in field:
            # A PATTERN declares each ROW whose own value satisfies the predicate — never "the document
            # has one such row somewhere". The count is printed so a multi-page invoice's certificate
            # says how many rows the limit actually covers.
            covered = sum(1 for line in inv.lines if line.name and predicate(inv, line.name))
            if not covered:
                continue                 # no row of this document has the shape the limit is about
            if len(classes) == 1:
                limit = f"got_class {next(iter(classes))}"
            else:
                # the rows differ: a one-line row and a wrapped row are different failures. The
                # certificate cannot know WHICH rows failed how without re-measuring, so it declares
                # the set it was measured with — `got one of` claimed a per-row measurement it lacks.
                limit = f"declared classes {'|'.join(sorted(classes))}"
            lines.append(f"text copy · {reader} · {field} · {covered} row(s) · {limit}")
            continue
        value = expected.get(field)
        if value is None:
            continue                     # the field is not in this document: there is nothing to copy
        if not predicate(inv, value):
            continue                     # the document prints a value this limit was never measured on
        if len(classes) == 1:
            limit = f"got_class {next(iter(classes))}"
        else:
            # Two documents failed this field two ways (a Latin invoice number comes back `mangled`, a
            # mixed one `reversed-groups`). The declaration is a SET of measured outcomes; printing one
            # member as `got_class` would attribute to THIS document a class it may not have.
            limit = f"declared classes {'|'.join(sorted(classes))}"
        lines.append(f"text copy · {reader} · {field} · expected {value!r} · {limit}")
    return lines
