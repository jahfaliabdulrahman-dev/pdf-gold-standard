# Navigation Document and Pagination

Sources: EPUB 3.3 §7.1–7.5; EPUB Accessibility Techniques 1.1 §4.3.3, §5.1.1–5.1.4; DPUB-ARIA 1.1 `doc-pagelist`, `doc-pagebreak`; Ace EPUB rules page.

## 1. Navigation document requirements (EPUB 3.3 §7.2–7.4)

- The EPUB navigation document is a mandatory component; it is an XHTML content document with additional restrictions (§7.1).
- MUST conform to XHTML content-document requirements (§6.1.2), to the `nav` element content model (§7.3), and MUST include exactly one `toc nav` element (§7.2, §7.4.2).
- `page-list` and `landmarks` are OPTIONAL; each MUST NOT occur more than once (§7.4.3–7.4.4). Additional `nav` elements are allowed when typed with `epub:type` and subject to the same content model (§7.4.5).
- Manifest declaration: exactly one item with `properties="nav"` (EPUB 3.3 §5.6.2.1).

### `nav` content model (§7.3) — exact rules

- `nav` children, in order: `h1`–`h6` [0 or 1], then `ol` [exactly 1].
  - Note: EPUB 3.3 makes the heading optional. House includes a heading for a human-readable nav; do not cite it as a spec requirement.
- `ol`: `li` [1 or more].
- `li`: (`span` or `a`) [exactly 1], then `ol` [conditionally required].
- `span` and `a`: HTML phrasing content [1 or more].
- Every `a`/`span` MUST provide a non-zero text label after whitespace normalization (including `title`/`alt` of non-textual descendants).
- For `toc nav`, `landmarks nav` and `page-list nav`, every `href` MUST resolve to a top-level content document or fragment therein.
- An `ol` sublist MAY follow an `a`; it MUST follow a `span` (a `span` cannot be a leaf item); every sublist obeys the same primary-list model.
- Use `hidden="hidden"` on `page-list`/`landmarks` when the nav document is in the spine: `hidden` has no effect on dedicated reading-system navigation UIs, and can be combined with CSS `display` for viewport reading systems (§7.5).
- Reading systems may strip styling; avoid images/multimedia/MathML in nav labels (§7.3 caution).
- `toc nav` SHOULD order references to match the spine order and the target order inside each document (§7.4.2).

### `page-list nav` (§7.4.3)

- `epub:type="page-list"`; OPTIONAL and at most once; SHOULD contain only a single `ol` (no nested sublists).
- Destinations in content MAY be identified with the `pagebreak` term; accessibility technique requires `role="doc-pagebreak"` on those markers (Techniques §5.1.1).

### `landmarks nav` (§7.4.4)

- `epub:type="landmarks"`; OPTIONAL and at most once; SHOULD contain a single `ol`.
- `epub:type` is REQUIRED on every `a` descendant; MUST NOT repeat the same `epub:type` for the same resource/fragment.
- Recommended entries when available: `bodymatter`, `toc`. Techniques §4.3.3: include EPUB landmarks and do not rely only on ARIA roles; recommended to link the start of the body matter and major reference sections (toc, endnotes, bibliography, glossary, index). Labels must be human-readable.

## 2. Canonical nav.xhtml skeleton

```xml
<nav epub:type="toc" id="toc" role="doc-toc">
  <h2>جدول المحتويات</h2>
  <ol>
    <li><a href="ch01.xhtml#sec-1">القسم الأول</a>
      <ol>
        <li><a href="ch01.xhtml#sec-1-1">فرع</a></li>
      </ol>
    </li>
  </ol>
</nav>

<nav epub:type="page-list" id="page-list" role="doc-pagelist" hidden="hidden">
  <h2>قائمة الصفحات</h2>
  <ol>
    <li><a href="content.xhtml#page-1">1</a></li>
  </ol>
</nav>

<nav epub:type="landmarks" id="landmarks" hidden="hidden">
  <h2>المعالم</h2>
  <ol>
    <li><a epub:type="cover" href="content.xhtml#page-1">الغلاف</a></li>
    <li><a epub:type="toc" href="nav.xhtml#toc">جدول المحتويات</a></li>
    <li><a epub:type="bodymatter" href="content.xhtml#page-4">المحتوى الرئيسي</a></li>
  </ol>
</nav>
```

## 3. Page break markers in content

- House marker: `<span epub:type="pagebreak" id="page-k" role="doc-pagebreak" aria-label="صفحة k"></span>` placed immediately before the first content of page k.
- DPUB-ARIA `doc-pagebreak`: name MUST be an end-user-consumable page number identifying the page that is beginning; the locator MUST precede the content of the page it identifies (before a page header if present).
- Techniques §5.1.1: `role` is what AT processes; `epub:type` is a reading-system hook; `title` or `aria-label` is required; never use `<a>`; never `aria-hidden="true"`; do not leave the name empty.
- Every marker MUST be referenced by a page-list entry; every page-list link MUST target an actual pagebreak element (Ace: `epub-pagelist-broken` serious / `epub-pagelist-missing-pagebreak` serious).
- When the publication has a page list, `accessibilityFeature` must include `pageNavigation` and the metadata must carry `pageBreakSource` (Ace `epub-pagesource` serious if missing on a reflowable EPUB).

## 4. Integrity checks (stdlib, per EPUB)

```python
# for every nav anchor href "file.xhtml#frag": file exists in zip, is in spine,
# and the id exists in that file's XML tree. For page-list entries: the target
# element must carry role="doc-pagebreak" (or epub:type="pagebreak").
# Assert set(page-list fragments) == set(pagebreak marker ids) and counts match.
# Assert toc href order == (spine index, document order) ascending.
```

- Count page-list entries = count of pagebreak markers; assert both are N (the source page count) and that marker order equals page-list order.
- Assert the `toc` nav exists exactly once; `page-list` ≤ 1; `landmarks` ≤ 1; every `nav` has exactly one `ol` child; every `li` starts with one `a` or `span`; no `ol` is a direct child of `ol`.
- Assert no anchor href in toc/landmarks/page-list points outside the container.
- Assert every `<section epub:type="cover">` has no `role="doc-cover"`; `doc-cover` only on `img`; the last page carries `backmatter` (never `cover` or `backcover`) with no `doc-*` role.
- Assert every TOC `<li>` contains exactly one live link to its printed page (`page-NN.xhtml#page-N`) and every reference `<li>` contains exactly one live link wrapping the whole row.
- Assert `landmarks` has at least one `bodymatter` entry (Techniques §4.3.3 recommendation; house requirement when in spine).
