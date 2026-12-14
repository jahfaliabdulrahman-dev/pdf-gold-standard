# EPUB Accessibility 1.1 — Metadata and Page Navigation

Sources: EPUB Accessibility 1.1 §2.2, §3.3.1, §3.5.2–3.5.3, §3.4.1; EPUB Accessibility Techniques 1.1 §3.1–3.6, §5.1.1–5.1.4, Appendix A change log; Page Source Identification §2.1; Schema.org Accessibility Properties for Discoverability Vocabulary (`readingOrder`, `pageNavigation`, `pageBreakMarkers`); EPUB 3.3 §D.1.5; Ace EPUB rules page.

## 1. Discovery metadata — what is required

EPUB Accessibility 1.1 §2.2: every EPUB publication MUST include these in the package document, regardless of conformance/optimization claims:

- `schema:accessMode` — human sensory/cognitive mode needed (e.g. `textual`, `visual`, `auditory`, `tactile`).
- `schema:accessibilityFeature` — features and adaptations (repeat the property per feature).
- `schema:accessibilityHazard` — potential hazards (flashing, motion simulation, sound).

SHOULD include:

- `schema:accessibilitySummary` — human-readable summary that complements (does not duplicate) the other metadata; describes known deficiencies/hazards.
- `schema:accessModeSufficient` — set(s) of one or more modes sufficient to consume the content without significant loss.

A linked metadata record does NOT satisfy the requirement; metadata must be in the package document (§2.3).

### Techniques notes per property

- **accessMode** (§3.1): list only modes required to understand the publication; a cover image or decorative image with `alt=""` does NOT justify `visual`; background music does not justify `auditory`. Access modes do not reflect adaptations.
- **accessModeSufficient** (§3.2): repeat per set; single-value sets are most useful — `textual` indicates screen-reader friendly (settable for Level A or higher); `auditory` indicates prerecorded audio for all content.
- **accessibilityFeature** (§3.4): repeat per feature; include features built into EPUB (do not omit the table of contents); `none` and `unknown` cannot be used to meet the reporting requirement — authors must list at least one other value.
- **accessibilityHazard** (§3.5): three hazard types (flashing, motion simulation, sound). Report one of:
  - `none` alone ("When the `none` value is used, no other hazards values may be specified"), OR
  - granular values covering all three types: `noFlashingHazard`, `noMotionSimulationHazard`, `noSoundHazard` (or positive `flashing`/`motionSimulation`/`sound`, or `unknownFlashingHazard`/`unknownMotionSimulationHazard`/`unknownSoundHazard`).
  - `unknown` alone, no other hazard values; use sparingly.
  - When a hazard exists, describe source/nature in `accessibilitySummary`.
- **accessibilitySummary** (§3.6): do not repeat `dcterms:conformsTo` or the feature list; omit the summary when there is nothing more to add; if failing conformance, state why.

## 2. Conformance reporting (EPUB Accessibility 1.1 §3.5)

- A publication claiming conformance MUST specify `dcterms:conformsTo` whose value after whitespace normalization exactly matches (case and spacing):
  `EPUB Accessibility <A11Y-VER> - WCAG <WCAG-VER> Level <WCAG-LVL>`
  with A11Y-VER `1.1` or higher, WCAG-VER `2.0` or higher. Valid house value: `EPUB Accessibility 1.1 - WCAG 2.1 Level AA` (also valid: AAA, or WCAG 2.0/2.2 variants) (§3.5.2).
- `a11y:certifiedBy` is REQUIRED in the metadata when claiming conformance — name of the party that evaluated the publication; the organization name is preferred over individuals (§3.5.3.1).
- Optional, associated via `refines`: `dcterms:date` (evaluation date), `a11y:certifierCredential`, `a11y:certifierReport` (URL) (§3.5.3.2–3.5.3.4).
- WCAG baseline for conformance: at minimum WCAG 2.0 Level A, strongly recommended latest WCAG 2 Level AA (§3.3.1).

Ready-to-use metadata block (house):

```xml
<dc:identifier id="pub-id">urn:uuid:00000000-0000-4000-8000-000000000000</dc:identifier>
<dc:title>عنوان الكتاب</dc:title>
<dc:language>ar</dc:language>
<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>
<meta property="dcterms:conformsTo" id="conf">EPUB Accessibility 1.1 - WCAG 2.1 Level AA</meta>
<meta property="a11y:certifiedBy" refines="#conf">اسم الجهة الفاحصة</meta>
<meta property="schema:accessMode">textual</meta>
<meta property="schema:accessModeSufficient">textual</meta>
<meta property="schema:accessibilityFeature">structuralNavigation</meta>
<meta property="schema:accessibilityFeature">tableOfContents</meta>
<meta property="schema:accessibilityFeature">readingOrder</meta>
<meta property="schema:accessibilityFeature">pageNavigation</meta>
<meta property="schema:accessibilityFeature">pageBreakMarkers</meta>
<meta property="schema:accessibilityHazard">none</meta>
<meta property="schema:accessibilitySummary">ملخص واضح لمزايا الإتاحة في هذا الإصدار.</meta>
<meta property="pageBreakSource">none</meta>
```

Replace `none` with the real source identifier (ISBN URN or descriptive text) when the pagination comes from a statically paginated source; `none` is only for pagination unique to this EPUB (Page Source Identification §2.1). Remove any feature you did not actually verify (`readingOrder`, `pageNavigation`, `pageBreakMarkers`) before shipping the block.

## 3. Page navigation requirements (EPUB Accessibility 1.1 §3.4.1)

- A publication SHOULD include page navigation when it is offered as the digital equivalent of a statically paginated work, or produced by a workflow that retains page breaks (§3.4.1.2).
- When page navigation is included:
  - **Pagination source** (§3.4.1.3.1): MUST identify the source of static page-break locations in the package metadata.
  - **Page list** (§3.4.1.3.2): MUST include a page list; MUST include links to ALL page-break markers in the content; SHOULD link to all pages of the source.
  - **Page breaks** (§3.4.1.3.3): markers are OPTIONAL; if included, SHOULD cover all pages reproduced from the source.

## 4. Techniques for page navigation (EPUB Accessibility Techniques 1.1 §5.1)

- **`pageBreakMarkers`** (§5.1.1): when a publication includes page breaks, set `schema:accessibilityFeature` = `pageBreakMarkers`. `printPageNumbers` is a synonym but deprecated: **never emit `printPageNumbers`**; the gate requires `pageBreakMarkers` and rejects `printPageNumbers`.
- **`role` is mandatory for accessibility** (§5.1.1): `doc-pagebreak`; `epub:type` may be used by reading systems; a `title` or `aria-label` is required; do not use `<a>` for page-break locations.
- **Page list ⇒ `pageNavigation`** (§5.1.3): when a publication includes a page list, set `schema:accessibilityFeature` = `pageNavigation`.
- **Pagination source ⇒ `pageBreakSource`** (§5.1.4): identify the source using the `pageBreakSource` property. Techniques 1.1 change log (02-Dec-2024): "Removed incorrect use of `a11y` prefix on the `pageBreakSource` property" — write `<meta property="pageBreakSource">`.
- Page Source Identification §2.1: `pageBreakSource` allowed value `xsd:string`; cardinality **exactly one when the publication includes a page list and/or page break markers, otherwise 0**; express as a URN when a recognized scheme (e.g. ISBN) applies; otherwise a clear text description; if the markers are unique to the EPUB publication (digital-only) the value MUST be `none`.
- Ace's EPUB rules reflect all of this: `epub-pagesource` (missing `dc:source`/`pageBreakSource` when a reflowable EPUB has an authored page list, serious), `epub-pagelist-broken`, `epub-pagelist-missing-pagebreak`, `metadata-accessibilityFeature-printPageNumbers-nopagelist`, `metadata-accessibilityFeature-printPageNumbers-nopagebreaks`, `metadata-accessibilityhazard-invalid` (mixed positive/negative terms, `unknown` mixed with `none`, arbitrary values).

## 5. Feature values, defined (accessibility vocabulary)

| Value | Definition (source text) | When to declare |
| :-- | :-- | :-- |
| `readingOrder` | "The ordering of the content in the markup matches its visual presentation, as described in success criterion 1.3.2 (Meaningful Sequence)." (a11y discovery vocab §4.2.1.7) | Only when DOM order equals visual order — do not declare if CSS reorders content |
| `pageNavigation` | "The resource includes a means of navigating to static page break locations." (§4.2.1.6) | Page list included |
| `pageBreakMarkers` | "The resource includes static page markers, such as those identified by the `doc-pagebreak` role." (§4.2.1.5) | Page break markers included |
| `tableOfContents` | Built-in table of contents (always present in EPUB) | Always (do not omit built-in features, Techniques §3.4) |
| `structuralNavigation` | Navigation by markup structure (headings/lists/tables) | When heading hierarchy is complete |

## 6. Audit assertions (stdlib, against `package.opf`)

- All mandatory discovery properties present at least once; `accessibilityHazard` is either exactly `[none]` or covers the three hazard types with no `none` and no mixing (regex over all `<meta property="schema:accessibilityHazard">` values).
- `dcterms:conformsTo` matches `^EPUB Accessibility 1\.1 - WCAG 2\.[012] Level (A|AA|AAA)$` (or wider spec pattern).
- `a11y:certifiedBy` exists when `conformsTo` exists.
- If `pageNavigation` or `pageBreakMarkers` declared: page list exists AND pagebreak markers exist (count equality with page-list entries).
- `pageBreakSource` count is exactly 1 when a page list or page break markers are present, 0 otherwise; value is not empty.
- No `a11y:`/`dcterms:`/`schema:` key declared in a `prefix="..."` attribute on `<package>`.
