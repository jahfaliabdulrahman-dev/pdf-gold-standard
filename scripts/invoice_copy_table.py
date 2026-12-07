"""The copy table, COMPUTED from two measurement runs — never hand-merged.

    python3 scripts/invoice_copy_table.py --before old.json --after new.json

Each run is `scripts/invoice_text_measure.py --json` over the same set of documents with the same tool;
only the template differs between them. The table is the difference, so a number in the README and a
number in the report cannot disagree: they are the same arithmetic.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

# the package lives one level up: the scripts run from anywhere
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(path: str) -> dict[tuple[str, str], collections.Counter]:
    """`{(field, reader): Counter(status)}` for one run."""
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    out: dict[tuple[str, str], collections.Counter] = collections.defaultdict(collections.Counter)
    for row in rows:
        out[(row["field"], row["reader"])][row["status"]] += 1
    return out


def _check_pair(before: dict, after: dict) -> None:
    """Two runs are comparable only if they measured the same fields — a `0/0` cell is not a measurement."""
    missing = sorted({field for field, _reader in before} ^ {field for field, _reader in after})
    if missing:
        raise SystemExit(f"the two runs measured different fields: {missing}\n"
                         "a cell of 0/0 would look measured; regenerate the 'before' with THIS tool")


def by_case(path: str) -> str:
    """`case × field × reader` — the document axis A8 asks for, which the totals table collapses."""
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)
    bad = [row for row in rows if row["status"] != "exact"]
    out = ["| المستند | العنصر | القارئ | الحالة | المتوقَّع | المُستخرَج |", "|---|---|---|---|---|---|"]
    for row in bad:
        out.append(f"| `{row['case']}` | `{row['field']}` | {row['reader']} | {row['status']} | "
                   f"`{row['expected']}` | `{row['got']}` |")
    return "\n".join(out) if bad else "كل عنصر مطابق في كل مستند."


def compare(first: str, second: str) -> str:
    """Two runs of the SAME document set, judged the same way: the proof that a template did not move.

    `0 differences` from this command is what "the shape is `main`'s" means in facts: every field, every
    document, every reader adjudicated identically by one instrument.
    """
    def load(path: str) -> dict[tuple[str, str, str], str]:
        with open(path, encoding="utf-8") as fh:
            return {(row["case"], row["field"], row["reader"]): row["status"] for row in json.load(fh)}

    a, b = load(first), load(second)
    differences = [(key, a[key], b.get(key)) for key in sorted(a) if a[key] != b.get(key)]
    lines = [f"{len(a)} judgements in {os.path.basename(first)}, {len(b)} in {os.path.basename(second)}",
             f"{len(differences)} difference(s)"]
    lines += [f"  {case} · {field} · {reader}: {before} → {after}" for (case, field, reader), before, after
              in differences[:20]]
    return "\n".join(lines)


def checked_rows(run: str, expect: int | None = None) -> list[dict]:
    """The rows of one measured run, refused unless BOTH readers measured the SAME cells.

    `--counts` used to sum partitions of `rows` and compare the sum with `len(rows)` — true by construction.
    `--exclude` (the producer of 149/149) had no check at all. Both go through here, and `--expect N` pins the
    number of cells so a truncated run cannot print a shorter table that looks complete.
    """
    with open(run, encoding="utf-8") as fh:
        rows = json.load(fh)
    expected = {"pdfium", "pdfkit"}
    readers = sorted({row["reader"] for row in rows})
    if not rows or set(readers) != expected:
        raise SystemExit(f"--counts/--exclude: {run} carries reader(s) {readers or '[]'}, not "
                         f"{sorted(expected)}: a run that lost a whole reader would print a shorter table that "
                         f"looks complete")
    cells = {reader: {(row["case"], row["field"]) for row in rows if row["reader"] == reader}
             for reader in readers}
    if len({frozenset(v) for v in cells.values()}) != 1:
        raise SystemExit(f"--counts/--exclude: the readers did not measure the same cells "
                         f"({', '.join(f'{r} {len(cells[r])}' for r in readers)}): the totals would compare "
                         f"different questions")
    if expect is not None and len(cells[readers[0]]) != expect:
        raise SystemExit(f"--counts: {len(cells[readers[0]])} cell(s) measured, --expect {expect} was asked "
                         f"for: a truncated run must not print as a complete one")
    return rows


def status_counts(run: str, expect: int | None = None) -> str:
    """`reader: exact N · mangled N · …` for one measured run — the numbers the plan and the review quote.

    One line per reader, statuses in a fixed order so two runs are compared by eye and by diff.
    """
    order = ("exact", "mangled", "reordered", "reversed-words", "missing", "reversed-groups")
    rows = checked_rows(run, expect)
    readers = sorted({row["reader"] for row in rows})
    out = []
    for reader in readers:
        mine = [row for row in rows if row["reader"] == reader]
        counts = {status: sum(1 for row in mine if row["status"] == status) for status in order}
        rest = sorted({row["status"] for row in mine} - set(order))
        for status in rest:
            counts[status] = sum(1 for row in mine if row["status"] == status)
        parts = [f"{status} {count}" for status, count in counts.items() if count or status == "exact"]
        out.append(f"{reader}: " + " · ".join(parts) + f"  ({len(mine)} row(s))")
    return "\n".join(out)


def declared_table(run: str) -> str:
    """`element × reader · exact/failed · class · where it was seen` — the table the README publishes.

    Built from ONE measured run and the declarations in the package, so the table cannot drift from
    either: a field that fails without a declaration shows an empty `الصنف`, and a declaration that no
    document shows is printed with `مطابق` and no failure — visible, not silently dropped.
    """
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    from pdf_gold.invoice import copy_limits

    counts: dict[tuple[str, str], dict[str, int]] = {}
    with open(run, encoding="utf-8") as fh:
        for row in json.load(fh):
            slot = counts.setdefault((row["field"], row["reader"]), {})
            slot[row["status"]] = slot.get(row["status"], 0) + 1

    observed: dict[tuple[str, str], dict[str, str]] = {}
    for entry in copy_limits.DECLARED_LIMITS:
        observed.setdefault((entry["field"], entry["reader"]), {}).setdefault(
            entry["got_class"], entry.get("scope", "corpus"))

    def declared_for(field: str, reader: str) -> dict[str, str]:
        """The classes declared for THIS measured field — a `line*.row` pattern covers `line7.row`."""
        if (field, reader) in observed:
            return observed[(field, reader)]
        out: dict[str, str] = {}
        for entry in copy_limits.DECLARED_LIMITS:
            if entry["reader"] == reader and copy_limits.field_matches(entry["field"], field):
                out.setdefault(entry["got_class"], entry.get("scope", "corpus"))
        return out

    out = ["| العنصر | القارئ | مطابق | فشل | الصنف | أين قِيس |", "|---|---|---|---|---|---|"]
    for field, reader in sorted(counts):
        slot = counts[(field, reader)]
        bad = {status: count for status, count in slot.items() if status != "exact"}
        classes = declared_for(field, reader)
        if bad:
            named = ", ".join(f"`{status}`×{count}" for status, count in sorted(bad.items()))
            known = ", ".join(sorted({f"`{cls}` ({scope})" for cls, scope in classes.items()}))
            undeclared = sorted({status for status in bad if status not in classes})
            out.append(f"| `{field}` | {reader} | {slot.get('exact', 0)}/{sum(slot.values())} | "
                       f"{sum(bad.values())} | {named}{' — **غير معلن**: ' + ', '.join(undeclared) if undeclared else ''} | "
                       f"{known or '—'} |")
        else:
            out.append(f"| `{field}` | {reader} | {sum(slot.values())}/{sum(slot.values())} | 0 | — | — |")
    return "\n".join(out)


def table(before: dict, after: dict) -> str:
    """One row per field and reader: `exact / total` on each side, and the statuses that are not exact."""
    fields = sorted({field for field, _reader in (*before, *after)})
    out = ["| العنصر | PDFium قبل | PDFium بعد | PDFKit قبل | PDFKit بعد |",
           "|---|---|---|---|---|"]
    totals = {"pdfium": [0, 0, 0, 0], "pdfkit": [0, 0, 0, 0]}
    for field in fields:
        cells = []
        for reader in ("pdfium", "pdfkit"):
            for side, source in (("before", before), ("after", after)):
                counts = source.get((field, reader), collections.Counter())
                total = sum(counts.values())
                exact = counts.get("exact", 0)
                totals[reader][0 if side == "before" else 1] += exact
                totals[reader][2 if side == "before" else 3] += total
                bad = {status: n for status, n in counts.items() if status != "exact"}
                cells.append(f"{exact}/{total}" + (f" {bad}" if bad and side == "after" else ""))
        out.append(f"| `{field}` | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} |")
    out.append("")
    for reader in ("pdfium", "pdfkit"):
        b, _ = totals[reader][0], totals[reader][1]
        out.append(f"**{reader}**: {b}/{totals[reader][2]} → "
                   f"{totals[reader][1]}/{totals[reader][3]}")
    return "\n".join(out)


def declarations() -> str:
    """The certificate's line count per invoice — the producer of the «17/17/18» in the documents.

    `declaration_lines` returns the DECLARED lines; the certificate prints `certificate.FIXED_LIMITATION_LINES`
    above them, so the field holds both. This printout gives the three numbers — declared, fixed, total —
    because a reader who is told only «17» will count 22 in the certificate and think one of them is wrong.
    """
    from pdf_gold.invoice import copy_limits
    from pdf_gold.invoice.parse import parse_invoice

    from pdf_gold.invoice import certificate
    fixed = len(certificate.FIXED_LIMITATION_LINES)
    out = [f"document                declared  fixed  total"]
    for name in ("standard-clear", "standard-latin-id", "standard-no-crn", "simplified"):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "conformance", "corpus", "invoices", name + ".xml")
        if not os.path.exists(path):
            continue
        with open(path, "rb") as fh:
            invoice = parse_invoice(fh.read())
        declared = len(copy_limits.declaration_lines(invoice))
        out.append(f"{name:22}{declared:>10}{fixed:>7}{declared + fixed:>7}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", help="the run on the old template")
    parser.add_argument("--after", help="the run on this template")
    # The output modes are MUTUALLY EXCLUSIVE. They used to be ordered by an if-chain, so the second flag on
    # the command line was dropped in silence: `--exclude … --declarations` printed a filtered table and never
    # the declarations, and `--compare A B --exclude P` answered a different question than the one asked.
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--by-case", metavar="RUN", help="print every non-exact row of one run instead")
    mode.add_argument("--declared", metavar="RUN", help="print element × reader with its declared class")
    mode.add_argument("--counts", metavar="RUN",
                      help="print the status counts per reader (the table the plan publishes: exact, mangled, "
                           "reordered, …) — the producer of those numbers, so they are not copied by hand")
    mode.add_argument("--compare", nargs=2, metavar=("FIRST", "SECOND"),
                      help="the same document set measured twice: 0 differences or a list")
    mode.add_argument("--exclude", metavar="PREFIX",
                      help="recompute the totals without the fields that start with PREFIX "
                           "(used to publish the pre-F2D figure of 149/149 as a command, not a claim)")
    mode.add_argument("--declarations", action="store_true",
                      help="how many limitation lines each invoice's certificate prints, and why")
    parser.add_argument("--expect", type=int, metavar="N",
                        help="with --counts: the number of (case, field) cells each reader must have measured "
                             "(191 for f2d, 149 for f2b) — a truncated run then fails instead of printing less")
    args = parser.parse_args(argv)
    # A MODE ignores `--before/--after`, so passing both is a silent contradiction: the reader asks for a
    # filtered table and gets the unfiltered one, or asks for a comparison and gets a case list. `--exclude`
    # is the one mode that CONSUMES `--after`, so it is the one exception.
    mode = args.by_case or args.declared or args.compare or args.declarations or args.counts
    if mode and (args.before or args.after):
        parser.error("--before/--after belong to the table mode; a mode flag (--by-case, --declared, --counts, "
                     "--compare, --declarations, --exclude) replaces it")
    if args.by_case:
        print(by_case(args.by_case))
        return 0
    if args.declared:
        print(declared_table(args.declared))
        return 0
    if args.counts:
        print(status_counts(args.counts, args.expect))
        return 0
    if args.compare:
        print(compare(*args.compare))
        return 0
    if args.exclude:
        if args.before:
            parser.error("--exclude filters the --after run; it cannot compare, so --before is refused "
                         "rather than silently ignored")
        if not args.after:
            parser.error("--exclude needs --after: it filters a measurement run, it does not guess one")
        excluded = [row for row in json.load(open(args.after, encoding="utf-8"))
                    if row["field"].startswith(args.exclude)]
        if not excluded:
            parser.error(f"--exclude {args.exclude!r} matched no field: the filter changed nothing, so "
                         f"the number it prints would be the unfiltered one")
        rows = [row for row in checked_rows(args.after) if not row["field"].startswith(args.exclude)]
        print(f"({len(excluded)} row(s) removed by --exclude {args.exclude})")
        for reader in sorted({row["reader"] for row in rows}):
            mine = [row for row in rows if row["reader"] == reader]
            exact = sum(1 for row in mine if row["status"] == "exact")
            print(f"{reader}: {exact}/{len(mine)} exact, excluding {args.exclude}*")
        return 0
    if args.declarations:
        print(declarations())
        return 0
    if not (args.before and args.after):
        parser.error("--before and --after are both required for the table: the modes (--by-case, --declared, "
                     "--counts, --compare, --declarations, --exclude) stand alone")
    before, after = load(args.before), load(args.after)
    _check_pair(before, after)
    print(table(before, after))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
