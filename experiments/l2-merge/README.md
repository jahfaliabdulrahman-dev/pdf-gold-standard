# L-2 marker-merge experiment

Candidate from the 2026-12-12 review: inside one tagged MCID, on one baseline, merge
consecutive `/ReversedChars` runs when nothing but text-state/positioning operators sits
between them. Only the boundary markers are removed; every show string and every position
stays byte-identical.

## Commands

```bash
# what the rule would do (no output file); --expect refuses a silent drop in groups
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf --report --expect 57

# apply it
.venv/bin/python experiments/l2-merge/merge_reversed.py guide-v2-ar.pdf -o guide-l2.pdf --expect 57

# prove the candidate stream is the base stream minus exactly marker edits (independent of analyse)
.venv/bin/python experiments/l2-merge/merge_reversed.py --verify guide-v2-ar.pdf guide-l2.pdf --expect 123

# pixels (PDFium from render_sha + MuPDF), reader pages/words, ParentTree; exits 1 on a required movement
.venv/bin/python experiments/l2-merge/measure_l2.py guide-v2-ar.pdf guide-l2.pdf

# synthetic guard: two mergeable, six blocked, malformed Tm, and two marker-span checks
.venv/bin/python experiments/l2-merge/test_merge_rule.py
```

`--verify` prints `123 boundary pair(s) / 246 marker edit(s)` for the guide and
`142 / 284` for the report and print edition; it refuses a run that removed
nothing. Use `--expect 0` only for the explicit idempotence check
(`--verify guide-l2.pdf guide-l2.pdf --expect 0`). For the report and print
edition use `--expect 85` when applying and `--expect 142` when verifying.

## Scope (measured on the p27 builds)

| document | merge groups | regions merged | boundaries removed | marker edits removed |
| :-- | --: | --: | --: | --: |
| guide | 57 | 180 | 123 | 246 |
| report | 85 | 227 | 142 | 284 |
| report-print | 85 | 227 | 142 | 284 |

The round report is `reports/l2-merge-2026-12-12/REPORT.md`. This directory is an
experiment, not yet part of `build.py`/`fix_text_layer.py`; integration waits for review.
The integration target is a ~30-line function at `fix_text_layer.join_lines`'s `RUN_GAP` site
(keeping the y/MCID predicates), not this page rewriter — see the report's P-1.
