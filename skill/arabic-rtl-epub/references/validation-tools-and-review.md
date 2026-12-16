# Validation Tools, Gate Wiring, and Isolated Review

Sources: EPUBCheck v5.4.0 README + wiki (Running) + `MessageBundle.properties`; Ace by DAISY 1.4.6 site (installation, running, CLI, configuration, JSON report, EPUB rules); pdf-gold-standard repo CI (`build-pdf.yml` on the reading-copy branch) and `scripts/check_reading_copy.py` docstring; `verification-discipline` and `code-review-elite` skills.

## 1. EPUBCheck 5.4.0 (official conformance checker)

- Official conformance checker for EPUB publications; maintained by DAISY on behalf of W3C; latest production-ready release v5.4.0; validates EPUB 2 and EPUB 3. README: "EPUB 3 publications are checked against the EPUB 3.4 specification" for v5.4.0 — pin the version explicitly in CI.
- Install: download `https://github.com/w3c/epubcheck/releases/download/v5.4.0/epubcheck-5.4.0.zip`, verify a pinned SHA-256, unzip; run `java -jar epubcheck.jar <file.epub>`.
- Useful options (wiki): `--json <file>` assessment JSON; `--failonwarnings` exit 1 when warnings present; default exit 1 when errors found, 0 when none; `--out`, `--xmp`, `--quiet`, `--help`.
- Message IDs printed by v5.4.0 (the `MessageId` enum key uses underscores, e.g. `RSC_005("RSC-005")`; the report code uses hyphens): `PKG-005` (extra field in mimetype header), `PKG-006` (mimetype missing/not first), `PKG-007` (mimetype content wrong), `PKG-010` (spaces in file name), `PKG-012` (non-ASCII file name), `RSC-002`/`RSC-003` (container/rootfile), `RSC-005` (error while parsing file), `OPF-002` (OPF not found), `ACC-005`/`ACC-006`/`ACC-012` (table th/thead/caption).
- House gate: **0 fatal · 0 error · 0 warning** and **0 usage** per file (parse `--json` output rather than eyeballing console text). Run with `-u` / `--usage`: an unrecognized `epub:type` value such as `backcover` prints only `USAGE(OPF-088)` and stays invisible without `-u`. One declared exception: when the spec declares `EPUB_EMBED_FONTS`, EPUBCheck 5.4.0 emits one `USAGE(CSS-028)` per descriptor inside `@font-face` (4 × declared faces; w3c/epubcheck#1741) — the repo checker permits only those and fails every other usage or a count mismatch; anything else still requires 0 usage.

## 2. Ace by DAISY 1.4.6 (accessibility checker)

- Install: Node 20 required (22 recommended); `npm install @daisy/ace -g`; verify `ace --version` prints `1.4.6`. No-install alternative: `npx --yes @daisy/ace@1.4.6`.
- Run: `ace /path/book.epub` prints JSON to stdout, saves nothing. `ace -E --outdir <dir> <book.epub>` writes `report.json` and `report.html` (creates the dir; `--force` overwrites non-empty output). `-E, --exiterror2` exits 2 on validation errors; config `cli.return-2-on-validation-error` (default `false`) does the same persistently. House rule: invoke Ace with `-E` **and** read `report.json` (outcome + every assertion), never the exit code alone.
- Exit codes: 0 when complete, 1 when an execution error prevented checking — "these return codes do not indicate whether there were violations in the publication". House gate: **0 failed assertions** in `report.json` (do not equate exit 0 with clean).
- EPUB-specific rules (Ace EPUB rules page): `metadata-accessmode`, `metadata-accessibilityfeature`, `metadata-accessibilityhazard` (serious missing); `metadata-accessibilitysummary`, `metadata-accessModesufficient` (moderate missing); `metadata-accessibilityfeature-invalid`, `metadata-accessibilityhazard-invalid`; `metadata-accessibilityFeature-printPageNumbers-nopagelist` (missing authored page list when `pageNavigation` present); `metadata-accessibilityFeature-printPageNumbers-nopagebreaks`; `epub-pagelist-broken`, `epub-pagelist-missing-pagebreak`; `epub-toc-order`; `epub-title`; `epub-lang`; `epub-pagesource` (missing `dc:source`/`pageBreakSource` when reflowable EPUB has authored page list, serious).
- Ace's HTML rules are axe-core (DAISY fork v4.10.2_DAISY) plus two EPUB-specific rules: `epub-type-has-matching-role` and `pagebreak-label`.
- JSON report (`report.json`): `earl:report` with `outlines`, `data`, `properties`, `earl:testSubject`, `a11y-metadata`, `assertions` (each `earl:assertion` lists failed tests). Count assertions programmatically; never trust the console tail.

## 3. Repo gate pattern (pdf-gold-standard reference implementation)

- `scripts/reading_copy.py <built.pdf> <out.epub> [--spec nav_spec]` — builds the reading-copy EPUB from the rendered HTML that produced the PDF (NOT from the PDF text layer), supports `--spec` per document (`nav_spec` / `report_spec` / `report_print_spec`).
- `scripts/check_reading_copy.py <epub> --source-pdf <pdf> --spec <spec> [--json report.json] [--epubcheck <jar>] [--ace <cmd>]` — independent gate: reads the finished EPUB, never imports the generator; 15 EPUB guards (including `embedded-fonts` when `EPUB_EMBED_FONTS` is declared); refuses to run silently when external guards are skipped (`--allow-skip` for local-only runs). CI wires `--epubcheck /tmp/epubcheck-5.4.0/epubcheck.jar --ace "npx --yes @daisy/ace@1.4.6"`.
- `scripts/test_reading_copy.py` — negative-mutation suite: every guard must FAIL by name (`exit != 0` + `FAIL <check-name>`) when its defect is injected.
- `scripts/reading_audit.py <pdf> [--spec …] [--json …] [--reference-epub …]` and `scripts/check_reading_purity.py <epub> --spec …` — calibrated `@Voice` reading audit and source-word purity (zero forbidden witnesses, zero lost source words).
- CI runs the three pipelines explicitly: build `guide/report/report-print` → EPUBCheck 5.4.0 (pinned SHA-256) → `check_reading_copy.py` → purity → reading audit → negative mutations. Use the repo's own commands; never write a second checker beside an existing one.
- If no repo gate exists: write the checks in a stdlib-only script outside the generator (so the checker may not import it), one function per guard returning PASS/FAIL with a stable name; add a `--json` summary; keep the same guard names so mutations can target them.

## 4. Gate hardening — make the gate fail before trusting it

- Every guard gets a negative mutation. The test harness builds/mutates an artifact, runs the gate as a subprocess, asserts exit != 0 AND the exact failure name in output. A gate never observed failing is unverified.
- Mutations cover at least: `mimetype` deflated / not first (`PKG-006`/`PKG-007`), non-ASCII path (`PKG-012`), `&nbsp;` entity (`RSC-005`), missing `page-progression-direction`/`dir="rtl"`, hazard conflict (`none` + `noFlashingHazard`), broken page-list target, missing `doc-pagebreak` role, heading skip, table lacking `scope`, `letter-spacing: 0.05em`, hardcoded body background, F-5 comma leak, dropped title word, `U+FFFD`/PUA character, lone punctuation/orphan fragment/rotated text in the PDF reading audit.
- House reading-copy mutation matrix (each must fail by name; count negative controls honestly, separate from calibration/external positives): `mut-mimetype-deflated`, `mut-non-ascii-path`, `mut-ocf-container`, `mut-html-entity`, `mut-hazard-conflict`, `mut-broken-pagelist`, `mut-missing-role`, `mut-heading-skip`, `mut-page-starts-h2`, `mut-table-no-scope`, `mut-missing-rtl`, `mut-letter-spacing`, `mut-dark-mode-bg`, `mut-css-direction`, `mut-f5-comma-leak`, `mut-weird-char`, `mut-arabic-span-split`, `mut-split-ltr-bdi`, `mut-swapped-order`, `mut-empty-inline-tag`, `mut-orphan-separator`, `mut-split-lists`, `mut-backmatter-as-cover`, `mut-backmatter-as-backcover`, `mut-feature-printpagenumbers`, `mut-dropped-field`, `mut-swapped-field-label`, `mut-pagebreak-source`, `mut-unbalanced-paren`, `mut-dropped-title`, `mut-reversed-latin`, `mut-dropped-number`, `mut-dropped-single-digit`, `mut-glyphbox-undelimited`, `mut-dropped-ref-link`, `mut-swapped-ref-url`, `mut-toc-unlinked`, `mut-forged-identifier`, `mut-forged-modified`, `mut-forged-source-sha`, `mut-forged-rendered-sha`, `mut-no-allow-skip`, `audit-sibling-split` (+ the other audit categories).
- The mutation suite itself must be a gate: each case must still apply (fixture exists, mutation changed bytes) and the tally must be derived from observed results.
- Prove the gate is not self-satisfying: for a PDF-derived source, compare source words → EPUB words and fail on any missing word; assert page count == marker count == page-list count with the three numbers printed.

## 5. Page-by-page inspection of the finished EPUB (no sampling)

1. Unpack to a scratch directory with Python `zipfile` (do not modify the artifact).
2. Enumerate spine documents in spine order; assert count equals the declared page count. For EACH document: parse XML, check `lang="ar" xml:lang="ar" dir="rtl"`, pagebreak marker ids, list/heading structure, bidi wrappers, entities.
3. Render each spine document in a browser via `browser_exec` (`new_tab("file:///…/xhtml")` per page) and inspect a screenshot with `vision_analyze` — RTL flow, connected Arabic glyphs, no clipped text, table direction, page sequence.
4. For reading copies, listen in `@Voice` (Android) and Apple Books/Thorium on at least every page where the audit flagged risk; record what you heard. Automated green is necessary, never sufficient. Measured field notes: `@Voice` drops rotated text runs, splits/merges paragraphs at a ~14.0 text-unit gap, and drops PUA/control characters; Apple Books and Thorium reverse per-word `<bdi>` chains — one `<bdi>` must wrap the whole contiguous Latin phrase.
5. Log the per-page results; a page without a row is a gap — say so (do not claim "all pages" unless checked == spine length).

## 6. Independent review — `code-review-elite`, three isolated seats

- Run BEFORE handoff, on the pinned artifact (commit/diff or file manifest + hashes): the **author does not review their own work**.
- Three seats, each a fresh isolated agent (`delegate_task`) with only: the pinned artifact/diff, the standards paths (this skill's refs), the request/spec, and the actual output evidence (EPUBCheck JSON, Ace JSON, repo gate JSON, page-by-page log). Never pass session history.
  - **Standards** — is it built right? (repo standards + smell baseline)
  - **Spec** — is it the right thing? (W3C rules + the request: the 10 rules + verification)
  - **Structure** — is the design left better? (pipeline/scripts/artifact shape)
- Seats are read-only: no `write`, no `checkout`, no index changes, no spawning sub-reviewers. Seats review BOTH the code and the actual EPUB output — evidence artifacts, not source alone.
- Each finding: `severity P0–P3` · citation (file:line, rule section, or output line) · consequence · the move; tag `مُثبت` / `مرجّح` / `مجهول`. No citation → delete the finding.
- Verdict exactly one of `APPROVE` / `APPROVE WITH FIXES` / `REQUEST CHANGES` / `BLOCKED`. House acceptance: zero `P0`, zero `P1`, zero `P2` (P3 optional), verdict `APPROVE`.
- Validate the report with the `code-review-elite` gate: `python3 <code-review-elite skill dir>/scripts/check_review_report.py <report.md>`; report closes with `## Not proven`.
- A review's own text is an artifact: include file:line, quote the hunk, and keep the seats' transcripts with the report.
