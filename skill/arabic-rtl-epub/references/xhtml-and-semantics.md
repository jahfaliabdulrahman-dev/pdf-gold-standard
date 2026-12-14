# Strict XHTML5, Structural Semantics, and DPUB-ARIA

Sources: EPUB 3.3 §3.9, §6.1.2–6.1.4, §7.3, §C.2; EPUB Type to ARIA Role Authoring Guide 1.1 §2, §3.1–3.6; DPUB-ARIA 1.1 `doc-cover`, `doc-pagebreak`, `doc-pagelist`; EPUB SSV 1.1 §2; WCAG 2.1 SC 1.3.1–1.3.2; Techniques 1.1 §4.2.1, §4.3.1–4.3.2, §4.4.2, §5.1.1.

## 1. Strict XHTML5 (EPUB 3.3 §6.1.2, §6.1.4, §3.9)

- An XHTML content document MUST be an HTML document that conforms to the XML syntax, and MUST conform to the HTML conformance criteria unless explicitly overridden by §6.1.4.
- XML 1.0 knows only five predefined entities: `&amp;`, `&lt;`, `&gt;`, `&quot;`, `&apos;`. HTML-only names such as `&nbsp;`, `&rlm;`, `&lrm;`, `&mdash;` are undefined → EPUBCheck `RSC-005` ("Error while parsing file").
- Write the character directly in UTF-8 (U+00A0 NBSP, U+200F RLM, U+200E LRM, U+2014 em dash) or a numeric character reference (`&#160;`, `&#x200F;`).
- Every attribute needs a value: boolean attributes take XML form `hidden="hidden"` (or `hidden=""`); a bare `hidden` is not well-formed XML.
- Empty elements self-close (`<meta .../>`, `<br/>`, `<img .../>`).
- Root tag pattern (house):
  `<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="ar" xml:lang="ar" dir="rtl">`
- `epub:type` MAY be used in content documents; MUST NOT be used on `head` or metadata content (§6.1.3.1). It never substitutes for a role (§C.2).

### Lists — grouped, semantic, nested correctly

- Use real `<ul>`/`<ol>` with `<li>` children for related items (WCAG 2.1 SC 1.3.1: structure and relationships must be programmatically determinable).
- One list groups all its items: do NOT emit one singleton `<ul><li>…</li></ul>` per item; that manufactures N "list of 1" announcements and hides the relationship (house rule, derived from SC 1.3.1 and screen-reader/TTS behaviour).
- A nested `<ol>`/`<ul>` lives inside the `<li>` it belongs to — never directly inside another `<ol>`; in the EPUB navigation document this is a content-model requirement (§7.3: `li` = (`span` or `a`) [exactly 1] then `ol` [conditionally required]).
- Never split a list item's sentence into separate lists to create visual spacing; spacing is CSS.
- Empty inline elements (`<i></i>`, `<span></span>`, `<b></b>`) carry no content and no meaning: delete them (a paragraph that needs emphasis needs actual text inside the tag).

### Headings and repeated roles

- Headings h1–h6 must reflect the publication hierarchy, not the chunk boundary: a chapter inside a part is h2 when the part heading is h1; the first heading in a document must have the highest number in that document (Techniques §4.4.2).
- Do not repeat a role (e.g. `doc-part`) across chunked content: apply it once, to the section holding its heading (Authoring Guide §3.2).
- Never put a `role` on `<body>`; `body` has the implied role `document` and cannot be given another role (Authoring Guide §3.4).
- One digital-publishing role per `role` attribute; extra roles are fallbacks from WAI-ARIA only, never abstract roles (Authoring Guide §3.1).
- Label landmark roles: `aria-labelledby` when a label exists in text, else `aria-label`; duplicate landmarks in one document need unique labels (Authoring Guide §3.3).

## 2. Cover vs back cover vs cover image

| Concept | Markup | Normative source |
| :-- | :-- | :-- |
| Splash / cover section | `<section epub:type="cover">` — **no** `role="doc-cover"` | SSV 1.1 `cover`: usage `section`, `body`; Authoring Guide §2 table maps `cover` → *No Role* |
| Cover image | `<img role="doc-cover" src="…" alt="…"/>`; manifest `properties="cover-image"` on the image item | DPUB-ARIA 1.1 `doc-cover` (superclass `img`); Authoring Guide §2 table allows `doc-cover` on `img` only; EPUB 3.3 §D.6.1 |
| Back cover / last page section | `<section epub:type="backmatter">` — no `role="doc-cover"` / no `doc-*` role | SSV 1.1 `backmatter`; `backcover` is not an SSV 1.1 term (EPUBCheck `USAGE(OPF-088)`) |

- Authoring Guide §3.6 ("Cover role is for images"): `doc-cover` is related to the `cover-image` semantic (the cover image resource in the package document), not to `cover`. "Do not use this role to identify a section of content containing the cover. Placing the role on an HTML section element, for example, informs assistive technologies to treat the element like they would an image. In practical terms, this means that none of its content will be available."
- If a cover section needs a landmark label, keep the section and add `aria-label` or `aria-labelledby` (Authoring Guide §3.6). For a `div`, the general `region` role is also needed.
- **SSV 1.1 has no `backcover` entry:** §2 defines `backmatter`, `bodymatter`, `cover`, `covertitle`, `frontmatter`; `backcover` appears only in the archived EPUB 3.0 wiki draft. The house uses `epub:type="backmatter"` on the last page/back cover wrapper (no `role="doc-cover"`, no `doc-*` role). EPUBCheck reports an unrecognized `epub:type` value as usage-level `OPF-088` (Severity USAGE — "Unrecognized epub:type value"); run EPUBCheck with `-u` and require `0 usage` so this class cannot hide behind a 0 fatal / 0 error / 0 warning line.

## 3. `epub:type` ↔ DPUB-ARIA role map (house subset)

| Structure | `epub:type` | `role` | Allowed element(s) |
| :-- | :-- | :-- | :-- |
| Page break | `pagebreak` | `doc-pagebreak` | marker element (`span`; ARIA in HTML gives `span` "Any role"; the guide table's last column lists `hr`) — name = page number |
| Table of contents | `toc` | `doc-toc` | `<nav>` |
| Page list | `page-list` | `doc-pagelist` | `<nav>` |
| Chapter | `chapter` | `doc-chapter` | `section` |
| Part | `part` | `doc-part` | `section` |
| Bibliography | `bibliography` | `doc-bibliography` | `section` |
| Footnote | `footnote` | `doc-footnote` | `aside` |
| Note reference | `noteref` | `doc-noteref` | `a` |
| Cover image | `cover-image` (manifest) | `doc-cover` | `img` |
| Cover section | `cover` | *No Role* | `section` / `body` |
| Frontmatter / bodymatter / backmatter | `frontmatter` / `bodymatter` / `backmatter` | *No Role* | `section` / `body` |

Source: EPUB Type to ARIA Role Authoring Guide 1.1 §2 mapping table (columns: SSV term, EPUB manifest property, DPUB-ARIA role, WAI-ARIA role, elements allowed on); DPUB-ARIA 1.1 role definitions; SSV 1.1 §2–§4. The allowed-element column here shows the house usage; the guide's own last column plus ARIA in HTML is the authority (`span` is among the elements that accept any role — ARIA in HTML §3, `span` row: "Any `role`").

### `doc-pagebreak` requirements

- DPUB-ARIA 1.1: authors MUST ensure the name is an end-user-consumable page number identifying the page that is beginning; the locator MUST precede the content of the page it identifies; when a page header exists the locator SHOULD be placed before it.
- Techniques 1.1 §5.1.1: the `role` attribute is what assistive technologies process (`epub:type` is not recognised by AT); apply both for compatibility; a `title` or `aria-label` attribute is required (it is the announced value). Do not use `<a>` for page-break locations; do not set `aria-hidden="true"` on the pagebreak, and never leave its name empty.
- House form: `<span epub:type="pagebreak" id="page-7" role="doc-pagebreak" aria-label="صفحة 7"></span>`.

## 4. Meaningful order at the block boundary (eyebrow before `<h1>`)

- WCAG 2.1 SC 1.3.2 + Techniques 1.1 §4.2.1: the order in which content is presented must match the underlying markup (visual presentation vs reading order); chunking across documents must not break a spanned text.
- A visual kicker/eyebrow placed above a title stays BEFORE the `<h1>` in DOM order: `<p class="eyebrow">…</p>` then `<h1>…</h1>`. Do not hoist the heading, do not use CSS `order`/`position`/JS to rearrange, and do not move the eyebrow after the heading to satisfy a checker — fix the checker.
- Heading levels skip nothing: h1 → h2 → h3 in document order; an `h1 → h3` jump is a defect (Techniques §4.4.2).

## 5. Fast assertions (stdlib, when no repo gate exists)

- Parse every `.xhtml` and `.opf` with `xml.etree.ElementTree.fromstring` — failure = malformed XML.
- Regex search for `&(?!amp;|lt;|gt;|quot;|apos;|#)` → any hit is an undefined entity.
- Search for `=(?:"|')?[^"'> ]*(?:&nbsp;|&rlm;|&lrm;)` before parsing to name the offender.
- For each `role="doc-cover"` element assert its tag is `img`; for each `epub:type="cover"` element assert it has no `role` attribute; the last page's section carries `epub:type="backmatter"` (never `cover`/`backcover`) with no `doc-*` role.
- Assert every `<ul>`/`<ol>` has ≥ 1 `<li>` and that consecutive sibling `<ul>`s are not singletons of the same class.
- Assert heading sequence has no skip greater than +1 down the tree (h1→h2→h3).

## 6. Visual pairing in mobile reading systems (Android WebView / @Voice)

- **`<dd>` margin trap in Android WebView:** the browser default `dd { margin-inline-start: 40px }` survives into @Voice and pushes every `<dd>` definition onto an indented line, producing an unexplained gap at the start of type-scale rows. Always reset `dl, dt, dd { margin: 0; padding: 0; }` in the EPUB CSS; better still, render a two-part type-scale row as one `<ul>` item `<li><b>term:</b> definition</li>` on a continuous line.
- **Merge short metric and pair cards into one line:** a number standing alone (`<p class="big">`) or a value split from its label (`<p class="cap">`, `<p class="cnm">` + `<p class="chex">`, `<p class="ts-lbl">` + `<p class="ts-val">`) reads as an orphan block and breaks the semantic pairing on phones. Emit one clean list per group — `<ul class="metrics">`, `<ul class="swatches">`, `<ul class="toc-summary">`, `<ul class="ts-table">` with `<li><b>{label}:</b> {value}</li>` (or `<li><b>{big}</b> {cap}</li>` for metrics), `list-style: none; padding-inline-start: 0; line-height: 1.7`, and keep Latin/hex values in one `<bdi dir="ltr" lang="en" xml:lang="en">` wrapper. Verify no `<p class="big">`/`<p class="cap">` survives and the `dd` reset exists in `reading.css`.
