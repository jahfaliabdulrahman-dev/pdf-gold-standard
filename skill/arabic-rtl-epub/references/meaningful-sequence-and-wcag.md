# Meaningful Sequence and WCAG 2.1 SC 1.3.1 / 1.3.2

Sources: WCAG 2.1 (Recommendation, 06 May 2025) SC 1.3.1 and SC 1.3.2 + glossary; EPUB Accessibility Techniques 1.1 §4.2.1, §4.3.1–4.3.2, §4.4.2; a11y discovery vocabulary `readingOrder`.

## 1. The two success criteria (verbatim core)

### SC 1.3.1 Info and Relationships (Level A)

"Information, structure, and relationships conveyed through presentation can be programmatically determined or are available in text."

Relevant glossary terms: **structure** — the way the parts of a web page are organized in relation to each other; **relationships** — meaningful associations between distinct pieces of content; **programmatically determined** — determined by software from author-supplied data provided in a way that user agents, including assistive technologies, can extract and present in different modalities.

### SC 1.3.2 Meaningful Sequence (Level A)

"When the sequence in which content is presented affects its meaning, a correct reading sequence can be programmatically determined."

**Correct reading sequence** — "any sequence where words and paragraphs are presented in an order that does not change the meaning of the content."

## 2. What this means for EPUB markup

- Markup order (DOM order) is the reading sequence assistive technologies follow. Visual order produced by CSS/positioning must not differ from it (Techniques §4.2.1: "the visual presentation of the content match the underlying markup").
- Techniques §4.2.1 also covers synthetic spreads: a text spanning two content documents is read separately per document; order each document by the logical reading order across the spread (start of spanned text in the first document, conclusion in the next).
- **Eyebrow before `<h1>` stays before `<h1>`.** If the design shows a kicker/eyebrow above the title, emit it first in the DOM (`<p class="eyebrow">…</p>` then `<h1>…</h1>`). Do not hoist the heading over the eyebrow, do not use CSS grid/flex `order`, absolute positioning, or JS to swap them, and do not "fix" a validator by changing the DOM order. If a checker insists the heading must be first, the checker is wrong — record the exception.
- Heading levels are meaning, not styling: `h1` → `h2` → `h3` with no skipped level; a new document does not have to start at `h1` unless its first heading is top-level; the first heading in a document must have the highest heading number (a document that starts with `h3` must not contain an `h2` later) (Techniques §4.4.2).
- Roles do not repeat across chunked content (Techniques §4.3.2): e.g. `doc-part` belongs to the section carrying the part heading once, not to every chapter.
- `epub:type` is not a substitute for ARIA roles and does not satisfy 1.3.1 relationships (Techniques §4.3.1; EPUB 3.3 §C.2): `role` builds accessibility; `epub:type` is a reading-system hook.

## 3. Structure must survive presentation (SC 1.3.1 in EPUB)

| Content relationship | Markup that conveys it | Failure to avoid |
| :-- | :-- | :-- |
| List of related items | one `<ul>`/`<ol>` with one `<li>` per item | each item in its own singleton list; `<br>`-separated lines; typed bullets `•` |
| Nested list | nested `<ol>`/`<ul>` inside the parent `<li>` | nested list as a sibling of the outer list |
| Heading hierarchy | `<h1>`…`<h6>` reflecting the publication hierarchy | styled `<p>`/`div` as heading; skipped level (`h1 → h3`) |
| Data table | `<table>` with `<caption>`, `<thead>`, `<th scope="col|row">` | layout table; missing `scope`; missing `caption` (EPUBCheck `ACC-005`, `ACC-006`, `ACC-012`) |
| Footnote | `<aside epub:type="footnote" role="doc-footnote">` + `<a epub:type="noteref" role="doc-noteref">` | plain parentheses reference with no relationship |
| Page boundary | `doc-pagebreak` marker preceding the page content | marker after content; marker as text node only |
| Landmark sections | `epub:type` + role (`doc-chapter`, `doc-part`) on the section | roles on every chunk; roles on `body` |

- Empty inline elements (`<i></i>`, `<span></span>`) assert a relationship that has no content — delete them.
- Styling must not be the only carrier of meaning: headings are `<h1>`–`<h6>` (never bold paragraphs), emphasis uses `<em>`/`<strong>` (or `<i>`/`<b>` only for genuinely presentational emphasis), and every relationship in the table above exists as markup, not only as visual layout.

## 4. `readingOrder` metadata ties back to SC 1.3.2

- Accessibility discovery vocabulary §4.2.1.7 defines `readingOrder` as: "The ordering of the content in the markup matches its visual presentation, as described in success criterion 1.3.2 (Meaningful Sequence). For example, CSS styling is not used to position content visually in a different order from the markup."
- Declare `<meta property="schema:accessibilityFeature">readingOrder</meta>` only when this is true of the actual artifact (verify by comparing DOM text order vs rendered visual order page by page).

## 5. Automated checks (stdlib)

- **Text order == source order:** collect text from each spine document in document order; compare against the ordered blocks of the source (headings, paragraphs, list items, table cells). First mismatch is a P1 sequence defect.
- **Heading checker:** walk headings in spine/document order; assert no downward jump greater than +1 (h2→h4 forbidden), assert no heading number appears below the first heading's number (a document starting h3 cannot contain h2), and assert the first heading number is the maximum in that document.
- **Eyebrow check:** if a `.eyebrow` (or kicker class) exists, assert its index precedes the `<h1>` in document order and no CSS rule reorders it (`order:`, `position: absolute` on sibling wrappers).
- **List check:** assert every `ul`/`ol` has at least one `li`; assert no sibling lists of one item with the same class are stacked where one list was intended; assert no `ol` directly under `ol`.
- **Table check:** assert every `table` has a `caption`, a `thead`, and every `th` carries `scope`; assert no PDF synthetic `F-5` invisible comma bled into cell text.
- **Page count check:** `len(spine_items) == len(pagebreak_ids) == len(page_list_entries)` when the reading copy mirrors a 1:1 page mapping; report the three numbers together.
