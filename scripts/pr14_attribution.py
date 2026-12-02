#!/usr/bin/env python3
"""Print, for the named files, every judged reader's reversal counts — the input the attribution rule reads.

The rule (declared before this was run): when EVERY judged reader on a file carries the signal, the defect is
the file's, not the program's. This script only reports the counts; the rule itself lives in `blind.py`.

Usage: env -u PYTHONPATH OWNER_CORPUS_DIR=… .venv/bin/python scripts/pr14_attribution.py owner-41 owner-51
"""
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))

from conformance import readers                                        # noqa: E402
from conformance.checks import lexical, partial_reversal, segment_order  # noqa: E402
from conformance.readers import isolate                                # noqa: E402

from pr14_measure import population                                    # noqa: E402


class Args:
    cases_dir = os.environ.get("CASES_DIR", "/tmp/cases-a")
    owner_dir = os.path.expanduser(os.environ.get("OWNER_CORPUS_DIR", ""))
    owner_tmp = os.path.join(REPO, "owner-tmp")
    skip_owner = False
    only = ""


def main() -> int:
    want = set(sys.argv[1:])
    lexicon = lexical.lexicon(lexical.SHIPPED_DATA)
    files = [f for f in population(Args) if not want or f[1] in want]
    out = {}
    for group, label, path in files:
        ok, _missing = readers.available()
        texts = {n: readers.text_many(n, [path])[0] for n in ok}
        pages = {}
        for n in ok:
            pgs = readers.pages_many(n, [path])
            if pgs:
                pages[n] = pgs[0]
        ref = segment_order.reference_pages(isolate.boxes(readers.GEOMETRY_READER, path))
        rows, _ = partial_reversal.evaluate(texts, lexicon, ref, pages)
        out[label] = {n: {"words_judged": r.get("words_judged"), "letter_reversed": r.get("letter_reversed")}
                      for n, r in sorted(rows.items())}
        print(label, json.dumps(out[label], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
