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
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args(argv)
    print(table(load(args.before), load(args.after)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
