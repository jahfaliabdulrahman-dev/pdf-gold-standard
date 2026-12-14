# Code Review — reading-copy (final)

**Target:** `3de7e7a...05b2c46` (three-dot diff; 9 commits after the fixed point; reviewed HEAD `05b2c46`, merge SHA `befe15b`).
**Scope note:** the working tree had no uncommitted code when the final seats ran; `git diff 3de7e7a...05b2c46` is the reviewed range. The only later changes are this review and the delivery report.
**Context:** the branch builds an Arabic EPUB 3.3 reading copy from the rendered HTML markup that produced the PDF, binds it to the built PDF (manifest source/render hashes, page count, digest-derived UUID, modified date), uses an independent byte-level checker (14 guards, real EPUBCheck 5.4.0 and Ace 1.4.6), a PDF-glyph audit with a calibrated late-heading baseline, and a 36-control mutation suite. No PDF, HTML or CSS output changed.

## Verdict

**APPROVE** — the final three isolated seats (Standards / Spec / Structure) found **zero P0, zero P1 and zero P2** on `05b2c46` after the fix rounds. The previously open P2s (text-integrity subset comparison, page_start vs h1, rendered-hash discard, PDF date/UUID binding, caption parity, landmark fallback, audit header band, stale review/report evidence, external positive-vs-negative counting) are closed by cited code, and the final CI run `49246054332` on `05b2c46` is green with `reading-copy` success. No merge is performed here.

Blocking set: **none**.

## Standards

No P0/P1/P2 findings. The final Standards seat verified the text-integrity mask, exact source parity (missing and extra tokens), generated-heading/caption exceptions, and the checker's skip refusal. Residual P3 observations are recorded under `Declined to judge`; they do not block this change and do not reopen a closed defect.

## Spec

No P0/P1/P2 findings. The final Spec seat verified Option A binding, content preservation, semantic tables/code/headings, metadata/landmarks/bdi/PageContext, the 14 named guards, all seven audit categories asserted by CI, O1 (`cover → no role`) and O2 (`late-heading` both kinds, guide baseline 14 pages), no PDF/EPUB in the public tree, and no edits to build/postprocess/HTML/CSS/outputs.

## Structure

No P0/P1/P2 findings. The final Structure seat verified the layer split (rendered source → generator; EPUB bytes → independent checker; PDF glyphs → audit; subprocess mutation suite), one `read_binding`/`pdf_binding` authority, one `line_groups`, one `compare_page`, the `PageContext` boundary, and the CI orchestration. P3 residual duplications are listed under `Declined to judge` as future cleanup, not as open blocking findings.

## Declined to judge

- P3 `scripts/check_reading_copy.py:54,100,125,129,142` — unused `source_words`/`citable`/`tokens`/`epub_text`/`DPUB_ROLE` helpers survive from the PDF-derived checker; remove when `checker-bare` consumers are re-read. Not a blocker.
- P3 `scripts/reading_copy.py:79` — `xml_escape` is a small local helper; no current caller duplicates its behaviour. Not a blocker.
- P3 `scripts/reading_copy.py:457-470` — page 15 of the report is a level-1 TOC page with a level-2 child, so it renders `epub:type="part"`; the TOC says so, and no guard is wrong. Declared, not changed.
- P3 `scripts/check_reading_purity.py:26` — the purity command imports the checker for the source parser and `compare_page`; independence of the **product** is preserved (it imports no generator), and the rule has one owner. Declared.
- P3 `scripts/reading_audit.py:252` — a spec with no top furniture band gets the measured `(765,815)` default for running-header detection; a cover with no bands keeps no header test. Declared and exercised by `audit-late-heading`.

## Not proven (ما لم يُثبت)

- **Owner listening** — the three final EPUBs (`*-reading-copy-befe15b.epub`) have not been heard in `@Voice` or Apple Books; the acceptance remains open on that act. Not reviewed here.
- **Final CI freshness** — run `49246054332` on `05b2c46` is green (13/13, `reading-copy` success, `release` skipped), after rerunning `build-report-print` once for a transient text-layer hash mismatch; the exact green run and artifact are named in `REPORT.md`.
- **SAME evidence** — `SAME.txt` records the local `render_sha.py --same` results (17/17 ×3) between two independent builds; the CI job itself does not carry a pixel-diff step.
- **`@Voice` calibration** — the 228/221 and 138/192 paragraph table is a private-file measurement from the previous round; the committed fixture only proves the calibration path (`reference_total=3`).
- **`orphan-fragment=2`** — whether «المختلط» is a real defect at the owner's ear is the owner's call; the detector reports it and does not hide it.
- **Branch protection / required-check settings** — the aggregate `build` now includes `reading-copy`, but GitHub repository settings were not inspected.

## P-1 · sustainable recommendation

Make the source/render binding a **single exported contract** consumed by both the generator and the checker: `reading_copy.binding(pdf_path, spec)` returns `(rendered_sha256, source_sha256, page_count, modified, identifier)`, and the checker calls it instead of re-deriving the same five fields (currently it re-computes the identifier and source hash independently). Measure: one call site per field and one mutation that breaks each field. Do not add a second parser; keep `render_markup` as the only renderer.
