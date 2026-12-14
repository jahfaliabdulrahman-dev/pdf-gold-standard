# Bidi Isolation and Arabic Layout (W3C Inline Bidi + ALReq)

Sources: W3C Inline Bidi Markup (`https://www.w3.org/International/articles/inline-bidi-markup/`, updated 2021-06-25), Unicode UAX #9, W3C Arabic & Persian Layout Requirements (`https://www.w3.org/TR/alreq/`), EPUB 3.3 §C.2.

## 1. Inline bidi — the rule from the W3C article

- Problems arise when content in one direction contains an inline phrase in the opposite direction (an "opposite-direction phrase"). Failures occur when that phrase: begins or ends with neutral characters, begins with a number, is followed by a number, is followed by another logically separate opposite-direction phrase, or contains a nested opposite-direction run.
- The default fix ("If you know the direction of all the text involved"): tightly wrap EVERY opposite-direction phrase in markup carrying `dir`.
  - Definition: "By tightly wrap, we mean that the element contains the entire opposite-direction phrase, and nothing but the opposite-direction phrase."
  - "Not only does the attribute apply the correct base direction to the phrase, but when browsers encounter the `dir` attribute on an element they (directionally) **isolate** the text inside the element from the text surrounding it."
- Use a `span` (or the existing inline element) with `dir="ltr"`, added to any existing language attribute: `<p>RTL_TEXT <span dir="ltr" lang="en">ltr_text</span></p>`.
- Nest properly: `<cite dir="rtl">RTL_TEXT <span dir="ltr">ltr_text</span></cite>` — mark every directional run and keep the nesting in the markup.
- Lists of separate phrases each get their own wrapper; the article's example wraps two logically separate URLs (`ltr_text, ltr_text`) as two spans, not per word.
- Unknown direction at run time: `dir="auto"` on the wrapping element, or a `<bdi>` (without `dir`, `bdi` behaves as `dir="auto"`).
- `&lrm;` / `&rlm;` only address the isolation problem; they do not fix the earlier failures; markup is preferred because it also carries `lang` (fonts, voice browsers, spell checking). Do NOT write those named entities in XHTML (undefined in XML) — use U+200E/U+200F or numeric references if absolutely needed.
- `bdo` is a bidirectional override for special/educational cases only; it requires `dir="rtl"` or `dir="ltr"` (not `auto`); do not confuse it with `bdi`.
- Without markup: isolate with U+2067 RLI / U+2066 LRI + U+2069 PDI, or U+2068 FSI; avoid RLE (U+202B) / LRE (U+202A) / PDF (U+202C) because they do not isolate; markup is recommended over control characters.

### House form — ONE `<bdi>` per contiguous phrase

- Every contiguous Latin / opposite-direction phrase is ONE bidirectional phrase: wrap it ONCE in `<bdi dir="ltr" lang="en" xml:lang="en">` — even when it contains spaces, `#id`, `/`, `.`, `-`, or mixed tokens like `3b`, `PDF/A-3b`, `#09211B`, URLs, paths, acronyms, book titles.
- Never wrap the words of one phrase in separate `<bdi>` elements inside an Arabic `dir="rtl"` paragraph: that splits one phrase into multiple isolated runs and breaks the tight-wrap contract (spaces/punctuation/adjacent numbers reorder again and TTS reads detached words).
- Example — source sentence: `متاح بصيغة PDF/A-3b منذ #09211B (إصدار 3b)`. Markup: `متاح بصيغة <bdi dir="ltr" lang="en" xml:lang="en">PDF/A-3b</bdi> منذ <bdi dir="ltr" lang="en" xml:lang="en">#09211B</bdi> (إصدار <bdi dir="ltr" lang="en" xml:lang="en">3b</bdi>)`.
- The whole element must contain nothing except the phrase; never include the trailing Arabic comma/period inside the `<bdi>`.
- Keep `lang="en"` + `xml:lang="en"` on the same wrapper so fonts/TTS/spellcheck switch language.
- A `span dir="ltr" lang="en"` is valid per the article; the house standard uses `<bdi>` for consistent isolation semantics.

## 2. ALReq — writing mode, joining, numerals, layout

- §3.1 Writing mode: Arabic script is written right-to-left; numbers (even Arabic numbers) are written left-to-right, as is text in any LTR script; when the main script is Arabic, page and document layout directions are right-to-left.
- §3.2 Bidirectional text: the Unicode Bidirectional Algorithm (UAX #9) governs mixed-direction rendering.
- §4.2.7 Diacritics: multiple diacritics may attach to one base; fonts supply combined-mark positioning.
- §4.3.4 Joining control: ZWNJ U+200C enforces disjoining; ZWJ U+200D enforces joining; TATWEEL U+0640 enforces joining but has a visible glyph — "highly recommended to only use ZWJ for joining control".
- §6.1.2 Numeral families and bidi category: European digits U+0030–U+0039 and Eastern Arabic-Indic U+06F0–U+06F9 are EN (European Number); Arabic-Indic digits U+0660–U+0669 (Eastern Arabic-speaking countries incl. Saudi Arabia) are AN (Arabic Number) — the different bidi category produces different ordering in RTL context.
- §6.1.3 Numeral formatting: European uses `,` and `.` (grouping/decimal per region); Arabic-Indic uses U+066B Arabic Decimal Separator `٫` and U+066C Arabic Thousands Separator `٬` (example `١٬٢٣٤٫٥`).
- §7.1 Line breaking: Arabic wraps between words (no hyphenation across lines → CSS `hyphens: none`).
- §7.2–7.2.7 Alignment & justification: Arabic lines are normally right aligned; justification mechanisms include inter-word spaces, intra-word spaces, wider glyph forms, kashida, ligatures; excessive kashida produces uneven colour.
- §7.3 Text spacing: stretching in Arabic is not equidistant letter-spacing in non-cursive scripts; it is not applied evenly between all characters.
- §7.4 Baselines: Arabic ascenders/descenders extend much further than Latin — align mixed-script text carefully.

### House CSS rules (derived, measured in-house where noted)

| Rule | Basis | Why |
| :-- | :-- | :-- |
| `letter-spacing: normal` (never non-zero on Arabic) | ALReq §7.3 + §4.3 cursive joining | non-zero letter-spacing separates connected glyphs |
| `line-height >= 1.65` (house: 1.7) | ALReq §7.4 ascenders/descenders + diacritics §4.2.7 | diacritics and descenders clip/collide across lines (threshold is a house value) |
| `hyphens: none` | ALReq §7.1 | Arabic wraps between words |
| `text-align: start` (not `left`) | ALReq §3.1/§7.2 | alignment follows writing direction |
| logical properties `margin-inline-start`, `padding-inline-start`, `border-inline-start` | RTL layout mirroring | physical left/right breaks under direction changes |
| no mid-word `<span>` splitting an Arabic word | ALReq §4.3 joining | split text nodes break shaping/selection |
| never hardcode opaque background+text pairs on prose | reader dark mode | fixed light backgrounds turn into unreadable boxes in night themes (house) |
| wrap wide tables in `<div class="table-wrap" dir="rtl">` with `overflow-x: auto` | RTL table layout | keeps direction on the scroll container (house) |

## 3. Quick verification

- Regex over every XHTML text node: Latin run containing a space or `#`/`/`/`.`/`-`/mixed digit-letter must be inside one `<bdi dir="ltr" lang="en" xml:lang="en">`; count open/close pairs and assert no `<bdi>` contains only one word of a multi-word phrase (house gate).
- Assert no U+200E/U+200F/U+202A–U+202E/U+2066–U+2069 inside text nodes when markup is available.
- Assert no `letter-spacing` value other than `normal` or `0`; assert `line-height` numeric >= 1.65 on body text; assert `hyphens: none`.
- Assert every `dir="ltr"` or `<bdi>` carries `lang="en"` (plus `xml:lang` in XHTML) when the text is English/Latin.
