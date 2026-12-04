"""The copy table, COMPUTED from two measurement runs — never hand-merged.

    python3 scripts/invoice_copy_table.py --before old.json --after new.json

Each run is `scripts/invoice_text_measure.py --json` over the same eight documents with the same tool;
only the template differs between them. The table is the difference, so a number in the README and a
number in the report cannot disagree: they are the same arithmetic.
"""
from __future__ import annotations

import argparse
import collections
import json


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", help="the run on the old template")
    parser.add_argument("--after", help="the run on this template")
    parser.add_argument("--by-case", metavar="RUN", help="print every non-exact row of one run instead")
    args = parser.parse_args(argv)
    if args.by_case:
        print(by_case(args.by_case))
        return 0
    if not (args.before and args.after):
        parser.error("--before and --after are both required unless --by-case is given")
    before, after = load(args.before), load(args.after)
    _check_pair(before, after)
    print(table(before, after))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
