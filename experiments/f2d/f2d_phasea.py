#!/usr/bin/env python3
"""F2D · Phase A — the four measured questions, and nothing else.

No production file is touched. Every number printed here is produced by this run, and every
conclusion is tagged. The two readers are the ones the assignment names (PDFium and PDFKit), and
they are called exactly as `scripts/invoice_text_measure.py` calls them, so a number here and a
number there are the same measurement.

  item 1  the six address parts in the eight documents — is the 48/48 a reader defect or a
          MEASUREMENT-TOOL defect? `find_in_line` (`scripts/invoice_text_measure.py:189`) looks at
          ONE line; the assignment asks what happens with a 1..3-line window in strict order.
  item 2  the PDFKit address tail (`الرياض | SA ،23333 ،Riyadh`)
  item 3  the parentheses of `standard-no-crn` (`(700)` -> `)700(`)
  item 4  `بأقصىسرعة` in `Standard_Invoice` — still broken on this HEAD, or a stale snapshot?

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_phasea.py [--raw]
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

CASES = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding", "standard-latin-id",
         "standard-no-crn"]
SAMPLES = ["Standard_Invoice", "Simplified_Invoice"]
SDK = os.path.expanduser("~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples")
WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")


# ---------------------------------------------------------------- readers (as the official tool calls them)
def pdfium_lines(pdf: str) -> list[str]:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(pdf)
    try:
        return doc[0].get_textpage().get_text_range().splitlines()
    finally:
        doc.close()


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


READERS = {"pdfium": pdfium_lines, "pdfkit": pdfkit_lines}


# ---------------------------------------------------------------- the comparison, same rules as the product
def normalize(text: str) -> str:
    kept = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(kept.split())


def bare_tokens(text: str) -> list[str]:
    return [t.strip("،,.|") for t in normalize(text).split() if t.strip("،,.|")]


def parts_in_window(lines: list[str], start: int, size: int, wanted: list[list[str]]) -> str:
    """`exact` iff every part is a contiguous token run, in order, inside this ONE window."""
    have = bare_tokens(" ".join(lines[start:start + size]))
    cursor = 0
    for want in wanted:
        found = -1
        for i in range(cursor, len(have) - len(want) + 1):
            if have[i:i + len(want)] == want:
                found = i
                break
        if found < 0:
            return "missing"
        cursor = found + len(want)
    return "exact"


def locate_parts(lines: list[str], values: list[str]) -> dict:
    """The one-line rule (the current tool) against the 1..3-line window the assignment names."""
    wanted = [bare_tokens(v) for v in values if bare_tokens(v)]
    one_line: list[dict] = []
    for line_no, line in enumerate(lines):
        status = parts_in_window(lines, line_no, 1, wanted)
        one_line.append({"line": line_no, "status": status, "text": line})

    best = None
    for size in (1, 2, 3):
        for start in range(0, len(lines) - size + 1):
            if parts_in_window(lines, start, size, wanted) == "exact":
                best = {"start": start, "size": size, "text": " ".join(lines[start:start + size])}
                break
        if best:
            break

    hits = [row for row in one_line if row["status"] == "exact"]
    return {
        "wanted": wanted,
        "one_line_exact": bool(hits),
        "window_exact": best is not None,
        "window": best,
        "lines": lines,
    }


# ---------------------------------------------------------------- raw content stream, decoded
def _tu_map(font) -> dict[int, str]:
    from conformance.cmap import parse_tu

    if "/ToUnicode" not in font:
        return {}
    return parse_tu(font["/ToUnicode"].read_bytes().decode("latin1"))


def _decode(raw: bytes, mapping: dict[int, str], width: int) -> str:
    out = []
    step = max(1, width)
    for i in range(0, len(raw) - step + 1, step):
        code = int.from_bytes(raw[i:i + step], "big")
        out.append(mapping.get(code, f"<{code:04X}>"))
    return "".join(out)


def stream_blocks(pdf_path: str, needle: str) -> list[dict]:
    """Every `BT…ET` block whose decoded text contains `needle`, with its operators in order.

    The point is to read what the FILE says, not what a reader makes of it: this is the only way to
    tell a producer defect from a consumer defect.
    """
    import pikepdf

    blocks: list[dict] = []
    with pikepdf.open(pdf_path) as pdf:
        page = pdf.pages[0]
        fonts = page["/Resources"]["/Font"]
        maps = {str(name): _tu_map(font) for name, font in fonts.items()}
        two_byte = {str(name): "/Type0" == str(font.get("/Subtype", "")) for name, font in fonts.items()}
        current_font = ""
        block: list[dict] = []
        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "BT":
                block = []
                continue
            if op == "ET":
                # the needle may straddle two show operators (a number split across Tj), so the
                # test is on the BLOCK's assembled text, not on one entry
                if needle in "".join(entry.get("text", "") for entry in block):
                    blocks.append({"ops": block, "text": "".join(e.get("text", "") for e in block)})
                block = []
                continue
            entry: dict = {"op": op}
            if op == "Tf":
                current_font = str(operands[0])
                entry["operands"] = [current_font, str(operands[1])]
            elif op in ("Tj", "TJ"):
                chunks = []
                values = operands[0] if op == "TJ" else [operands[0]]
                for value in values:
                    if isinstance(value, pikepdf.String):
                        chunks.append(_decode(bytes(value), maps.get(current_font, {}),
                                              2 if two_byte.get(current_font) else 1))
                    else:
                        chunks.append(f"<{value}>")
                entry["text"] = "".join(chunks)
            elif op in ("Td", "TD", "Tm", "T*", "Tr"):
                entry["operands"] = [str(x) for x in operands]
            elif op in ("BDC", "BMC"):
                entry["tag"] = " ".join(str(x) for x in operands)
            block.append(entry)
    return blocks


def print_raw(name: str, sources: list[tuple[str, str]]) -> str | None:
    """The Chrome file for one document BEFORE our writer: the only witness of the producer."""
    path = dict(sources).get(name)
    if not path:
        return None
    from conformance.adapters.chrome import launch_args
    from pdf_gold.invoice.html import render
    from pdf_gold.invoice.parse import parse_invoice
    import chrome_pin

    chrome = os.environ.get("CHROME_PATH", "")
    if not chrome or not os.path.exists(chrome):
        return None
    version = subprocess.run([chrome, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    if version.split()[-1] != chrome_pin.CHROME_VERSION:
        return None
    with open(path, "rb") as fh:
        markup = render(parse_invoice(fh.read()))
    work = tempfile.mkdtemp(prefix="f2d-raw-", dir=WORK)
    src = os.path.join(work, "invoice.html")
    raw = os.path.join(work, name + ".raw.pdf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(markup)
    subprocess.run([chrome, *launch_args(), f"--user-data-dir={os.path.join(work, 'profile')}",
                    f"--print-to-pdf={raw}", "file://" + src],
                   capture_output=True, text=True, timeout=240)
    return raw if os.path.exists(raw) else None


# ---------------------------------------------------------------- main
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", action="store_true", help="also print the decoded content stream")
    args = parser.parse_args()

    os.makedirs(WORK, exist_ok=True)
    from pdf_gold.invoice.parse import parse_invoice
    from pdf_gold.invoice.render import build

    out: dict = {"items": {}, "documents": {}}

    sources: list[tuple[str, str]] = [
        (name, os.path.join(PROJ, "conformance", "corpus", "invoices", name + ".xml")) for name in CASES
    ]
    if os.path.isdir(SDK):
        for stem in SAMPLES:
            for root, _dirs, files in os.walk(SDK):
                if stem + ".xml" in files:
                    sources.append((stem, os.path.join(root, stem + ".xml")))
                    break

    # ---- build everything once
    built: dict[str, str] = {}
    for name, path in sources:
        pdf = os.path.join(WORK, name + ".pdf")
        with open(path, "rb") as fh:
            data = fh.read()
        with contextlib.redirect_stdout(sys.stderr):
            build(data, pdf)
        built[name] = pdf

    # ---- item 1: the six address parts
    item1: dict = {}
    for name, path in sources:
        with open(path, "rb") as fh:
            inv = parse_invoice(fh.read())
        values = [inv.seller.building_number, inv.seller.street, inv.seller.district, inv.seller.city,
                  inv.seller.postal_code, inv.seller.country_code]
        values = [v for v in values if v]
        item1[name] = {"parts": values, "readers": {}}
        for reader, fn in READERS.items():
            lines = fn(built[name])
            if lines is None:
                item1[name]["readers"][reader] = {"ran": False}
                continue
            located = locate_parts(lines, values)
            # the literal lines that carry any part, for the record
            toks = {t for v in values for t in bare_tokens(v)}
            carriers = [ln for ln in lines if toks & set(bare_tokens(ln))]
            item1[name]["readers"][reader] = {
                "ran": True,
                "one_line_exact": located["one_line_exact"],
                "window_exact": located["window_exact"],
                "window": located["window"],
                "carrier_lines": carriers,
            }
    out["items"]["1"] = item1

    # ---- item 2: the PDFKit tail
    tail = re.compile(r"(Riyadh|الرياض).*(SA|23333)|(SA|23333).*(Riyadh|الرياض)")
    item2: dict = {}
    for name in built:
        lines = pdfkit_lines(built[name])
        if lines is None:
            continue
        hits = [ln for ln in lines if tail.search(ln)]
        if hits:
            item2[name] = hits
    out["items"]["2"] = item2

    # ---- item 3: the parentheses of standard-no-crn
    item3: dict = {"readers": {}}
    for reader, fn in READERS.items():
        lines = fn(built["standard-no-crn"])
        if lines is None:
            item3["readers"][reader] = {"ran": False}
            continue
        hits = [ln for ln in lines if "700" in ln and "الموحد" in ln]
        item3["readers"][reader] = {"ran": True, "lines": hits,
                                    "codepoints": [" ".join(f"U+{ord(c):04X}" for c in ln) for ln in hits]}

    # the RAW Chrome file (before fix_text_layer) for the same document, printed by the same engine
    raw_pdf = print_raw("standard-no-crn", sources)
    if raw_pdf:
        item3["stream"] = {
            "raw_blocks": stream_blocks(raw_pdf, "7001234567"),
            "built_blocks": stream_blocks(built["standard-no-crn"], "7001234567"),
            "raw_pdf": raw_pdf,
        }
        item3["raw_readers"] = {}
        for reader, fn in READERS.items():
            raw_lines = fn(raw_pdf) or []
            item3["raw_readers"][reader] = [ln for ln in raw_lines if "700" in ln and "الموحد" in ln]
    out["items"]["3"] = item3

    # ---- item 4: the space in بأقصىسرعة
    item4: dict = {"readers": {}}
    for reader, fn in READERS.items():
        lines = fn(built.get("Standard_Invoice", ""))
        if lines is None:
            item4["readers"][reader] = {"ran": False}
            continue
        hits = [ln for ln in lines if "أقصى" in ln or "سرعة" in ln]
        item4["readers"][reader] = {"ran": True, "lines": hits,
                                    "glued": ["بأقصىسرعة" in ln for ln in hits],
                                    "spaced": ["بأقصى سرعة" in ln for ln in hits]}
    out["items"]["4"] = item4

    with open(os.path.join(PROJ, "experiments", "f2d", "phaseA-items.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    print("=== ITEM 1 — the six address parts ===")
    for name, doc in out["items"]["1"].items():
        for reader, rec in doc["readers"].items():
            if not rec.get("ran"):
                print(f"{name:22} {reader:7} NOT RUN")
                continue
            print(f"{name:22} {reader:7} one-line={'EXACT' if rec['one_line_exact'] else 'FAIL':5} "
                  f"window={'EXACT' if rec['window_exact'] else 'FAIL':5} "
                  f"carrier_lines={len(rec['carrier_lines'])}")
            for line in rec["carrier_lines"]:
                print(f"      | {line!r}")

    print("\n=== ITEM 2 — the PDFKit tail ===")
    for name, hits in out["items"]["2"].items():
        for line in hits:
            print(f"{name:22} | {line!r}")

    print("\n=== ITEM 3 — the parentheses ===")
    for reader, rec in out["items"]["3"]["readers"].items():
        print(f"{reader}: {rec.get('lines')}")
        for cps in rec.get("codepoints") or []:
            print(f"   cps {cps}")
    for reader, hits in (out["items"]["3"].get("raw_readers") or {}).items():
        print(f"RAW  {reader}: {hits}")
    stream = out["items"]["3"].get("stream") or {}
    print(f"RAW pdf: {stream.get('raw_pdf')}")
    for label in ("raw_blocks", "built_blocks"):
        blocks = stream.get(label) or []
        print(f"{label}: {len(blocks)} BT..ET blocks")
        for block in blocks[:2]:
            for entry in block["ops"]:
                if entry["op"] in ("Tj", "TJ", "TD", "Tm", "Tr", "BDC"):
                    print(f"    {entry['op']:3} {entry.get('text', entry.get('operands', entry.get('tag', '')))}")

    print("\n=== ITEM 4 — بأقصىسرعة ===")
    for reader, rec in out["items"]["4"]["readers"].items():
        print(f"{reader}: lines={rec.get('lines')} glued={rec.get('glued')} spaced={rec.get('spaced')}")

    print("\nwrote experiments/f2d/phaseA-items.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
