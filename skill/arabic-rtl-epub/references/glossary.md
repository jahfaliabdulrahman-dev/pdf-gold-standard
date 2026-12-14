# Glossary — Arabic RTL EPUB 3.3

Every row carries its source section; load the matching reference file for detail.

## Container and package

| Term | Definition | Source |
| :-- | :-- | :-- |
| OCF container | ZIP-based physical form of an EPUB publication (`.epub`) | EPUB 3.3 §4.3 |
| OCF abstract container | File-system model rooted at one root directory with mandatory `META-INF/` | EPUB 3.3 §4.2 |
| `mimetype` | First ZIP entry, stored, exact bytes `application/epub+zip` | EPUB 3.3 §4.3.3 |
| `META-INF/container.xml` | Required file that locates the package document (`application/oebps-package+xml`) | EPUB 3.3 §4.2.1, §4.2.6.3.1 |
| Package document | Usually `package.opf`; metadata + manifest + spine | EPUB 3.3 §5.1 |
| `unique-identifier` | Attribute of `package` naming the preferred `dc:identifier` | EPUB 3.3 §5.4 |
| `dcterms:modified` | Exactly one; ISO 8601 UTC timestamp | EPUB 3.3 §5.5.5 |
| Manifest | List of publication resources (`item`), exactly one with `properties="nav"` | EPUB 3.3 §5.6 |
| `cover-image` | Manifest property identifying the cover image (0..1) | EPUB 3.3 §D.6.1 |
| Spine | Ordered list of manifest itemrefs = default reading order; `page-progression-direction` = `ltr\|rtl\|default` | EPUB 3.3 §5.7.1 |
| `page-progression-direction` | Global direction in which content flows (`rtl` for Arabic) | EPUB 3.3 §5.7.1 |
| Reserved prefixes | `a11y`, `dcterms`, `marc`, `media`, `onix`, `rendition`, `schema`, `xsd` — usable without declaration; SHOULD NOT be overridden | EPUB 3.3 §D.1.5 |
| `epub:type` | Attribute in namespace `http://www.idpf.org/2007/ops` inflecting SSV structural semantics; reading-system hook, NOT an accessibility API | EPUB 3.3 §C.2, §6.1.3.1 |
| XML conformance | XML 1.0; UTF-8/16; no external entities; no XInclude | EPUB 3.3 §3.9 |

## Semantics, ARIA, structure

| Term | Definition | Source |
| :-- | :-- | :-- |
| SSV | EPUB 3 Structural Semantics Vocabulary 1.1 (default vocabulary for `epub:type`) | EPUB 3.3 §C.2; SSV 1.1 |
| `cover` (SSV) | "A section that introduces the work…" — usage `section`/`body`; SSV annotates `doc-cover` "(only allowed on cover image tag)"; the Authoring Guide maps `cover` → No Role (the role belongs to the cover image, not the section) | SSV 1.1 §2; ARIA Authoring §2 table |
| `backmatter` | SSV 1.1 document-partition term for the back-matter section (house: last page / back cover), no `doc-*` role | SSV 1.1 §2 (`backmatter`); EPUB Type→ARIA Authoring 1.1 §2 |
| `backcover` | **NOT in SSV 1.1** (archived EPUB 3.0 draft only); unrecognized `epub:type` raises EPUBCheck `USAGE(OPF-088)`. Never emit it; use `backmatter` | SSV 1.1 §2 (absence); EPUBCheck message catalog `OPF-088` |
| `cover-image` semantic | Identifies the cover image resource; maps to `doc-cover` role on `img` only | EPUB 3.3 §D.6.1; ARIA Authoring §3.6 |
| `doc-cover` | DPUB-ARIA role: "An image that sets the mood or tone for the work…" — superclass `img`; never on a section | DPUB-ARIA 1.1 `doc-cover`; ARIA Authoring §3.6 |
| `pagebreak` / `doc-pagebreak` | Static page-break marker semantic / role; name must be the end-user-consumable page number; precedes page content | SSV 1.1; DPUB-ARIA 1.1 `doc-pagebreak`; Techniques 1.1 §5.1.1 |
| `doc-pagelist` | Role of the `nav` holding the page list | DPUB-ARIA 1.1 `doc-pagelist` |
| `doc-toc` | Role of the `toc` `nav` | DPUB-ARIA 1.1 |
| `doc-chapter` / `doc-part` | Roles for chapter/part sections | DPUB-ARIA 1.1; ARIA Authoring §3.2 |
| `doc-footnote` / `doc-noteref` | Role for footnote aside / reference link | DPUB-ARIA 1.1 |
| `doc-bibliography` | Role for bibliography section; `doc-biblioentry`/`doc-endnote` are deprecated (implied in lists) | ARIA Authoring §3.5 |
| Landmarks nav | Optional `nav` listing points of interest (`bodymatter`, `toc`, …); `epub:type` required on `a` | EPUB 3.3 §7.4.4; Techniques 1.1 §4.3.3 |
| Page-list nav | Optional `nav` of links to static page boundaries; single `ol` | EPUB 3.3 §7.4.3 |
| `hidden="hidden"` | XML-form boolean attribute marking nav content excluded from rendered flow but kept for machine processing | EPUB 3.3 §7.5; HTML syntax |

## Accessibility metadata and vocabulary

| Term | Definition | Source |
| :-- | :-- | :-- |
| `accessMode` | Human sensory/cognitive mode necessary to perceive content | EPUB Accessibility 1.1 §2.2; Techniques 1.1 §3.1 |
| `accessModeSufficient` | Set(s) of modes sufficient to consume content without significant loss | EPUB Accessibility 1.1 §2.2; Techniques 1.1 §3.2 |
| `accessibilityFeature` | Features/adaptations contributing to accessibility; repeat per feature; `none`/`unknown` cannot satisfy | EPUB Accessibility 1.1 §2.2; Techniques 1.1 §3.4 |
| `accessibilityHazard` | Flashing / motion simulation / sound hazards; `none` alone OR three granular values | EPUB Accessibility 1.1 §2.2; Techniques 1.1 §3.5 |
| `accessibilitySummary` | Human-readable summary complementing other metadata | EPUB Accessibility 1.1 §2.2; Techniques 1.1 §3.6 |
| `dcterms:conformsTo` | Conformance string `EPUB Accessibility 1.1 - WCAG 2.1 Level AA` (exact pattern) | EPUB Accessibility 1.1 §3.5.2 |
| `a11y:certifiedBy` | Required name of the evaluating party when claiming conformance | EPUB Accessibility 1.1 §3.5.3.1, App. A.1.3.1 |
| `readingOrder` | accessibilityFeature: markup order matches visual presentation (SC 1.3.2) | a11y discovery vocabulary §4.2.1.7 |
| `pageNavigation` | accessibilityFeature: resource includes navigation to static page break locations | a11y discovery vocabulary §4.2.1.6; Techniques 1.1 §5.1.3 |
| `pageBreakMarkers` | accessibilityFeature: resource includes static page markers (`doc-pagebreak`); formerly `printPageNumbers` | a11y discovery vocabulary §4.2.1.5; Techniques 1.1 §5.1.1 |
| `pageBreakSource` | Un-prefixed meta property identifying the source of page break markers/page list; cardinality 1 when page list/markers exist; `none` if unique to the EPUB | Page Source Identification §2.1; Techniques 1.1 §5.1.4 |

## Arabic script / bidi

| Term | Definition | Source |
| :-- | :-- | :-- |
| Opposite-direction phrase | Inline phrase whose base direction is opposite to the surrounding text | Inline Bidi Markup |
| Tight wrap | Wrapping that contains the entire opposite-direction phrase and nothing else | Inline Bidi Markup |
| `dir` attribute | Sets base direction AND directionally isolates the element's text | Inline Bidi Markup |
| `<bdi>` | Inline element that isolates its content; without `dir` behaves as `dir="auto"` | Inline Bidi Markup |
| `bdo` | Bidirectional override for special cases; `dir` must be `rtl` or `ltr` (not `auto`) | Inline Bidi Markup |
| UAX #9 | Unicode Bidirectional Algorithm | UAX #9; ALReq §3.2 |
| European / Eastern Arabic-Indic / Arabic-Indic digits | Numeral families; European and Eastern Arabic-Indic are EN, Arabic-Indic are AN in bidi | ALReq §6.1.2 |
| ZWNJ (U+200C) / ZWJ (U+200D) / Tatweel (U+0640) | Disjoining enforcement / joining enforcement / visible joining character (prefer ZWJ for control) | ALReq §4.3.4 |
| `line-height` | Vertical line measure; Arabic ascenders/descenders and diacritics need space | ALReq §7.4 (house threshold 1.65) |
| Kashida | Extension of the horizontal connection between joined letters, a justification mechanism with limits | ALReq §7.2.5 |

## Validation tools

| Term | Definition | Source |
| :-- | :-- | :-- |
| EPUBCheck | Official conformance checker for EPUB publications (Java); v5.4.0 latest release | w3c/epubcheck README |
| Ace by DAISY | Accessibility checker for EPUB (Node/Chromium); v1.4.6 | daisy.github.io/ace |
| `earl:report` / `earl:assertion` | Ace JSON report structure; assertions list failed tests | Ace JSON report docs |
| `epub-type-has-matching-role` | Ace/axe EPUB rule requiring a matching ARIA role for `epub:type` | Ace HTML rules page |
| `pagebreak-label` | Ace/axe EPUB rule requiring a label on pagebreak markers | Ace HTML rules page |
