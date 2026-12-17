#!/usr/bin/env python3
"""F2D · item 3 — isolate the parentheses, then ask whether a standard fix exists.

The evidence from the tracker (525087036 added `[` and `)` on purpose) and from the source
(`AddCharInfoByRLDirection` → `GetMirrorChar`, `cpdf_textpage.cpp:821`) points at a MIRROR, not a
mis-ordering. This probe separates the candidate causes with one variable per line.

Each line carries a UNIQUE number, so a line can be identified after any reordering — the earlier
version classified by character classes alone and could award B's text to D when a reader dropped
the Latin word, which would have flipped the conclusion.

  page 1 (dir=rtl)                       page 2 (dir=ltr)
    A  الرقم الموحد (700) 7001234567       BR (700) 7011234567
    B  (700) 7011234567                    — the same line B without an RTL paragraph
    C  الرقم الموحد 7021234567
    D  Invoice (703) 7031234567

Reading:
  A broken, BR/D clean      ⇒ the RTL paragraph is what mirrors the bracket, not the digits
  B broken, BR clean        ⇒ RTL paragraph direction is necessary
  B broken and BR broken    ⇒ nothing to do with the paragraph direction either

`B` and `BR` are the same characters on two pages, which is the only way to tell "no Arabic around
the bracket" from "no RTL context at all".

Every reader in the declared matrix is asked, because a local "fix" that satisfies PDFium alone is a
failure this repository has already paid for twice.

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_paren_probe.py
Out:  experiments/f2d/paren-probe.json   (repo)
      ~/.hermes/cache/scratch/f2d-paren/ (PDFs; outside the repo)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-paren")
OUT = os.path.join(PROJ, "experiments", "f2d", "paren-probe.json")

RTL_LINES = {
    "A": ("700", "الرقم الموحد (700) 7001234567"),
    "B": ("701", "(701) 7011234567"),
    "C": ("702", "الرقم الموحد 7021234567"),
    "D": ("703", "Invoice (703) 7031234567"),
}
LTR_LINES = {"BR": ("701", "(701) 7011234567")}

HTML = """<!doctype html><html lang="{lang}" dir="{direction}"><meta charset="utf-8">
<body style="font-family:sans-serif">{body}</body></html>
"""


def codepoints(text: str) -> str:
    return " ".join(f"U+{ord(ch):04X}" for ch in text)


def chrome() -> str:
    from conformance import chrome_pin

    path = os.environ.get("CHROME_PATH", "")
    if not path or not os.path.exists(path):
        raise SystemExit("CHROME_PATH is not set")
    version = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    if version.split()[-1] != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"CHROME_PATH runs «{version}», pinned to {chrome_pin.CHROME_VERSION}")
    return path


def build_page(tag: str, lines: dict, direction: str) -> str:
    from conformance.adapters.chrome import launch_args

    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, f"paren-{tag}.html")
    pdf = os.path.join(WORK, f"paren-{tag}.pdf")
    body = "\n".join(f"<p>{value}</p>" for _number, value in lines.values())
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(HTML.format(lang="ar" if direction == "rtl" else "en", direction=direction, body=body))
    if os.path.exists(pdf):
        os.remove(pdf)                                     # rebuilt below or the run fails loudly
    subprocess.run([chrome(), *launch_args(), f"--user-data-dir={os.path.join(WORK, 'profile-' + tag)}",
                    f"--print-to-pdf={pdf}", "file://" + src],
                   capture_output=True, text=True, timeout=240)
    if not os.path.exists(pdf):
        raise SystemExit(f"chrome printed nothing for {tag}")
    return pdf


def classify(line: str, table: dict) -> str:
    """The unique number names the line; anything else is not one of our probe lines.

    A line carrying two of our numbers is a defect in the probe, not a reading — it is refused
    rather than assigned to whichever key is checked first.
    """
    hits = [key for key, (number, value) in table.items() if number in line and value != line]
    exact = [key for key, (_number, value) in table.items() if line == value]
    candidates = sorted(set(hits) | set(exact))
    if len(candidates) > 1:
        return "AMBIGUOUS:" + ",".join(candidates)
    if exact:
        return exact[0]
    return candidates[0] if candidates else "?"


def measure(pdf: str, table: dict) -> dict:
    from conformance.readers import load

    result: dict = {}
    for name in ("pdfium", "pdfkit", "poppler", "mupdf", "pdfminer", "pdfjs"):
        try:
            text = load(name).text(pdf)
        except Exception as exc:                           # noqa: BLE001
            result[name] = {"ran": False, "why": f"{type(exc).__name__}: {exc}"[:200]}
            continue
        found: dict[str, list[str]] = {key: [] for key in table}
        ambiguous: dict[str, list[str]] = {}
        for line in text.splitlines():
            key = classify(line, table)
            if key.startswith("AMBIGUOUS:"):
                ambiguous.setdefault(key, []).append(line)
            elif key in found:
                found[key].append(line)
        result[name] = {"ran": True, "lines": found, "ambiguous": ambiguous,
                        "codepoints": {k: [codepoints(h) for h in v] for k, v in found.items()}}
    return result


def write_atomic(path: str, payload: dict) -> None:
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    os.replace(temp, path)


def main() -> int:
    rtl_pdf = build_page("rtl", RTL_LINES, "rtl")
    ltr_pdf = build_page("ltr", LTR_LINES, "ltr")
    out: dict = {
        "rtl": {"pdf": os.path.basename(rtl_pdf),
                "lines": {k: v for k, (_n, v) in RTL_LINES.items()}, "readers": measure(rtl_pdf, RTL_LINES)},
        "ltr": {"pdf": os.path.basename(ltr_pdf),
                "lines": {k: v for k, (_n, v) in LTR_LINES.items()}, "readers": measure(ltr_pdf, LTR_LINES)},
    }

    failed = [name for name, rec in out["rtl"]["readers"].items() if not rec.get("ran")]
    if failed:
        raise SystemExit(f"readers that did not run: {failed} — the committed probe must cover the matrix")
    write_atomic(OUT, out)

    for page in ("rtl", "ltr"):
        print(f"\n######## page={page} ({out[page]['pdf']})")
        for name, rec in out[page]["readers"].items():
            print(f"\n=== {name} ===")
            for key, value in out[page]["lines"].items():
                hits = rec["lines"].get(key) or []
                if not hits:
                    print(f"  {key} [NO LINE FOUND]")
                    continue
                for hit in hits:
                    print(f"  {key} [{'EXACT  ' if hit == value else 'DIFFERS'}] {hit!r}")
            for key, lines in (rec.get("ambiguous") or {}).items():
                print(f"  {key} {lines!r}")
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
