#!/usr/bin/env python3
"""F2D · Phase A — the four measured questions, and nothing else.

No production file is touched. The two readers are the PRODUCT'S OWN functions, imported from
`scripts/invoice_text_measure.py` rather than copied, so a number here and a number there are the
same measurement and cannot drift apart.

  item 1  the six seller-address parts in the eight documents. TWO units, because they answer two
          different questions and the first version of this file reported only one of them:
            · per field — does THIS part appear, in order, inside a 1..3-line window?   (48 cells)
            · all six  — do the six parts fit ONE window in strict order?              (8 documents)
          The assignment asks the first; the second is the stricter property a card would need.
  item 2  the address tail (`SA ،12345 ،Riyadh`), measured in BOTH readers
  item 3  the parentheses of `standard-no-crn`, raw vs built, with codepoints
  item 4  `بأقصىسرعة` in `Standard_Invoice` — still glued, or a stale snapshot?

The result file is written to a temp name and moved into place only after the run finished; a
reader that never opened a file aborts the run instead of publishing a table with a hole in it.

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_phasea.py
Out:  experiments/f2d/phaseA-items.json   (repo)
      ~/.hermes/cache/scratch/f2d-work/   (PDFs and Chrome profiles; outside the repo)
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

# THE PRODUCT'S OWN DEFINITIONS — tokenizer and both readers.
from invoice_text_measure import normalize, pdfium_lines, pdfkit_lines  # noqa: E402

CASES = ["standard-clear", "simplified", "standard-doc-allowance", "standard-rounding", "standard-latin-id",
         "standard-no-crn"]
SAMPLES = ["Standard_Invoice", "Simplified_Invoice"]
SDK = os.path.expanduser("~/.cache/zatca-sdk/238-R3.4.8/zatca-einvoicing-sdk-Java-238-R3.4.8/Data/Samples")
WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-work")
OUT = os.path.join(PROJ, "experiments", "f2d", "phaseA-items.json")
READERS = {"pdfium": pdfium_lines, "pdfkit": pdfkit_lines}


def lines_of(reader: str, pdf: str) -> list[str] | None:
    try:
        return READERS[reader](pdf)
    except Exception:                                          # noqa: BLE001
        return None


# ---------------------------------------------------------------- the comparison
def bare_tokens(text: str) -> list[str]:
    """The product strips `،,.|` before comparing an address part; U+060C is decoration (bidi CS)."""
    return [t.strip("،,.|") for t in normalize(text).split() if t.strip("،,.|")]


def part_in_window(lines: list[str], start: int, size: int, want: list[str]) -> bool:
    have = bare_tokens(" ".join(lines[start:start + size]))
    for i in range(0, len(have) - len(want) + 1):
        if have[i:i + len(want)] == want:
            return True
    return False


def first_window_for(lines: list[str], want: list[str]) -> dict | None:
    """The shortest window that carries this ONE part, and where it is."""
    for size in (1, 2, 3):
        for start in range(0, len(lines) - size + 1):
            if part_in_window(lines, start, size, want):
                return {"start": start, "size": size, "text": " ".join(lines[start:start + size])}
    return None


def all_parts_in_window(lines: list[str], wanted: list[list[str]]) -> dict | None:
    """The strict property: the six parts, in order, inside ONE 1..3-line window."""
    for size in (1, 2, 3):
        for start in range(0, len(lines) - size + 1):
            have = bare_tokens(" ".join(lines[start:start + size]))
            cursor = 0
            ok = True
            for want in wanted:
                found = -1
                for i in range(cursor, len(have) - len(want) + 1):
                    if have[i:i + len(want)] == want:
                        found = i
                        break
                if found < 0:
                    ok = False
                    break
                cursor = found + len(want)
            if ok:
                return {"start": start, "size": size, "text": " ".join(lines[start:start + size])}
    return None


def seller_lines(lines: list[str], seller: list[str], buyer: list[str]) -> list[str]:
    """Lines that carry a SELLER part and no buyer part — the buyer's card is a different address."""
    sell = {t for v in seller for t in bare_tokens(v)}
    buy = {t for v in buyer for t in bare_tokens(v)}
    out = []
    for line in lines:
        tokens = set(bare_tokens(line))
        if tokens & sell and not (tokens & buy):
            out.append(line)
    return out


# ---------------------------------------------------------------- raw content stream, decoded
def _tu_map(font) -> dict[int, str]:
    from conformance.cmap import parse_tu

    if "/ToUnicode" not in font:
        raise ValueError("font without /ToUnicode — a decoder that guesses here invents text")
    return parse_tu(font["/ToUnicode"].read_bytes().decode("latin1"))


def _decode(raw: bytes, mapping: dict[int, str], width: int) -> str:
    out = []
    for i in range(0, len(raw) - width + 1, width):
        code = int.from_bytes(raw[i:i + width], "big")
        if code not in mapping:
            raise ValueError(f"CID {code:#06x} has no /ToUnicode entry — refusing a placeholder")
        out.append(mapping[code])
    return "".join(out)


def stream_blocks(pdf_path: str, needle: str) -> list[dict]:
    """`BT…ET` blocks whose assembled text contains `needle`, with their operators in order.

    Reads what the FILE says, not what a reader makes of it — the only way to tell a producer
    defect from a consumer defect. Raises on an unmapped CID instead of printing `<XXXX>`: a
    silent placeholder is how "no mapping" gets read as "no text".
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
                text = "".join(entry.get("text", "") for entry in block)
                if needle in text:
                    blocks.append({"ops": block, "text": text})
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


def print_raw(name: str, sources: list[tuple[str, str]]) -> str:
    """The Chrome file for one document BEFORE our writer. A missing engine is a named failure,
    because item 3's whole claim rests on this witness."""
    path = dict(sources).get(name)
    if not path:
        raise SystemExit(f"print_raw: no source for {name}")
    from conformance.adapters.chrome import launch_args
    from pdf_gold.invoice.html import render
    from pdf_gold.invoice.parse import parse_invoice
    from conformance import chrome_pin

    chrome = os.environ.get("CHROME_PATH", "")
    if not chrome or not os.path.exists(chrome):
        raise SystemExit("print_raw needs CHROME_PATH — item 3 cannot claim a raw stream without it")
    version = subprocess.run([chrome, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    if version.split()[-1] != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"print_raw: CHROME_PATH runs «{version}», pinned to {chrome_pin.CHROME_VERSION}")
    with open(path, "rb") as fh:
        markup = render(parse_invoice(fh.read()))
    work = tempfile.mkdtemp(prefix="f2d-raw-", dir=WORK)
    src = os.path.join(work, "invoice.html")
    raw = os.path.join(work, name + ".raw.pdf")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(markup)
    subprocess.run([chrome, *launch_args(), f"--user-data-dir={os.path.join(work, 'profile')}",
                    f"--print-to-pdf={raw}", "file://" + src], capture_output=True, text=True, timeout=240)
    if not os.path.exists(raw):
        raise SystemExit("print_raw: Chrome produced no file")
    return raw


def git_head() -> str:
    return subprocess.run(["git", "-C", PROJ, "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()


def codepoints(text: str) -> str:
    return " ".join(f"U+{ord(c):04X}" for c in text)


def write_atomic(path: str, payload: dict) -> None:
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(temp, path)


# ---------------------------------------------------------------- main
def main() -> int:
    os.makedirs(WORK, exist_ok=True)
    from pdf_gold.invoice.parse import parse_invoice
    from pdf_gold.invoice.render import build

    out: dict = {"run": {"git_head": git_head()}, "items": {}}

    sources: list[tuple[str, str]] = [
        (name, os.path.join(PROJ, "conformance", "corpus", "invoices", name + ".xml")) for name in CASES
    ]
    if os.path.isdir(SDK):
        for stem in SAMPLES:
            for root, _dirs, files in os.walk(SDK):
                if stem + ".xml" in files:
                    sources.append((stem, os.path.join(root, stem + ".xml")))
                    break

    built: dict[str, str] = {}
    for name, path in sources:
        pdf = os.path.join(WORK, name + ".pdf")
        with open(path, "rb") as fh:
            data = fh.read()
        with contextlib.redirect_stdout(sys.stderr):
            build(data, pdf)
        built[name] = pdf

    # ---- item 1: the six seller-address parts, two units
    item1: dict = {}
    for name, path in sources:
        with open(path, "rb") as fh:
            inv = parse_invoice(fh.read())
        seller = [v for v in (inv.seller.building_number, inv.seller.street, inv.seller.district,
                              inv.seller.city, inv.seller.postal_code, inv.seller.country_code) if v]
        buyer = [v for v in ((inv.buyer.building_number, inv.buyer.street, inv.buyer.district,
                              inv.buyer.city, inv.buyer.postal_code, inv.buyer.country_code)
                             if inv.buyer is not None else ()) if v]
        wanted = [bare_tokens(v) for v in seller]
        item1[name] = {"parts": seller, "readers": {}}
        for reader in READERS:
            lines = lines_of(reader, built[name])
            if lines is None:
                item1[name]["readers"][reader] = {"ran": False,
                                                  "why": f"{reader} did not open this file"}
                continue
            per_part = []
            for value, want in zip(seller, wanted):
                window = first_window_for(lines, want)
                per_part.append({"value": value, "exact": window is not None, "window": window})
            item1[name]["readers"][reader] = {
                "ran": True,
                "per_part": per_part,
                "per_part_exact": sum(1 for row in per_part if row["exact"]),
                "all_six": all_parts_in_window(lines, wanted),
                "seller_lines": seller_lines(lines, seller, buyer),
            }
    out["items"]["1"] = item1

    # ---- item 2: the address tail, in every reader
    item2: dict = {}
    for name in built:
        item2[name] = {}
        for reader in READERS:
            lines = lines_of(reader, built[name])
            if lines is None:
                item2[name][reader] = {"ran": False}
                continue
            hits = [ln for ln in lines
                    if any(tok in ln for tok in ("Riyadh", "الرياض")) and ("SA" in ln or "،" in ln)]
            item2[name][reader] = {"ran": True, "lines": hits}
    out["items"]["2"] = item2

    # ---- item 3: the parentheses, raw vs built
    item3: dict = {"readers": {}, "raw_readers": {}}
    for reader in READERS:
        lines = lines_of(reader, built["standard-no-crn"])
        item3["readers"][reader] = {
            "ran": lines is not None,
            "lines": [ln for ln in (lines or []) if "700" in ln and "الموحد" in ln],
            "codepoints": [codepoints(ln) for ln in (lines or []) if "700" in ln and "الموحد" in ln],
        }
    raw_pdf = print_raw("standard-no-crn", sources)
    for reader in READERS:
        lines = lines_of(reader, raw_pdf) or []
        item3["raw_readers"][reader] = [ln for ln in lines if "700" in ln and "الموحد" in ln]
    raw_cps = [block["text"] for block in stream_blocks(raw_pdf, "(")][:1]
    built_cps = [block["text"] for block in stream_blocks(built["standard-no-crn"], "(")][:1]
    item3["stream"] = {
        "raw_pdf_name": os.path.basename(os.path.dirname(raw_pdf)) + "/" + os.path.basename(raw_pdf),
        "raw_blocks": {n: len(stream_blocks(raw_pdf, n)) for n in ("7001234567", "(")},
        "built_blocks": {n: len(stream_blocks(built["standard-no-crn"], n)) for n in ("7001234567", "(")},
        "raw_paren_codepoints": [codepoints(t) for t in raw_cps],
        "built_paren_codepoints": [codepoints(t) for t in built_cps],
    }
    out["items"]["3"] = item3

    # ---- item 4: the space in بأقصىسرعة
    item4: dict = {"readers": {}}
    for reader in READERS:
        lines = lines_of(reader, built.get("Standard_Invoice", ""))
        if lines is None:
            item4["readers"][reader] = {"ran": False}
            continue
        hits = [ln for ln in lines if "أقصى" in ln or "سرعة" in ln]
        item4["readers"][reader] = {"ran": True, "lines": hits,
                                    "glued": ["بأقصىسرعة" in ln for ln in hits],
                                    "spaced": ["بأقصى سرعة" in ln for ln in hits]}
    out["items"]["4"] = item4

    degraded = [name for name in READERS
                if not all(doc["readers"].get(name, {}).get("ran") for doc in item1.values())]
    if degraded:
        raise SystemExit(f"readers that never opened a file: {degraded} — refusing to publish a table "
                         f"that reads as a full measurement")

    write_atomic(OUT, out)
    print(f"wrote {OUT} (head {out['run']['git_head']})")

    # ---- human summary
    print("\n=== ITEM 1 — per field (1..3-line window) ===")
    for name, doc in item1.items():
        for reader, rec in doc["readers"].items():
            if not rec.get("ran"):
                print(f"{name:22} {reader:7} NOT RUN — {rec['why']}")
                continue
            failing = [row["value"].split(" | ")[0] for row in rec["per_part"] if not row["exact"]]
            print(f"{name:22} {reader:7} {rec['per_part_exact']}/{len(rec['per_part'])}"
                  f"  all-six={'YES' if rec['all_six'] else 'no'}  failing={failing}")
    print("\n=== ITEM 2 — the tail (both readers) ===")
    for name, doc in item2.items():
        for reader, rec in doc.items():
            for line in rec.get("lines", []):
                print(f"{name:22} {reader:7} | {line!r}")
    print("\n=== ITEM 3 — the parentheses ===")
    for reader, rec in item3["readers"].items():
        print(f"built {reader:7} {rec['lines']}")
    for reader, hits in item3["raw_readers"].items():
        print(f"raw   {reader:7} {hits}")
    print(f"blocks raw={item3['stream']['raw_blocks']} built={item3['stream']['built_blocks']}")
    print(f"raw   parens: {item3['stream']['raw_paren_codepoints']}")
    print(f"built parens: {item3['stream']['built_paren_codepoints']}")
    print("\n=== ITEM 4 — بأقصىسرعة ===")
    for reader, rec in item4["readers"].items():
        print(f"{reader}: glued={rec.get('glued')} spaced={rec.get('spaced')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
