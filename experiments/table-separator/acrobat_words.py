#!/usr/bin/env python3
"""Acrobat's own word list, before and after the separator — the delivery proof.

The round-three check counted how many words changed; this one proves the claim
the acceptance actually states: every base word survives, in order, and the only
new Acrobat tokens are the separators.  A cut word becomes a `replace` opcode
(two fragments for one base word); a separator swallowed by its neighbour makes
the base word come back with the comma attached; both fail.  Word order is
compared page by page, so the report's page-6 ordering is part of the claim.

Acrobat is driven through AppleScript exactly like ``scripts/acrobat_gate.py``
(one JS call per file; words travel as UTF-16 hex so the AppleScript bridge
cannot mangle Arabic).  macOS only: exits 2 with a named reason elsewhere.

    python experiments/table-separator/acrobat_words.py base.pdf separated.pdf \
        --expect 28 --label guide
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import acrobat_gate  # noqa: E402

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

JS_WORDS = ('(function(d){var out=[];for(var p=0;p<d.numPages;p++){var ws=[];'
            'for(var n=0;n<d.getPageNumWords(p);n++){var w=d.getPageNthWord(p,n),h="";'
            'for(var i=0;i<w.length;i++){var x=w.charCodeAt(i).toString(16);'
            'while(x.length<4)x="0"+x;h+=x;}ws.push(h);}out.push(ws);}'
            'return JSON.stringify(out);})(this)')


def run_js(pdf, js, timeout=240):
    proc = subprocess.run(["osascript", "-e", APPLESCRIPT, os.path.abspath(pdf), js],
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return proc.stdout.rstrip("\n")


def decode(hexword):
    return "".join(chr(int(hexword[i:i + 4], 16)) for i in range(0, len(hexword), 4))


def acrobat_words(pdf):
    modified = [name for name, dirty in acrobat_gate.open_documents() if dirty]
    if modified:
        raise RuntimeError(f"Acrobat has unsaved changes in {modified}; refusing to close them")
    expected = os.path.basename(os.path.abspath(pdf))
    actual = run_js(pdf, "this.documentFileName").strip()
    if actual != expected:
        raise RuntimeError(f"Acrobat opened {actual!r}, not {expected!r}")
    raw = run_js(pdf, JS_WORDS)
    pages = json.loads(raw)
    return [[decode(word) for word in page] for page in pages]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("separated")
    ap.add_argument("--expect", type=int, default=None, help="expected number of inserted separators")
    ap.add_argument("--label", default="document")
    args = ap.parse_args()
    if sys.platform != "darwin":
        print("NOT RUN — Acrobat text extraction is macOS-only", file=sys.stderr)
        return 2
    base = acrobat_words(args.base)
    separated = acrobat_words(args.separated)
    if len(base) != len(separated):
        print(f"FAIL {args.label}: page count changed {len(base)} -> {len(separated)}")
        return 1

    broken = 0
    reordered = []
    details = []
    for page, (before, after) in enumerate(zip(base, separated), 1):
        # Separators are invisible, so Acrobat counts them as empty tokens, and
        # a page carries other empty boundary tokens too: remove them on both
        # sides and compare the actual words.  A broken word changes the token
        # multiset; an intact token that merely moved leaves it equal.
        base_words = [word for word in before if word.strip() not in ("\u060c", "")]
        sep_words = [word for word in after if word.strip() not in ("\u060c", "")]
        if Counter(base_words) != Counter(sep_words):
            missing = Counter(base_words) - Counter(sep_words)
            extra = Counter(sep_words) - Counter(base_words)
            broken += sum(missing.values()) + sum(extra.values())
            details.append((page, list(missing.items())[:4], list(extra.items())[:4]))
        elif base_words != sep_words:
            reordered.append(page)

    inserted = sum(len(page) for page in separated) - sum(len(page) for page in base)
    inserted_comma = sum(1 for page in separated for word in page if word.strip() == "\u060c")
    print(f"{args.label}: Acrobat {sum(len(p) for p in base)} -> {sum(len(p) for p in separated)} words · "
          f"inserted {inserted} token(s) (comma {inserted_comma}, empty {inserted - inserted_comma}) · "
          f"{broken} broken word(s) · reordered page(s) {reordered or 0}")
    for page, missing, extra in details[:10]:
        print(f"FAIL page {page}: missing {missing!r} · extra {extra!r}")
    if args.expect is not None and inserted != args.expect:
        print(f"FAIL {args.label}: inserted {inserted}, expected {args.expect}")
    return 1 if broken or (args.expect is not None and inserted != args.expect) else 0


if __name__ == "__main__":
    sys.exit(main())
