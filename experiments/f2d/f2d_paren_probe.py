#!/usr/bin/env python3
"""F2D · item 3 — isolate the parentheses, then test whether a standard fix exists.

The hypothesis from the tracker (525087036 added `[` and `)` on purpose) and from the source
(`AddCharInfoByRLDirection` → `GetMirrorChar`) is that `(700)` is MIRRORED, not mis-ordered. A
mirror only happens when the bracket falls inside an RTL-context segment — and `kLeftWeak`
(digits, `-`) never resets that context (`core/fxcrt/fx_bidi.cpp:24-32`).

Four lines separate the four candidate causes, all printed by the same Chrome in one page:

    A  الرقم الموحد (700) 7001234567      the real case
    B  (700) 7001234567                   digits + parens, no Arabic
    C  الرقم الموحد 7001234567            Arabic + digits, no parens
    D  Invoice (700) 7001234567           Latin + parens + digits (control)

Reading:
  A broken, B clean                 ⇒ the Arabic run (RTL context) is what mirrors the bracket
  B broken too                      ⇒ not mirroring; segment order
  D broken                          ⇒ nothing to do with Arabic

Every reader in the declared matrix is asked, because a local "fix" that only satisfies PDFium is
exactly the failure this repository already paid for twice.

Run:  CHROME_PATH="<cft>" .venv/bin/python experiments/f2d/f2d_paren_probe.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [PROJ, os.path.join(PROJ, "scripts")]

WORK = os.path.expanduser("~/.hermes/cache/scratch/f2d-paren")

LINES = {
    "A": "الرقم الموحد (700) 7001234567",
    "B": "(700) 7001234567",
    "C": "الرقم الموحد 7001234567",
    "D": "Invoice (700) 7001234567",
}

HTML = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><body style="font-family:sans-serif">
{body}
</body></html>
"""


def codepoints(text: str) -> str:
    return " ".join(f"U+{ord(ch):04X}" for ch in text)


def build_page() -> str:
    import chrome_pin
    from conformance.adapters.chrome import launch_args

    chrome = os.environ.get("CHROME_PATH", "")
    if not chrome or not os.path.exists(chrome):
        raise SystemExit("CHROME_PATH is not set")
    version = subprocess.run([chrome, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    if version.split()[-1] != chrome_pin.CHROME_VERSION:
        raise SystemExit(f"CHROME_PATH runs «{version}», pinned to {chrome_pin.CHROME_VERSION}")
    os.makedirs(WORK, exist_ok=True)
    src = os.path.join(WORK, "paren.html")
    pdf = os.path.join(WORK, "paren.pdf")
    body = "\n".join(f'<p data-k="{k}">{v}</p>' for k, v in LINES.items())
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(HTML.format(body=body))
    if os.path.exists(pdf):
        os.remove(pdf)
    subprocess.run([chrome, *launch_args(), f"--user-data-dir={os.path.join(WORK, 'profile')}",
                    f"--print-to-pdf={pdf}", "file://" + src],
                   capture_output=True, text=True, timeout=240)
    if not os.path.exists(pdf):
        raise SystemExit("chrome printed nothing")
    return pdf


def classify(line: str) -> str:
    """Which of the four probe lines this is, by the CLASSES of characters it holds.

    Order is the thing under test, so the key cannot be a token's position: it is the presence of
    Arabic letters, of `(`/`)`, and of Latin letters. That survives any reordering a reader applies.
    """
    has_arabic = any("\u0600" <= ch <= "\u06FF" for ch in line)
    has_paren = "(" in line or ")" in line
    has_latin = any("a" <= ch.lower() <= "z" for ch in line)
    if has_arabic and has_paren:
        return "A"
    if has_paren and not has_arabic and not has_latin:
        return "B"
    if has_arabic and not has_paren:
        return "C"
    if has_paren and has_latin and not has_arabic:
        return "D"
    return "?"


def main() -> int:
    from conformance.readers import load

    pdf = build_page()
    out: dict = {"pdf": pdf, "lines": LINES, "readers": {}}
    for name in ("pdfium", "pdfkit", "poppler", "mupdf", "pdfminer", "pdfjs"):
        try:
            module = load(name)
            text = module.text(pdf)
        except Exception as exc:                              # noqa: BLE001
            out["readers"][name] = {"ran": False, "why": f"{type(exc).__name__}: {exc}"[:200]}
            continue
        found: dict[str, list[str]] = {k: [] for k in LINES}
        for line in text.splitlines():
            key = classify(line)
            if key in found:
                found[key].append(line)
        out["readers"][name] = {"ran": True, "lines": found,
                                "codepoints": {k: [codepoints(h) for h in v] for k, v in found.items()}}

    with open(os.path.join(PROJ, "experiments", "f2d", "paren-probe.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)

    for reader, rec in out["readers"].items():
        print(f"\n=== {reader} ===")
        if not rec["ran"]:
            print("  NOT RUN —", rec["why"])
            continue
        for key in ("A", "B", "C", "D"):
            hits = rec["lines"].get(key) or []
            if not hits:
                print(f"  {key} [NO LINE FOUND]")
                continue
            for hit in hits:
                verdict = "EXACT  " if hit == LINES[key] else "DIFFERS"
                print(f"  {key} [{verdict}] {hit!r}")
    print("\nwrote experiments/f2d/paren-probe.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
