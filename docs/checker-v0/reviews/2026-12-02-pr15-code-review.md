# Code Review Closure — PR-15 stage A (`feat/form-field-appearance`)

**Target:** `c3ed4ca...ddf1d6c` (eight commits; 179 files; 15,371 insertions; this report is a docs-only commit after the reviewed head). **First round:** three isolated seats on `c3ed4ca...8d839f7`; four delta rounds followed. The full seat transcripts are the review of record; this report closes every P0–P3 item and names the declared limits. **The measured code is `ddf1d6c`.** No checker code is in this PR.

## Verdict

**APPROVE** — no P0/P1/P2 open. The eight blocking/near-blocking classes (the literal rule was not the shipped evaluator; the shaped guard untested; `ap_forms` absent; the order/pair match only Arabic letters; the hand-transcribed `fields.json`; the eye provenance; the source_sha chain; the install gate) are closed by tests that exercise them. The stage A stop is respected: no code in `arabic_pdf_check`.

## Standards

1. **P1 · the shipped `checker` code did not consume the literal rule; the report could disagree with itself.** `scripts/pr15_fields.py` now has `literal_fire`/`raw_fire`/`would_fire`; `human_review.counts` and the 77 tests consume them; `fields.json` carries `rule_inputs` per field. Evidence: `literal_fire` at `pr15_fields.py:639`; `test_pr15_fields.py` 77 PASS. Tag: مُثبت.
2. **P1 · the shaped false-positive guard was not tested on a non-symbolic appearance.** `scripts/test_pr15_fields.py:177` — the shaped fixture is `/Flags 32`; a separate symbolic fixture exercises the `/Symbolic` refusal; the pypdf-like fixture separates literal from raw. Tag: مُثبت.
3. **P2 · `ap_forms` was absent as an explicit counter and `rule_inputs` was missing.** `scripts/pr15_fields.py:784` — every field carries `ap_forms` with the six keys and explicit zeros, plus `rule_inputs` (literal/raw/guarded) and the rule inputs; the evidence test asserts the derived views equal `forms`. Tag: مُثبت.
4. **P2 · the appearance-to-value comparison ignored order and non-letter characters.** `scripts/pr15_fields.py:803` — `ap_matches_value` now compares the full x-ordered sequence (letters, digits, punctuation; whitespace stripped) with `/V`; the reversed `cm` and top-level `/Matrix` fixtures are refused; a same-letters/different-digit fixture is refused. Tag: مُثبت.
5. **P2 · `/DA` was in the interpretation chain, and pypdf was described as an empty AP.** `docs/checker-v0/measurements/pr15/README.md:12` — the probe reads `/AP` only; LibreOffice (empty AP + NeedAppearances), pypdf-true (Helvetica `?` + NeedAppearances) and pypdf-false (same AP, no flag) are separated in the README and the human page. Tag: مُثبت.
6. **P2 · `fields.json` was hand-transcribed.** `scripts/pr15_collect.py:1` — `scripts/pr15_collect.py` generates it; the test runs the generator and asserts JSON equality, the exact label set, the label set of `eye-verdicts`, the `(label, field)` pair set, and the canonical rule values. Tag: مُثبت.
7. **P2 · the source_sha chain was snapshot-to-snapshot and the install could not refresh it.** `scripts/pr15_verdicts.py:47` — `pr15_verdicts.py` is a check by default and refuses a stale source; `--accept-eye` is the explicit attestation after the agent re-read the crops; `build_all` stages the accepted verdicts, renders the strict page, copies the evidence and writes the committed verdicts last. Tag: مُثبت.
8. **P2 · the install gate was one-directional and untested.** `scripts/pr15_verdicts.py:31` — label and `(label, field)` set equality both ways; a fields copy with an unread label or an orphan verdict exits 1; a verdicts copy missing a field exits 1; the tests drive the gate via subprocess (consistent 0, stale 1, accept 0/rewrites, unread/orphan/missing-field 1). A refused `human_review` writes nothing; `--allow-stale` is the inspection page only. Tag: مُثبت.
9. **P3 · the UCD count was 547/2,255.** `docs/checker-v0/measurements/pr15/README.md:33` — the README now states 546 ranges and 3,057 code points; the sha256 is pinned. The earlier 547/2,255 is retracted. Tag: مُثبت.
10. **P3 · `population.json` could carry owner values.** `docs/checker-v0/measurements/pr15/population.json:1` — it carries counts and markers only; the owner-name/device-path guards scan 738 paths with 0 leaks. Tag: مُثبت.

## Spec

11. **P1 · the eye verdicts were attributed to the owner, not the agent.** `scripts/human_review.py:67` — `eye-verdicts.json` names `reader: agent:vision_analyze`, `read_at`, and per-file `source_sha256`; every field has a 300 dpi crop in `eye/crops/` (136 files); the page states the assignment's eye is the agent's. Tag: مُثبت; the per-field vision-call log remains Not proven.
12. **P1 · the −6 and the pypdf mechanism were inaccurate.** `docs/checker-v0/measurements/pr15/README.md:228` — the measured population is 155 (clean 66 + house 4 + owner 55 + owner-tmp 14 + zatca 16); the declared 161 differs by 4 clean cases absent from `conformance/corpus` (66, all present) and 2 calibration/owner files that cannot be separated without `calibration.json` — **مجهول**, no missing file proven. LibreOffice leaves an empty AP; pypdf-true/false write a Helvetica AP drawing `?????` (not empty); Preview/PDFKit is shaped and the literal rule is a false positive it catches. Tag: مُثبت for the measured files; the 2 files are **مجهول**.
13. **P2 · the table's numbers had no generator/command.** `scripts/pr15_collect.py:1` — `pr15_collect.py`, `human_review.py`, `pr15_verdicts.py` and `build_all.sh` are named; the `fields.json` command is runnable; the evidence test pins it. Tag: مُثبت.
14. **P2 · `join_pairs`/`glyph_order` were not fully measured.** `scripts/pr15_fields.py:640` — `DerivedJoiningType-18.0.0.txt` (546 ranges, 3,057 code points) is pinned; `join_pairs` for the five fields is 11/11/14/0/17; the reversed/`cm`/`/Matrix` fixtures are refused. Tag: مُثبت.
15. **P2 · `ap_forms`/`rule_inputs` absent.** `scripts/pr15_fields.py:784` — see Standards 3; every field has both. Tag: مُثبت.
16. **P3 · the eye crops were not full-resolution per field.** `scripts/eye_check.py:166` — 136 crops (every field × three viewers) plus the control page; `eye_check --built-dir` writes under `$OUT`; the full-sheet links are `eye/<label>-sheet.png`. Tag: مُثبت.
17. **P3 · `build_all` had a hardcoded `/tmp/pr15-lo`.** `docs/checker-v0/measurements/pr15/scripts/build_all.sh:20` — it takes `OUT`, passes `--built-dir`, fails on a missing producer, and has `--install`/`--install-only`. Tag: مُثبت.
18. **P3 · the Spec delta's source_sha P2.** `scripts/test_pr15_fields.py:346` — see Standards 7; live fixture hashes are compared in the test; the mutation control is not the real guard but the live hash is. Tag: مُثبت.

## Structure

19. **P1 · one evaluator, one artifact, one build path.** `scripts/pr15_fields.py:639` — `literal_fire`/`raw_fire`/`would_fire` are the only rule; `fields.json` is generated and compared; `ap_forms`/`forms`/`rule_inputs`/`summary` are asserted consistent; the single-file table prints literal/raw/guarded. The `(label, field)` eye gate and the staged verdicts close the last two install paths. Tag: مُثبت.
20. **P2 · the top-level AP `/Matrix` was ignored.** `scripts/pr15_fields.py:740` — `analyze_field` passes `normal.get("/Matrix")` as the initial ctm; the synthetic flip-`/Matrix` fixture yields `glyph_order == "reversed"` and the guard refuses; the `cm` fixture remains. Tag: مُثبت.
21. **P2 · the eye page could render old verdicts.** `scripts/human_review.py:67` — `human_review` compares the source_sha and the full pair set; stale => the rows say "غير مُتحقق" and exit 1; the install renders strictly from the staged file; the committed verdicts are written last. Tag: مُثبت.
22. **P3 · the 1k file gate.** `scripts/pr15_fields.py:960` — `pr15_fields.py` is 960 lines (40 under); the next rule branch trips it; the P-1 split is the headroom follow-up. Tag: مُثبت.

## Declined to judge / declared limits

- **The stage-B checker code** (the signal, thresholds, names) is not in this PR; stage B is stopped until the owner's decision.
- **The exact byte reproducibility of the producers** (PDFKit/LibreOffice dates) is not claimed; the live hash test guards the committed pair, not future bytes.
- **The binary PDFs/PNGs** were not reviewed as code; the eye and the probe are the review.
- **The pre-existing untracked `IDEA.md` and `linux4-signals.json`** are not in the diff and are not judged.

## P-1 — one sustainable recommendation

**Generate the README §3/§5 tables from `fields.json` in one command, and assert every cell equals its JSON source.** The `human-review.html` is generated, `fields.json` is generator-checked, but the README tables are still hand-transcribed — the last place a number can drift from the artifact. Follow-up, not blocking.

## Not proven

- **The 2 calibration/owner files in the −6** — unknown without `calibration.json`; ends with that file or the owner's disambiguation.
- **The agent's individual vision calls** — `reader`/`read_at` are a declaration, not a per-field log; ends with a logged call per field.
- **The A original's font confound** — A is non-embedded; MuPDF shows a garbled render; the split between the producer's AP and the renderer cannot be fully attributed; ends with an embedded-font A variant.
- **The `code_verdict` completeness** — a producer could use the same code for every position and still be shaped; no counterexample is claimed; ends with a producer that separates positions only by glyph outline.
- **The type0 broken appearance** — no sample; the table says «لا حكم»; ends with a type0 fixture.
- **The pypdf `?????` source path** — measured in three viewers, not traced to the pypdf/font source; ends with the library's code path.
- **The A/C origin** — the generator is in `tmp-forms/` outside git; only the committed hashes are available; ends with the scripts or the owner's origin.
- **The mac/Linux measurement** — the build is macOS/Swift/PDFKit/LibreOffice; the CI runs the pure-Python test only; ends with a Linux build.
- **The full install atomicity** — the verdicts are staged and written last; a mid-copy failure can still leave other files partially copied; ends with a directory-level replace.
- **`test_ci_test_list` PR-12 witness** — the logged-head file is absent in this clone; pre-existing.

## Next steps

1. The owner reads the stage A table and the options 1–5; chooses the stage B scope (or stops).
2. Do not merge the checker; the PR contains measurement artifacts only. The owner/Claude merges after the decision.
3. The P-1 (README tables) and the 1k split are the follow-ups before stage B.
