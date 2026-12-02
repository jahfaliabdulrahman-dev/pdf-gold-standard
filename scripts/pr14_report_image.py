#!/usr/bin/env python3
"""Render one section of a Markdown report to a PNG, through the browser the reader will actually use.

The printed claim (condition ي) is not «the Markdown contains the number» — it is «a human opening the report
sees the number in the right place with the right direction». So the section is laid out as a real RTL table at
a fixed width and screenshotted at 2x, and the image is what goes into the PR.

Usage: python3 scripts/pr14_report_image.py --md report.md --section "ترتيب النص عند النسخ" --out shot.png
"""
import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile


def section_lines(md: str, title: str) -> list[str]:
    lines = md.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().startswith("## ") and title in ln), None)
    if start is None:
        raise SystemExit(f"REFUSED — no section titled «{title}» in the report")
    out = [lines[start]]
    for ln in lines[start + 1:]:
        if ln.startswith("## "):
            break
        out.append(ln)
    return out


def to_html(lines: list[str]) -> str:
    """A Markdown sub-document, limited to what this report writes: headings, paragraphs, tables, bold."""
    body, table = [], []
    def flush():
        if not table:
            return
        rows = [r for r in table if not re.match(r"^\s*\|[\s:|-]+\|\s*$", r)]
        cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
        head = cells[0]
        out = ["<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"]
        for row in cells[1:]:
            out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
        out.append("</tbody></table>")
        body.append("".join(out))
        table.clear()
    for ln in lines:
        if ln.strip().startswith("|"):
            table.append(ln)
            continue
        flush()
        if ln.startswith("## "):
            body.append(f"<h1>{inline(ln[3:])}</h1>")
        elif ln.strip():
            body.append(f"<p>{inline(ln.strip())}</p>")
    flush()
    return "\n".join(body)


def inline(text: str) -> str:
    text = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", re.sub(r"`(.+?)`", r"<code>\1</code>", text))


def chrome() -> str:
    found = shutil.which("chrome") or shutil.which("google-chrome")
    if found:
        return found
    home = os.path.expanduser("~")
    for root, _dirs, files in os.walk(os.path.join(home, ".cache", "cft")):
        for name in files:
            if name == "Google Chrome for Testing":
                return os.path.join(root, name)
    raise SystemExit("REFUSED — no Chrome on PATH and none under ~/.cache/cft")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--section", default="ترتيب النص عند النسخ")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=1180)
    a = ap.parse_args()
    md = open(a.md, encoding="utf-8").read()
    doc = f"""<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8">
<style>
 body{{margin:0;padding:28px 34px;background:#fff;color:#111;
      font-family:"Somar",-apple-system,"Helvetica Neue",Arial,sans-serif;font-size:19px;line-height:1.7;
      width:{a.width - 68}px}}
 h1{{font-size:26px;margin:0 0 14px}}
 p{{margin:6px 0 12px}}
 table{{border-collapse:collapse;width:100%;margin:10px 0 4px;font-size:19px}}
 th,td{{border:1px solid #c9c9c9;padding:9px 12px;text-align:right}}
 th{{background:#f2f2f2;font-weight:700}}
 code{{font-family:ui-monospace,Menlo,monospace;font-size:16px}}
</style></head><body>{to_html(section_lines(md, a.section))}</body></html>"""
    tmp = os.path.join(tempfile.mkdtemp(prefix="pr14-shot-"), "report.html")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(doc)
    cmd = [chrome(), "--headless=new", f"--window-size={a.width},900", "--hide-scrollbars",
           "--force-device-scale-factor=2", f"--screenshot={os.path.abspath(a.out)}", f"file://{tmp}"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0 or not os.path.exists(a.out):
        print(r.stdout[-800:], r.stderr[-800:])
        raise SystemExit("REFUSED — the screenshot did not happen")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
