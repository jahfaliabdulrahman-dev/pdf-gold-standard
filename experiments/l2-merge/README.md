# L-2 marker-merge experiment

Candidate from the 2026-12-12 review: inside one tagged MCID, on one baseline, merge
consecutive `/ReversedChars` runs when nothing but text-state/positioning operators sits
between them. Only the boundary markers are removed; every show string and every position
stays byte-identical.

## Commands

```bash
# what the rule would do (no output file)
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf --report

# apply it
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf -o guide-l2.pdf

# prove the candidate stream is the base stream minus exactly the planned marker bytes
.venv/bin/python experiments/l2-merge/merge_reversed.py --verify guide-v2-ar.pdf guide-l2.pdf

# pixels (PDFium + MuPDF), reader pages/words, ParentTree
.venv/bin/python experiments/l2-merge/measure_l2.py guide-v2-ar.pdf guide-l2.pdf
```

## Scope (measured on the p27 builds)

| document | merge groups | regions merged | boundary pairs removed |
| :-- | --: | --: | --: |
| guide | 57 | 180 | 123 |
| report | 87 | 241 | 154 |
| report-print | 87 | 241 | 154 |

The round report is `reports/l2-merge-2026-12-12/REPORT.md`. This directory is an
experiment, not yet part of `build.py`/`fix_text_layer.py`; integration waits for review.
