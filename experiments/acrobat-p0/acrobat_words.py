"""Measure Acrobat's own word extraction (getPageNumWords/getPageNthWord via AppleScript `do script`).

Acrobat is the reader the owner complained about; none of our Python engines reproduce its reading. This
script is the only measurement of that reader, so it must stay exact: words are carried as hex UTF-16 code
units because the AppleScript bridge mangles Arabic.

Usage:
    python acrobat_words.py FILE.pdf --pages 2,10 --json out.json
    python acrobat_words.py FILE.pdf --counts
"""
import argparse
import json
import subprocess
import sys

APPLESCRIPT = """
on run argv
    set target to item 1 of argv
    set js to item 2 of argv
    tell application id "com.adobe.Acrobat.Pro"
        close every document saving no
        open POSIX file target
        delay 1.5
        set res to do script js
        return res
    end tell
end run
"""

JS_COUNTS = ('(function(d){var o=[];for(var i=0;i<d.numPages;i++)o.push(d.getPageNumWords(i));'
             'return o.join(" ");})(this)')

JS_PAGE = ('(function(d){var p=%d,o=[];for(var n=0;n<d.getPageNumWords(p);n++){'
           'var w=d.getPageNthWord(p,n),s="";for(var i=0;i<w.length;i++){'
           'var h=w.charCodeAt(i).toString(16);while(h.length<4)h="0"+h;s+=h;}o.push(s);}'
           'return o.join("\\n");})(this)')


def run_js(pdf, js, timeout=120):
    proc = subprocess.run(["osascript", "-e", APPLESCRIPT, pdf, js],
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return proc.stdout.rstrip("\n")


def decode(hexword):
    if not hexword:
        return ""
    return "".join(chr(int(hexword[i:i + 4], 16)) for i in range(0, len(hexword), 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages", help="1-based, comma separated")
    ap.add_argument("--counts", action="store_true")
    ap.add_argument("--json")
    args = ap.parse_args()
    pdf = args.pdf
    out = {}
    if args.counts:
        counts = [int(x) for x in run_js(pdf, JS_COUNTS).split()]
        out["counts"] = counts
        print(" ".join(map(str, counts)))
    if args.pages:
        for page in [int(x) for x in args.pages.split(",")]:
            raw = run_js(pdf, JS_PAGE % (page - 1))
            words = [decode(x) for x in raw.split("\n")] if raw else []
            out[str(page)] = words
            print(f"page {page}: {len(words)} words", file=sys.stderr)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
        print(f"wrote {args.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
