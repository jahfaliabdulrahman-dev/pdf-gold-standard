# Code Review — reading-copy (round-2 final)

**Target:** `3de7e7a...7b19f0e` (three-dot diff; reviewed range commit count `git rev-list --count 3de7e7a..7b19f0e` = 20 code commits; reviewed HEAD `7b19f0e`, merge build SHA `e4bd48c`; delivery HEAD adds docs-only commits on top, so `git rev-list --count 3de7e7a..HEAD` at delivery = 20 + the docs-only delivery commits).
**Scope note:** the working tree had no uncommitted code when the final seats ran; `git diff 3de7e7a...7b19f0e` is the reviewed range and the 51 extracted XHTML pages of the CI-built EPUBs (`final-e4bd48c-pages/`) were read page by page. The only later changes are this review, the delivery report, `SAME.txt` and the CI `check-*.json` copies.
**Context:** the branch builds an Arabic EPUB 3.3 + Accessibility 1.1 reading copy from the rendered HTML markup that produced the PDF, binds it to the built PDF (manifest source/render hashes, page count, digest-derived UUID, modified date), uses an independent byte-level checker (14 guards, real EPUBCheck 5.4.0 with `-u` 0 usage and Ace 1.4.6 with `-E` + report.json), a PDF-glyph audit with a calibrated late-heading baseline, and a 55-negative-control mutation suite. No PDF, HTML or CSS output changed.

## Verdict

**APPROVE** — the final three isolated seats (Standards / Spec / Structure) found **zero P0, zero P1 and zero P2** on `7b19f0e` against the updated round-2 brief and the 51 delivered XHTML pages. Every previously reported P1/P2 is closed by cited code, delivered pages and named controls: phrase-level `<bdi>` isolation, no `h1` hoist + ordered parity, empty-inline/dangling-dot/type-scale/grouped-lists/`backmatter` cleanup, live TOC and whole-row reference links, real labelled form controls, relation-based guards (`spec.REF_URLS` order, printed TOC target, DOM label/control pairing), reason-checked forged-binding controls, purity witness scoped to report page 5, single-digit parity, `pageBreakMarkers` (no `printPageNumbers`), EPUBCheck `-u` + 0 usage, Ace `-E`, the structural guards extracted to `scripts/reading_structure_guards.py` (checker 924 lines), and the unified in-repo `skill/arabic-rtl-epub/` (8/8 references, zero personal paths, corrected to `backmatter` / `cover → No Role` / grouped `<bdi>`). The final CI run `49277353822` on `7b19f0e` (merge `e4bd48c`) is green: 13/13 SUCCESS (`release` skipped), with `reading-copy` success and `check-*.json` 14/14 ×3, 0 skipped, EPUBCheck `0/0/0/0 usage`, Ace `20/20 assertions pass` ×3. No merge is performed here.

Blocking set: **none**.

## Standards

No P0/P1/P2 findings. The final Standards seat reviewed the diff, changed scripts and the `skill/arabic-rtl-epub/` tree (1:1 reference index, zero `/Users` or `~/.hermes` paths, unified rules and mutation matrix), then re-ran the gate and validators against the three delivered archives: checker 14/14 PASS with 0 SKIP each, EPUBCheck 5.4.0 `-u` `0 fatals / 0 errors / 0 warnings / 0 infos / 0 usages`, purity PASS (17/14/14 witnesses), 14-guard names intact, no dead helpers or owner paths, mutation tally honest at 55 negative + 1 calibration + 2 external. Residual P3 observations are recorded under `Declined to judge`; they do not block this change and do not reopen a closed defect.

## Spec

No P0/P1/P2 findings. The final Spec seat verified every requirement of the updated round-2 brief (107 lines: §0 sources, §1 P1-1/P1-2/P1-3 incl. P1-3.5 `backmatter`, §2 P2-1..P2-4, §3 P3, §4 skill unification, §5 acceptance) against the code, all 51 extracted XHTML pages and the CI run metadata: 0 adjacent split `<bdi>`, 0 `h1` before eyebrow/div-badge, 0 empty inline tags, 0 dangling `·`, 0 consecutive singleton lists, one grouped `<dl>`/`<ul>` per list, TOC rows linked to `page-NN.xhtml#page-N`, reference rows one live link wrapping title+sub in `spec.REF_URLS` order, three labelled controls per book, page-17 `<section epub:type="backmatter">` with no role, `pageBreakMarkers` in every OPF, literal purity lines (`17 witnesses` guide, `14 witnesses` reports), `render_sha --same` 17 vs 17 page(s) ×3 against the run's PDF artifacts, and the three delivered archives byte-identical to the CI artifact of run `49277353822`. The post-gate docs rewrite (`REPORT.md`/`REVIEW.md`/`SAME.txt`) is not reviewed here; it closes on the docs commit and the `check_review_report.py` gate.

## Structure

No P0/P1/P2 findings. The final Structure seat verified the design left better: `scripts/reading_structure_guards.py` (216 lines, imports only `os`/`re`, never the generator or checker) owns the per-page structural and cross-page relation guards; `check_reading_copy.py` is 924 lines (under the 1k gate) and `reading_copy.py` 955; the checker still imports no generator; row-run grouping has one owner (`render_children` handles both containers and sibling rows); `is_skipped` is the single decoration predicate; TOC/reference links are generated from printed page numbers and `spec.REF_URLS`; backmatter/pageBreakMarkers/`-u`/`-E` are wired and covered by reason-asserting mutations (`mut-backmatter-as-cover`, `mut-backmatter-as-backcover`, `mut-feature-printpagenumbers`, `mut-swapped-ref-url`, `mut-toc-unlinked`, `mut-dropped-field`, `mut-swapped-field-label`); artifact scans over all 51 pages found no structural defect and `structure_problems`/`link_relation_problems` returned 0 problems ×3. P3 residual observations are listed under `Declined to judge`, not as blocking findings.

## Declined to judge

- P3 `scripts/reading_copy.py:130` — `inline(node, code=...)` is never called with `code=True`; the branch is unreachable because `.code` goes through `render_code`. Tag: مُثبت
- P3 `scripts/reading_copy.py:540-541` — `render_insight` is a one-line pass-through to `render_joined(el, "insight")`. Tag: مُثبت
- P3 `scripts/reading_copy.py:686,730,261-267` — unused `total`/`toc` parameters and unused `PageContext.page`. Tag: مُثبت
- P3 `scripts/reading_copy.py:810-839` vs `scripts/check_reading_copy.py:301-320` — the `/ModDate` + XMP date parser is duplicated and the checker copy lacks the producer's range validation; one shared pure parser would remove the drift. Tag: مُثبت
- P3 `scripts/reading_structure_guards.py:213-215` — the `REF_URLS` comparison is gated on `if expected`; compare unconditionally so a spec without declared URLs rejects stray external links. Tag: مُثبت
- P3 `scripts/test_reading_copy.py:170-172` — a missing report PDF silently drops the report-page negative controls (no SKIP line); CI always supplies it, so this is a local-run honesty gap. Tag: مُثبت
- P3 `scripts/reading_structure_guards.py:1-5` — docstring “one owner for every structural rule” overclaims while heading/table/role/rtl/css guards still live in `check_reading_copy.py`. Tag: مُثبت
- P3 `scripts/reading_audit.py:299-301` — recomputes `rows_of(...)` already computed earlier in the same function. Tag: مُثبت
- P3 `scripts/reading_pdf.py:15-16` — docstring says the ×0.75 font-size normalisation is asserted in the test suite, but no such assertion was found. Tag: مُثبت
- P3 `scripts/check_reading_copy.py:836-847` and `scripts/test_reading_copy.py:477` — EPUBCheck prints `0 usages` (plural) while the regex/detail use `usage`; it passes only as an unanchored prefix. Tag: مُثبت
- P3 `skill/arabic-rtl-epub/SKILL.md:101` — procedure 10 still omits `0 usage` although rule 11, Pitfall 4 and Verification require it. Tag: مُثبت
- P3 `README.md:19,36-42` — repo map lists only `skill/arabic-rtl-pdf/`; the new in-repo `skill/arabic-rtl-epub/` is not listed. Tag: مُثبت

## Not proven (ما لم يُثبت)

- **Post-gate docs commit** — this `REVIEW.md`, the rewritten `REPORT.md`, the refreshed `SAME.txt` and the copied CI `check-*.json` are the delivery docs on top of `7b19f0e`; they were not reviewed by the seats (explicitly out of the reviewed range) and close on `python3 scripts/check_review_report.py reports/reading-copy-2026-12-14/REVIEW.md` plus the docs-commit CI run.
- **Final CI freshness** — run `49277353822` on `7b19f0e` completed 13/13 SUCCESS (`release` skipped, `reading-copy` success) after the seats returned; verified from GitHub run metadata. The docs-only delivery commit carries its own CI run recorded in the PR log.
- **Owner listening** — the three final EPUBs (`*-reading-copy-e4bd48c.epub`) have not been heard in `@Voice` or Apple Books; the acceptance remains open on that act. Not reviewed here.
- **Cryptographic binding seat re-derivation** — the seats verified the EPUB pages byte-identically against a rebuild from `7b19f0e` and the CI `check-*.json`, but the CI-run PDFs were not in the review checkout, so digest-derived `dc:identifier` / `dcterms:modified` equality was established by the CI gate records, not recomputed by a seat.
- **SAME evidence** — `SAME.txt` records the local `render_sha.py --same` results (17 vs 17 page(s) ×3, exit 0) on `7b19f0e`; the CI job does not carry a pixel-diff step.
- **`@Voice` calibration** — the 228/221 and 138/192 paragraph table is a private-file measurement from the earlier round; the committed fixture proves only the calibration path (`reference_total=3`).
- **`orphan-fragment=2`** — whether «المختلط» is a real defect at the owner's ear is the owner's call; the detector reports it and does not hide it.
- **Branch protection / required-check settings** — the aggregate `build` includes `reading-copy`, but GitHub repository settings were not inspected.

## P-1 · sustainable recommendation

Give every bound field and structural relation one shared pure contract and one named failure code: extract the `/ModDate`+XMP parser, the Arabic-digit map and the page/URL/label relations into a single small module imported by both generator and checker (without either importing the other), and make every negative control assert the reason code rather than just the guard name. Measure: one definition per parser/map (`grep -c` == 1), the four forged-binding controls plus the swapped/link/label controls still red by code, and deleting one guard turns its named control red. Not yet implemented.
