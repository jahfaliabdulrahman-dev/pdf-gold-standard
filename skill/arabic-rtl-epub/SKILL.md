---
name: arabic-rtl-epub
description: "Build and audit accessible Arabic RTL EPUB 3.3 books."
version: 0.1.0
author: Hermes
license: MIT
metadata:
  hermes:
    tags: [Epub, Arabic, Rtl, Accessibility, Epubcheck, DaisyAce, Alreq]
---

# Arabic RTL EPUB 3.3 — House Gold Standard

Build, convert, audit, and repair Arabic right-to-left EPUB 3.3 publications that satisfy W3C EPUB 3.3, EPUB Accessibility 1.1, DPUB-ARIA 1.1, and W3C ALReq. This file holds the decision rules and the delivery gate; normative detail lives in `references/` and is loaded on demand with `skill_view(name="arabic-rtl-epub", file_path="references/<file>.md")`. Dependency stance: Python stdlib for local checks, EPUBCheck 5.4.0 (Java) and Ace by DAISY 1.4.6 (Node) as the official external validators; reuse the repository's existing builder/gate instead of writing a second one. It does NOT edit pipeline files to make a bad output pass, and it does NOT replace the official specs.

## When to Use

- "أنشئ نسخة EPUB عربية" · "حوّل التقرير إلى EPUB" · "نسخة القراءة" · "كتاب EPUB عربي"
- Building an accessible reading-copy EPUB companion from an already-rendered HTML/PDF pipeline.
- Auditing or fixing an existing Arabic EPUB: EPUBCheck `RSC-005` / `PKG-006` / `PKG-012`; Ace `metadata-accessibilityhazard-invalid`, `epub-type-has-matching-role`, `epub-pagesource`, `epub-pagelist-*`.
- Mixed Arabic/Latin text renders reversed, brackets jump, `#id` / `/` / `.` / `-` / `3b` tokens break, or a word-by-word `<bdi>` pass scrambled the line.
- Packaging accessibility metadata, page list, page-break markers, landmarks, or DPUB-ARIA role pairing.
- Any EPUB deliverable before handoff (producer-side exit gate).

## Prerequisites

- `python3` — stdlib only for local EPUB checks (`zipfile`, `xml.etree.ElementTree`, `re`, `json`).
- `java` — official conformance checker: download `epubcheck-5.4.0.zip` from `https://github.com/w3c/epubcheck/releases/tag/v5.4.0`, pin its SHA-256 in CI, then `java -jar epubcheck.jar --help`.
- Node 20 (22 recommended) — Ace: `npm install @daisy/ace -g`, then `ace --version` prints `1.4.6`.
- No credentials. Never put calibration/reference EPUBs or personal paths in a public repo; pass them through CLI flags.
- Reuse check before writing code: `search_files(pattern="reading_copy|reading_audit|check_reading", target="files")`. If a generator/gate exists, extend it.

## How to Run

Invoke through the `terminal` tool; paths below are project-relative.

1. Build/convert — reuse the project builder (if present):
   `python3 scripts/reading_copy.py <source.pdf> <out.epub> --spec <spec>`
2. Independent gate — reads the finished EPUB, never imports the generator:
   `python3 scripts/check_reading_copy.py <out.epub> --source-pdf <source.pdf> --spec <spec> --json report.json`
3. Official validators:
   `java -jar epubcheck.jar -u <out.epub> --json epubcheck.json` (require `0 fatal / 0 error / 0 warning / 0 usage`)
   `ace -E --outdir ace-report <out.epub>` (or `npx --yes @daisy/ace@1.4.6 -E ...`; read `report.json` too)
4. Negative-mutation suite (proves the gate can fail):
   `python3 scripts/test_reading_copy.py`

## Quick Reference

### The rules that decide

| # | Non-negotiable rule | Source |
| :-- | :-- | :-- |
| 1 | `mimetype` is the FIRST ZIP entry, `ZIP_STORED` (uncompressed), exactly 20 US-ASCII bytes `application/epub+zip`, no whitespace/newline/BOM, no extra header field; ZIP entries only stored or Deflate | EPUB 3.3 §4.3.2–4.3.3; `PKG-005`/`PKG-006`/`PKG-007` |
| 2 | Paths ASCII-only `[A-Za-z0-9._/-]`, no spaces, no trailing dot; `mimetype` and `META-INF/*` never listed in the manifest | EPUB 3.3 §4.2.2–4.2.3; `PKG-010`/`PKG-012` |
| 3 | Strict XHTML5: XML 1.0 well-formed; only the five XML entities (`&amp;` `&lt;` `&gt;` `&quot;` `&apos;`) — write `&nbsp;`/`&rlm;`/`&lrm;` as UTF-8 or numeric refs; boolean attributes in XML form `hidden="hidden"`; no empty inline tags (`<i></i>`) | EPUB 3.3 §3.9, §6.1.2; `RSC-005` |
| 4 | Real semantic lists, grouped: one `<ul>`/`<ol>` holds all its `<li>` (no repeated singleton lists); nested list sits inside its parent `<li>` | WCAG 2.1 SC 1.3.1; EPUB 3.3 §7.3 |
| 5 | Bidi: ONE contiguous Latin/opposite-direction phrase = ONE `<bdi dir="ltr" lang="en" xml:lang="en">` — including internal spaces and `#id`, `/`, `.`, `-`, mixed tokens like `3b`; never split one phrase into per-word `<bdi>` | W3C Inline Bidi Markup (tight wrap); UAX #9 |
| 6 | Meaningful sequence: DOM order = visual reading order (an eyebrow/kicker before `<h1>` stays before it — no CSS `order`/position/JS reshuffle); heading levels reflect the publication hierarchy with no skips | WCAG 2.1 SC 1.3.2; Techniques 1.1 §4.2.1, §4.4.2 |
| 7 | Front cover: `<section epub:type="cover">` carries NO `role="doc-cover"` (`cover → No Role`); `role="doc-cover"` belongs to the cover `<img>` only (`properties="cover-image"`). Last page / back cover: `epub:type="backmatter"` on its section, never `doc-cover`, and never `backcover` (not an SSV 1.1 term; EPUBCheck `USAGE(OPF-088)`) | EPUB Type→ARIA 1.1 §2 table, §3.6; DPUB-ARIA 1.1 `doc-cover`; SSV 1.1 `cover`/`backmatter` (see Pitfall 4) |
| 8 | A11y metadata: MUST include `schema:accessMode`, `schema:accessibilityFeature`, `schema:accessibilityHazard`; SHOULD include `schema:accessModeSufficient`, `schema:accessibilitySummary`; `dcterms:conformsTo` exact pattern + `a11y:certifiedBy`; never mix `none` with any `no*Hazard` | EPUB Accessibility 1.1 §2.2, §3.5.2–3.5.3; Techniques 1.1 §3.5 |
| 9 | Pagination metadata: with a page list/markers declare `pageNavigation` + `pageBreakMarkers` (**never** the deprecated `printPageNumbers`), and exactly one un-prefixed `pageBreakSource` (`none` when pagination is unique to the EPUB); reserved prefixes `a11y:`, `dcterms:`, `schema:` are never redefined in `prefix="..."` | Techniques 1.1 §5.1.1–5.1.4 + change log; Page Source Identification §2.1; EPUB 3.3 §D.1.5 |
| 10 | Declare `readingOrder` only when markup order really matches visual order (its definition is SC 1.3.2) | a11y discovery vocabulary `readingOrder`; WCAG 2.1 SC 1.3.2 |
| 11 | Gate: EPUBCheck 0 fatal / 0 error / 0 warning (`-u`; with `EPUB_EMBED_FONTS`, CSS-028-only @font-face usage notices are the one permitted usage — w3c/epubcheck#1741 — and the checker pins their count), Ace 0 failed assertions (`-E` + report.json), repo checker exit 0; every guard has a failing negative mutation; every spine page inspected; isolated `code-review-elite` review of code AND output with zero P0/P1/P2 | EPUBCheck / Ace docs; code-review-elite |

### Literal constants

- `mimetype` content: `application/epub+zip` (20 bytes, no newline).
- `META-INF/container.xml` rootfile: `full-path="EPUB/package.opf" media-type="application/oebps-package+xml"` (house layout; any ASCII `full-path` works).
- XHTML root: `<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="ar" xml:lang="ar" dir="rtl">`.
- Package root: `<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" xml:lang="ar" dir="rtl">`; `unique-identifier` must match the `dc:identifier/@id`.
- Spine: `<spine page-progression-direction="rtl">` (allowed: `ltr`, `rtl`, `default`).
- Nav item (exactly one): `<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>`.
- `dcterms:modified`: exactly once, `YYYY-MM-DDThh:mm:ssZ`.
- LTR run: `<bdi dir="ltr" lang="en" xml:lang="en">PDF/A-3b</bdi>` (whole phrase, one wrapper).
- Page break marker: `<span epub:type="pagebreak" id="page-7" role="doc-pagebreak" aria-label="صفحة 7"></span>`.
- `page-list` nav: `<nav epub:type="page-list" role="doc-pagelist" hidden="hidden">`.

### Validator commands and exit signals

- `java -jar epubcheck.jar -u <file.epub> --json <out.json>` — exit 1 when errors exist; add `--failonwarnings` to fail on warnings too (EPUBCheck wiki, Running); `-u` / `--usage` reports `USAGE(OPF-088)` for unrecognized `epub:type` values (e.g. `backcover`), which the house gate rejects as `0 usage`.
- `ace --outdir <dir> <file.epub>` writes `report.json` + `report.html`; without `--outdir` Ace prints JSON to stdout and saves nothing. Ace exits 0 on completion and 1 only on execution failure — use `-E, --exiterror2` or config `cli.return-2-on-validation-error: true` to return 2 on violations (Ace CLI docs / Configuration).
- Local stdlib smoke check (no repo tool required):
  `python3 -c "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); i=z.infolist()[0]; print(i.filename, i.compress_type, z.read('mimetype')==b'application/epub+zip')" <out.epub>` → must print `mimetype 0 True`.

### Error IDs to recognise (verbatim)

- EPUBCheck: `PKG-005` extra field in `mimetype` header · `PKG-006` `mimetype` missing or not first · `PKG-007` `mimetype` content wrong · `PKG-010` spaces in file name · `PKG-012` non-ASCII file name · `RSC-002`/`RSC-003` missing/bad `container.xml` rootfile · `RSC-005` parse error (undefined HTML entity, bare boolean attribute, malformed XML) · `ACC-005`/`ACC-006`/`ACC-012` table `th`/`thead`/`caption`.
- Ace (EPUB rules): `metadata-accessmode`, `metadata-accessibilityfeature`, `metadata-accessibilityhazard`, `metadata-accessibilitysummary`, `metadata-accessModesufficient`, `metadata-accessibilityhazard-invalid`, `metadata-accessibilityFeature-printPageNumbers-nopagelist`, `metadata-accessibilityFeature-printPageNumbers-nopagebreaks`, `epub-type-has-matching-role`, `pagebreak-label`, `epub-pagelist-broken`, `epub-pagelist-missing-pagebreak`, `epub-pagesource`, `epub-toc-order`, `epub-lang`, `epub-title`.

## Procedure

1. **Pin the source of truth.** Read the request and the source content (HTML/markdown/PDF pipeline). If converting, build from the rendered HTML that produced the PDF — not from the PDF text layer. Record what must appear verbatim (titles, cover line, table cells).
2. **Container first.** Write `mimetype` as the first entry with `ZIP_STORED`, exact 20 bytes; add `META-INF/container.xml`; keep every internal path ASCII lowercase `[a-z0-9._/-]`. See `references/ocf-and-package.md`.
3. **Package document.** `version="3.0"`, `unique-identifier`, one `dc:identifier`, `dc:title`, `dc:language=ar`, exactly one `dcterms:modified`; manifest with exactly one `properties="nav"`; `page-progression-direction="rtl"` on spine. Do not override reserved prefixes.
4. **Strict XHTML5 pass.** Every spine doc: XML declaration + `<!DOCTYPE html>` + `<html … lang="ar" xml:lang="ar" dir="rtl">`. Replace HTML-only named entities with UTF-8 characters or numeric refs; write `hidden="hidden"`; delete empty inline elements; group list items into one list; keep heading levels unskipped and in visual order (eyebrow before `<h1>`). See `references/xhtml-and-semantics.md`.
5. **Bidi pass.** Scan every text node for contiguous Latin/opposite-direction phrases (spaces included, plus `#id`, `/`, `.`, `-`, `3b`-style mixed tokens) and wrap each whole phrase once in `<bdi dir="ltr" lang="en" xml:lang="en">…</bdi>`. Nested opposite runs keep nesting. Do not wrap word-by-word; do not insert bidi control characters where markup is available. See `references/bidi-and-arabic.md`.
6. **Semantics and roles.** Pair `epub:type` with its DPUB-ARIA role: `pagebreak→doc-pagebreak` (with `aria-label`/`title`), `toc→doc-toc`, `page-list→doc-pagelist`, `chapter→doc-chapter`, `part→doc-part`, `footnote→doc-footnote`, `noteref→doc-noteref`; `cover` section takes no role; `cover-image` gets `doc-cover` on `<img>`; last page / back cover uses `epub:type="backmatter"` only (no `doc-*` role, never `backcover`). Never apply roles to `body`. See `references/xhtml-and-semantics.md`.
7. **Accessibility metadata.** Fill the discovery block (accessMode, accessModeSufficient, accessibilityFeature incl. `readingOrder` when true, `pageNavigation`, `pageBreakMarkers`; accessibilityHazard as `none` alone OR the three `no*Hazard` values; accessibilitySummary), conformance string `EPUB Accessibility 1.1 - WCAG 2.1 Level AA`, `a11y:certifiedBy`, and one un-prefixed `pageBreakSource` whenever a page list/markers exist. See `references/accessibility-metadata.md`.
8. **Navigation and pagination.** `nav.xhtml`: `toc` + `page-list` (`hidden="hidden"`) + `landmarks` (`hidden="hidden"`); every `<nav>` has at most one heading then exactly one `<ol>`; nested `<ol>` only inside `<li>`; every `href`/`#id` resolves inside a spine document; every page break has its marker before the page content and a matching page-list entry. See `references/navigation-and-pagination.md`.
9. **Run the independent repo gate.** `python3 scripts/check_reading_copy.py <out.epub> --source-pdf <source.pdf> --spec <spec> --json report.json`; then the negative-mutation suite. If no repo gate exists, reuse the standards in `references/validation-tools-and-review.md` with stdlib checks — do not build a parallel mini-checker beside an existing one.
10. **Run official validators.** EPUBCheck 5.4.0 (`0 fatal · 0 error · 0 warning`, run with `-u`; when a spec declares `EPUB_EMBED_FONTS`, only CSS-028 usage notices are allowed — 4 per @font-face, w3c/epubcheck#1741), Ace 1.4.6 (`-E` + `report.json`, `0 failed assertions`), plus the page-by-page inspection and (for TTS reading copies) ear check in `@Voice` / Apple Books. See `references/validation-tools-and-review.md`.
11. **Isolated review before handoff.** `code-review-elite` with three isolated seats — Standards (repo standards + smell baseline), Spec (this skill + the request), Structure (design) — each briefed only with the pinned artifact, the spec refs and the actual output (EPUB check report, page-by-page evidence, not just source). Seats are read-only; the author does not review their own work; verdict `APPROVE` only with zero P0/P1/P2; run `scripts/check_review_report.py <report.md>` from the `code-review-elite` skill on the report and close it with the `Not proven` (ما لم يُثبت) section.
12. **Deliver.** Package the EPUB plus the check reports (`report.json`, `epubcheck.json`, Ace `report.json`). Never ship with an open P0/P1/P2 or an unrun guard.

## Pitfalls

1. **`mimetype` compressed, not first, or newline-terminated.** `zipfile.writestr("mimetype", "application/epub+zip")` with default compression or len()>20 → `PKG-006`/`PKG-007`. Write the raw 20 bytes with `ZIP_STORED` before any other `writestr`.
2. **`&nbsp;`, `&rlm;`, `&lrm;`, `&mdash;` in XHTML.** XML knows only the five predefined entities; EPUBCheck stops with `RSC-005`. Use U+00A0/U+200F/U+200E/U+2014 directly (UTF-8) or numeric references; `lang`/`xml:lang` replaces `&rlm;` semantics.
3. **Bare boolean attributes.** `hidden` alone is invalid XML; write `hidden="hidden"` (or `hidden=""`). Same trap for any other boolean attribute.
4. **`backcover` is not an SSV 1.1 term.** SSV 1.1 (28 May 2026) defines `cover`, `covertitle`, `backmatter`, not `backcover`; `backcover` survives only in the archived EPUB 3.0 wiki draft. Use `epub:type="backmatter"` on the last page / back cover wrapper (with no `role="doc-cover"` or `doc-*` role). EPUBCheck reports unrecognized `epub:type` values at usage level (`USAGE(OPF-088)`), so run with `-u` and require `0 usage` — it never appears in the fatal/error/warning line.
5. **`role="doc-cover"` on a `<section>`.** ARIA Authoring Guide §3.6: placing `doc-cover` on a section makes assistive tech treat it as an image and hide its content. `doc-cover` is for the cover `<img>` only; a cover section landmark gets `aria-label`/`aria-labelledby` instead.
6. **One `<bdi>` per word.** Splitting a phrase into per-word isolates destroys the phrase unit the W3C Inline Bidi article requires ("the element contains the entire opposite-direction phrase, and nothing but the opposite-direction phrase"): spaces, punctuation and adjacent numbers get reordered again. One wrapper per contiguous phrase.
7. **`a11y:pageBreakSource` or mixing hazard values.** Techniques 1.1 change log (02-Dec-2024) removed the incorrect `a11y` prefix on `pageBreakSource` — it is un-prefixed `<meta property="pageBreakSource">`; and `none` cannot appear with any `no*Hazard` value (Techniques §3.5). Ace flags both.
8. **Page list without `pageBreakSource`, or `pageNavigation` without a page list.** Ace `epub-pagesource` (serious) and `metadata-accessibilityFeature-printPageNumbers-nopagelist`; `printPageNumbers` is the deprecated synonym of `pageBreakMarkers` — never emit it.
9. **Reordering the eyebrow to satisfy a heading checker.** WCAG 1.3.2 + Techniques §4.2.1 require DOM order to match the intended reading order; keep the kicker before `<h1>` and fix the checker assumption instead of using CSS `order` or `position`.
10. **Copying the PDF's text layer or its invisible separators.** Build from rendered HTML; strip synthetic invisible table separators; keep rotated cover text verbatim (a source-word loss is a P1).
11. **`letter-spacing`, hyphenation, or hardcoded backgrounds in Arabic CSS.** Non-zero `letter-spacing` separates cursive joins (ALReq §7.3: stretching is not letter-spacing); Arabic wraps between words (ALReq §7.1), so `hyphens: none`, `text-align: start`, `line-height >= 1.65` (house threshold); fixed light backgrounds break reader night mode — leave prose backgrounds transparent.
12. **A green tool is not a green deliverable.** EPUBCheck and Ace exit codes do not count violations by default; Ace exits 0 with violations. Read the reports, run the negative mutations, and inspect every spine page.

## Verification

One pass replaces trust: run the repo gate, scan the reports, and assert the three container invariants directly from the artifact:

```bash
python3 scripts/check_reading_copy.py <out.epub> --source-pdf <source.pdf> --spec <spec> --json report.json \
  && java -jar epubcheck.jar -u <out.epub> --json epubcheck.json \
  && ace -E --outdir ace-report --force <out.epub> \
  && python3 -c "import json; rows=json.load(open('report.json')); assert rows and all(r['ok'] and not r.get('skipped') for r in rows); print(len(rows), 'guards PASS')"
```

Pass criteria: repo gate exit 0 with every row `ok` and none `skipped` (the `--json` file is a non-empty list of `{check, ok, detail, skipped}` rows — empty is not clean); `epubcheck.json` shows 0 fatal / 0 error / 0 warning (and 0 usage unless the spec declares `EPUB_EMBED_FONTS`, where CSS-028-only usage is allowed and pinned to 4 × declared faces); Ace `report.json` shows 0 failed assertions (exit 2 from `-E` confirms failures rather than relying on exit 0); `python3 -c "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); i=z.infolist()[0]; print(i.filename, i.compress_type, z.read('mimetype')==b'application/epub+zip')" <out.epub>` prints `mimetype 0 True`; the negative-mutation suite passes; every spine document was opened page by page (checked count == spine length); `code-review-elite` returned `APPROVE` with zero P0/P1/P2.

### House mutation matrix (negative controls, 18+)

Each control mutates a clean artifact and must fail its named guard: `mut-mimetype-deflated` · `mut-non-ascii-path` · `mut-ocf-container` · `mut-html-entity` · `mut-hazard-conflict` · `mut-broken-pagelist` · `mut-missing-role` · `mut-heading-skip` · `mut-page-starts-h2` · `mut-table-no-scope` · `mut-missing-rtl` · `mut-letter-spacing` · `mut-dark-mode-bg` · `mut-css-direction` · `mut-f5-comma-leak` · `mut-weird-char` · `mut-arabic-span-split` · `mut-split-ltr-bdi` · `mut-swapped-order` · `mut-empty-inline-tag` · `mut-orphan-separator` · `mut-split-lists` · `mut-backmatter-as-cover` · `mut-backmatter-as-backcover` · `mut-feature-printpagenumbers` · `mut-dropped-field` · `mut-swapped-field-label` · `mut-pagebreak-source` · `mut-unbalanced-paren` · `mut-dropped-title` · `mut-reversed-latin` · `mut-dropped-number` · `mut-dropped-single-digit` · `mut-glyphbox-undelimited` · `mut-dropped-ref-link` · `mut-swapped-ref-url` · `mut-toc-unlinked` · `mut-forged-identifier` · `mut-forged-modified` · `mut-forged-source-sha` · `mut-forged-rendered-sha` · `mut-no-allow-skip` · `mut-font-face-undeclared` · `mut-font-file-undeclared` · the six embedded-font controls when `READING_COPY_EMBED_PDF` is set (`mut-embed-font-dropped/corrupt/noface/not-in-manifest/extra/not-default`) · `audit-sibling-split` (+ the other reading-audit categories). Keep the negative count separate from the calibration fixture and external validators, and assert the failing reason, not only the guard name.

## Reference Library

Load the one chapter the current question needs with `skill_view(name="arabic-rtl-epub", file_path="references/<file>.md")`; they cost nothing until needed.

| File | Load this when |
| :-- | :-- |
| `references/ocf-and-package.md` | Container bytes, ZIP rules, file names, `package.opf`, reserved prefixes, XML conformance |
| `references/xhtml-and-semantics.md` | Strict XHTML5 entities/attributes, lists, cover vs back cover, `epub:type` ↔ DPUB-ARIA role table, eyebrow/heading order |
| `references/accessibility-metadata.md` | EPUB Accessibility 1.1 discovery metadata, conformance string, hazards, readingOrder/pageNavigation/pageBreakMarkers, pageBreakSource |
| `references/navigation-and-pagination.md` | `nav.xhtml` content model, toc / page-list / landmarks, pagebreak markers and link integrity |
| `references/bidi-and-arabic.md` | Bidi isolation markup, UAX #9/ALReq rules, Arabic numerals, joining, CSS shaping hygiene |
| `references/meaningful-sequence-and-wcag.md` | WCAG 2.1 SC 1.3.1/1.3.2, heading hierarchy, table semantics, DOM-vs-visual order checks |
| `references/validation-tools-and-review.md` | EPUBCheck 5.4.0 and Ace 1.4.6 commands, repo gate wiring, mutation proof, page-by-page check, isolated code-review-elite handoff |
| `references/glossary.md` | One-line definitions with source sections for every term used above |

## Primary sources

Verify before quoting; these are the normative texts the references distil:

- EPUB 3.3 — `https://www.w3.org/TR/epub-33/`
- EPUB Accessibility 1.1 — `https://www.w3.org/TR/epub-a11y-11/`
- EPUB Accessibility Techniques 1.1 — `https://www.w3.org/TR/epub-a11y-tech-11/`
- EPUB Type to ARIA Role Authoring Guide 1.1 — `https://www.w3.org/TR/epub-aria-authoring-11/`
- Digital Publishing WAI-ARIA Module 1.1 — `https://www.w3.org/TR/dpub-aria-1.1/`
- EPUB 3 Structural Semantics Vocabulary 1.1 — `https://www.w3.org/TR/epub-ssv-11/`
- W3C Arabic & Persian Layout Requirements (ALReq) — `https://www.w3.org/TR/alreq/`
- W3C Inline Bidi Markup — `https://www.w3.org/International/articles/inline-bidi-markup/` (and UAX #9 — `https://www.unicode.org/reports/tr9/`)
- WCAG 2.1 — `https://www.w3.org/TR/WCAG21/` (SC 1.3.1 `#info-and-relationships`, SC 1.3.2 `#meaningful-sequence`)
- EPUBCheck v5.4.0 — `https://github.com/w3c/epubcheck/releases/tag/v5.4.0`
- Ace by DAISY v1.4.6 — `https://daisy.github.io/ace/`
- Linked vocabularies cited in the references: accessibility discovery vocabulary `https://www.w3.org/2021/a11y-discov-vocab/latest/` · Page Source Identification `https://www.w3.org/publishing/a11y/page-source-id/` · ARIA in HTML `https://www.w3.org/TR/html-aria/`
