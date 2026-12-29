---
name: arabic-rtl-pdf
description: "Use when producing an Arabic/RTL PDF report or fixing broken Arabic in a PDF (عربي — تقرير PDF عربي): Chrome print, PyMuPDF bookmarks and nav buttons, and a delivery gate proven able to fail. House gold standard."
version: 1.3.14
metadata:
  hermes:
    tags: [pdf, arabic, rtl, report, chrome, weasyprint, pymupdf, interactive, bookmarks, gold-standard]
    related_skills: [pdf-generation, pdf-editing, diagram-design]
triggers: ["pdf عربي"]
---

# Arabic / RTL PDF Generation (macOS)

For Arabic or any RTL-language PDF reports, **Chrome headless from an HTML file
is the most reliable path** on macOS. It provides full CSS `dir="rtl"`,
proper Arabic glyph shaping, `@page` margins, page counters, and rich layout
— all without font-fallback hacks. Validated 2026-08-03: produced a 17-page
Arabic RTL PDF report (731KB) with zero font issues.

fpdf2 has **no true RTL shaping** — Arabic letters render disconnected.
WeasyPrint works only after a pango fix (below). Chrome is the default.

**House standard — applies to every multi-page deliverable:** live navigation
buttons + bookmark sidebar on anything over ~4 pages, one font family with
multiple weights, dark/light page rhythm on long documents, footer with
running title + page number on every content page, Arabic-Indic numerals in
content, and an automated verification pass before delivery. Full spec (palette,
type scale, nav geometry, components): `references/professional-pdf-standard.md`.
Default typeface for the standard: IBM Plex Sans Arabic (Google Fonts,
weights 300–700, embedded); the macOS system fonts above remain fine for quick
internal reports.

## Delivery gate (run before every delivery — and in CI)

The house standard is machine-checkable. Assert it with ONE script that runs
identically locally and in CI (never a CI-only variant) and exits non-zero on
any failure, so a green CI badge means the standard held. Checks that catch
real regressions, cheapest first:

- **Page count matches the intended build** — a silently dropped page is the
  classic miss and no human notices at a glance.
- **Viewer preferences**: `SinglePage` layout + RTL reading direction
  (`/Direction /R2L`). Print-only defaults make the deliverable open two-page
  and left-to-right in the reader.
- **Every interactive link**: count + each rect targets its own destination —
  aliasing two buttons to one target passes code review and fails on first click.
- **TOC/bookmark entries**: count and hierarchy.
- **Fonts actually embedded** (page font list / `pdffonts`) — a fallback face
  slipping in is invisible in the HTML but obvious in print. **Assert the
  family list contains ONLY the intended faces**: an unexpected extra entry
  (e.g. `ArialMT`) is a glyph outside every web-font subset's `unicode-range`
  falling back silently — find the character and replace it, never accept it.
  Re-check the list after every text edit; adding one symbol re-introduces it.
- **Document title set.**
- **Printed contents equals the bookmark outline.** The numbers a reader sees in the body must equal what the
  sidebar says: parse the printed numbers from the contents page (digits survive extraction even where the
  surrounding Arabic does not) and compare them with `get_toc()`; on mismatch, rebuild with the measured numbers
  and regenerate. A gate that CANNOT read them must fail, not pass — a `zip()` over an empty parse iterates zero
  times and reports clean.
- **No dead buttons**: every navigation link must target a page OTHER than its own. The “next” button on the last
  content page wraps to the contents page rather than pointing at itself, and a self-link fails the build.
- **No blank / overflow pages**: reject a page whose extracted text is far below the document's MEDIAN (a page
  carrying the footer alone is an overflow artifact). Compare relative to the median and EXCLUDE the cover and the
  contents page — their text is legitimately shorter, so an absolute threshold flags valid pages and misses
  overflow on text-dense documents. A page carrying IMAGES is legitimately text-light: treat a page as blank only
  when it is below the threshold AND carries no image, or a figure page fails the build.
- **Preview, Acrobat & fast iteration**: see `references/print-render-pitfalls.md` for macOS Preview's bordered-table copy crash (use borderless zebra rows), inline diacritic selection limits, `/PageLabels` prefix hygiene, and `--fast` preview vs full gated builds.
- **Pure-Line Authoring Standard (قانون السطر الصافي)**: see `references/print-render-pitfalls.md` — one line = one direction and weight; sadr/ajuz on staggered, mirrored lines with no ornament; one digit system in running text with `٫`/`٬` checked in the `cmap`, and digit names never attributed to W3C/Unicode; strip prose diacritics; confine full vocalisation and mixed-script reading to the EPUB 3.3 companion.
- **Reflow-reader order (@Voice / قارئات إعادة التدفق)**: see `references/reflow-reader-order.md` — a reader that ignores the tag tree follows **draw order**, infers headings from **font size**, and merges close lines. Draw order = reading order per block: caption after its image, overlay word after its image, heading clearly larger on its own line, every verse hemistich its own line. Gate it with `scripts/reflow_gate.py` (PDFium + pdf.js), not only the tag tree.

### Hardening the gate itself (do this the first time, not after a bug ships)

A gate that has never been seen FAILING is unverified. Each rule below exists
because the naive check passed while the defect shipped. Full recipes with code:
`references/pdf-gate-hardening.md`.

- **Prove it measures — mutate and require a refusal.** On an in-memory copy,
  swap two buttons' destinations and, separately, redact a text block; re-run the
  gate and assert a non-zero exit AND the expected check name. Ship that as
  `gate_selftest.py`. Do not accept "all checks passed" as evidence that the
  checks read anything.
- **Bind every element to its own slot — never compare a sorted set.** Two nav
  links with swapped destinations keep an identical multiset. Derive the expected
  target from the button's x-slot (plus its drawn label) and compare link by link.
- **Clip content above the footer band; bottom padding does not prevent overlap.**
  Give the content box an explicit height ending above the footer/nav strip with
  `overflow: hidden`. Then measure the hidden remainder from INSIDE the browser
  (`scrollHeight − clientHeight` per content box, read back with `--dump-dom`):
  clipped text is absent from the PDF, so no PDF-side check can ever see it.
  `zoom` does not move `scrollHeight` — tighten with real `line-height`/font-size,
  otherwise the measurement stays blind to your own fix. Bound the tightening
  steps and FAIL the build when a section still overflows; a section taller than
  the page is a structure problem — split it into two sections.
- **Locate headings by page count, not font size.** Measuring section starts by
  "max span ≥ 15pt" breaks the moment you tighten or zoom a page (headings fall
  under the threshold and the build claims sections vanished). Assert instead
  that the file has exactly `cover + contents + N` pages and map section → page
  by order; that is the failure mode you actually care about (an overflowed
  section spawning an extra page).
- **Coverage of rendered text: whitespace-insensitive, and not ASCII-only.** The
  Chrome text layer inserts a space inside `->` and breaks a long unbreakable
  token when it wraps, so match with ALL whitespace stripped ("did this line
  appear" ≠ "did it print with the same spacing"). An ASCII-only filter silently
  covers a fraction of an Arabic code appendix while reporting "N/N lines" — add
  a numeric-total check (declared ranges contiguous, ending at the real line
  count) and a per-page Arabic-character budget (drawn ≤ source × 1.02 = suspect),
  since headers add Arabic text to every page.
- **Page number and total can share ONE text span.** Extract char-level positions
  (`get_text("rawdict")`) and compare the x-order of the decoded runs; reading a
  span's bbox makes both numbers share an x and the order check blind. On the last
  page the two numbers are equal — require two runs there and skip the ordering.
- **Never leave a number in the report body that is not derived from a delivered
  evidence file.** Deposit raw logs plus a derived summary under `evidence/`, and
  build the prose from that summary. A hand-typed figure (a measured count, a
  timing, a distribution) survives review and goes stale on the next rebuild.
- **Embed the producing code's hash + a timestamp inside every run record.**
  Otherwise "the same code produced these N runs" is unverifiable: two batches
  writing the same temp paths are byte-identical and prove nothing.
- **Prove embedded images are the delivered files.** Count equality alone passes
  while an image is duplicated. Match each embedded image to its file with a
  downsampled perceptual signature and require a unique 1-to-1 mapping, and fail
  on byte-identical consecutive screenshots — a "live" shot taken after the run
  already finished is a duplicate, not evidence.

Reference implementation — this skill lives in the `pdf-gold-standard` repo (`skill/arabic-rtl-pdf/`);
paths below are relative to the repo root (`../../` from this file):
`nav_spec.py` (ONE set of numbers: outline, button slots + targets, contents rows, allowed fonts —
`build.py` injects from it and the gate checks against it), `scripts/verify_pdf.py` (the gate: per-slot
targets, R2L, font allow-list, printed contents numbers = links = outline, blank pages),
`scripts/gate_selftest.py` (23 mutations, each must be caught; the gate's `render` check reads the pixels of
every nav slot — ink present, a five-number signature of that icon (ink share, centre of mass, spread) AND the
shape itself against the icon the source HTML draws (IoU ≥ 0.80; own icon 0.93–0.99, any other ≤ 0.41), so a
strip that is not drawn, two swapped arrows or another icon fail even when every link is right; `provenance`
refuses a file whose source stamp is not the gate's own truth) and `.github/workflows/build-pdf.yml`
(macOS runner — same fonts as the owner's Mac — build → gate → selftest → artifact; release on `v*`).
`build.py` builds into `<out>.partial.pdf` and publishes only after the gate passes.

## Working recipe (Chrome headless)

### 0. Size the deliverable to its purpose, not to the toolchain

Match the document's weight to what it is FOR. A homework answer is two pages
of condensed answers plus one evidence page (the screenshot, the comparison,
a source line) — no literature review, no methodology section, no reference
list unless the course itself is the source. When the requester says «هذا ليس
بحث», condense the answers to what the grader asked and let the page breathe;
padding a short answer with prose to fill a page reads as inflation and gets
penalised. Ask for the page budget if it is not stated.

When the source is course material, mine it for the course's own vocabulary
and quote its exact phrases — an answer written in the lecturer's terms scores
better than one translated into generic prompt-engineering English.

### 1. Write the HTML file

**House default: embed the font in the file.** One family — IBM Plex Sans Arabic, whose Arabic and Latin
subsets share one family name — inlined as base64 woff2 from `@fontsource/ibm-plex-sans-arabic`
(`npm pack @fontsource/ibm-plex-sans-arabic && tar xzf *.tgz` → `package/`). The output then no longer depends on
the machine's fonts. Measured 2026-11-13 (Chrome, Linux): the same page built under two different system font sets
embedded only `IBMPlexSansArabic-Regular` + `-Bold`, gate PASS both times; a system-font stack instead resolved Latin
to whatever `sans-serif` maps to (`LiberationSans`, then `Inter` after one `fc-cache` rebuild). Residual, cause not
isolated: glyph x-positions shifted ≤ ~1.3 pt between the two font sets — fonts, text and page count identical.

In this repo `build.py` does it: `fonts/fonts.css` + the woff2 files in `fonts/` (IBM Plex Sans Arabic
300–700, SIL OFL) are inlined as base64 data URIs and remote font `<link>`s are dropped. For another project copy
`fonts/` and that step; or inline a `@fontsource/ibm-plex-sans-arabic` npm package's `<weight>.css` the same way —
every subset keeps its own `unicode-range` under the one family name.

```html
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<style>
  /* {FONT_CSS}  ← inlined by build.py from fonts/fonts.css */
  @page {
    size: A4;
    margin: 18mm 16mm 20mm 16mm;
    @bottom-center { content: "الصفحة " counter(page) " من " counter(pages); font-size: 8pt; color: #8a8a8a; font-family: "IBM Plex Sans Arabic", sans-serif; }
  }
  body { font-family: "IBM Plex Sans Arabic", sans-serif; color: #1c1c2e; font-size: 10pt; line-height: 1.75; }
  /* section dividers */
  .section { page-break-before: always; }
  /* cards that must not split across pages */
  .card { page-break-inside: avoid; }
</style>
</head>
<body> ... </body>
</html>
```

Gate: the embedded family list must be exactly `IBMPlexSansArabic-*`, plus the macOS system face (`GeezaPro`) on the
vocalised basmala page only — tashkeel still needs the system font, see "Arabic type" below. `sans-serif` is only a
safety net and its appearance fails the build. The allow-list lives in `nav_spec.py`.

**Quick internal report on the owner's Mac only (no embedding):** `font-family: "GeezaPro", "Helvetica Neue",
sans-serif` in EVERY stack including `@page` boxes. `SF Arabic` / `.SF Arabic` exist on macOS but Chrome does NOT
resolve either name (measured 2026-11-13; Pitfall 12c). Not reproducible on any other machine.

### 2. Print

Run Chrome through Python `subprocess.run` (on Hermes: inside `execute_code` — see "Agent notes"). On Linux use
the `google-chrome` / `chromium` binary; Playwright works too: `page.pdf(path=…, format="A4",
print_background=True, prefer_css_page_size=True)`.

```python
import subprocess, os
final = "/Users/<user>/Downloads/report.pdf"
out = final[:-4] + ".partial.pdf"   # same directory -> atomic os.replace (Pitfall 10)
r = subprocess.run([
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "--headless", "--disable-gpu", "--no-sandbox",
    f"--print-to-pdf={out}",
    "--no-pdf-header-footer",
    "file:///tmp/report.html"
], capture_output=True, text=True, timeout=90)
print("exit:", r.returncode, "exists:", os.path.exists(out))
# only after the delivery gate passes on `out`:
# os.replace(out, final)   # a failed run never clobbers the last good file
```

Exit 0 + file exists = success. stderr may print a harmless allocator warning
("Trying to load the allocator multiple times") — ignore it.

### 3. Verify — machine checks, then the human look

```python
data = open(out, 'rb').read()
pages = data.count(b'/Type /Page') - data.count(b'/Type /Pages')
print("Pages:", pages, "Size:", len(data), "Header:", data[:8])
```

Exit 0 proves the printer ran, not that the page is readable. Before delivering,
**render the first page to an image and look at it** — glyphs connected, direction
right-to-left, table columns in the intended order, nothing clipped at the margins:

```bash
sips -s format png out.pdf --out /tmp/page1.png    # then view the PNG
```

**When the source is a markdown file that will change again**, convert it with a
small repo tool rather than hand-writing HTML per document — hand-written HTML makes
the second revision a new project. Subset to cover, in order: headings, paragraphs,
blockquote, ordered/unordered lists, pipe tables, bold, inline code, horizontal
rules — HTML-escape the text FIRST, then re-apply inline markup. Working shape:
`tools/to_pdf.py --md <doc> --out <file>`, with the converter unit-tested (RTL
attributes present, table rows parsed, HTML escaped).

Deliver the file with the agent's own file-delivery mechanism (see "Agent notes").

## Interactive layer — nav buttons, bookmarks, live links

Chrome-printed PDFs carry no bookmark sidebar; the interactive layer is added
in a PyMuPDF (fitz) post-pass — proven chain: HTML design → Chrome print →
`doc.set_toc()` + `page.insert_link()` → readback verification. Button
geometry (4 fixed buttons per content page) and full code:
`references/interactive-pdf-layer.md`.

## Arabic type: tashkeel and fonts (measured 2026-09-13)

- **Webfont mark-placement trap**: Chrome + Google-Fonts woff2 subsets
  (IBM Plex Sans Arabic, Amiri) render combining marks (shadda, fatha,
  superscript alef) DISPLACED in this environment — at any size, whatever the
  mark order. macOS system fonts (GeezaPro / SF Arabic / Damascus) attach them
  correctly. Vocalized display text uses the system stack
  `'.SF Arabic','GeezaPro','Damascus',serif`; the PDF then embeds the system
  face (GeezaPro verified inside the output). Proved by rendering the same
  verse in five stacks side by side.
- **House rule — prose carries no tashkeel**: strip all combining marks with
  a character class over U+064B..U+0652, U+0653..U+0655 and U+0670 (as in `scripts/verify_pdf.py`), keeping
  U+0640 (tatweel/kashida).
  Vocalize ONLY the basmala, or a showcase block the spec declares (pitfalls rule 3).
- **Never hand-type vocalized text**: source the basmala from
  `api.alquran.cloud/v1/ayah/1:1/quran-uthmani` (strip the leading BOM).
  Hand-typed mark ORDER is often non-canonical and renders broken even in
  correct fonts.
- **Local-first fonts**: base64-embed the woff2 files into the print HTML
  (deterministic + offline) and drop the remote `<link>`s in the build step —
  see "1. Write the HTML file" above and `build.py`.

## Forensic audit of a reference PDF

To match or decode a professionally produced reference — creator tool,
embedded fonts, link/button scheme, palette, type scale, dark/light rhythm,
margins — follow `references/pdf-forensics.md`. It extracts a complete design
spec from any PDF using pdfinfo, pdffonts, PyMuPDF, and PIL.

## WeasyPrint alternative (macOS pango fix)

WeasyPrint is NOT drop-in on macOS: the Python.framework interpreter cannot
find Homebrew's pango/glib/cairo — fails with
`OSError: cannot load library 'libgobject-2.0-0'` even though
`brew list` shows pango/glib/cairo installed. The fix:

```bash
cd /tmp && uv venv wp-venv --python 3.11 && source wp-venv/bin/activate
uv pip install weasyprint
DYLD_LIBRARY_PATH=/opt/homebrew/lib python3 -c "import weasyprint; print(weasyprint.__version__)"
```

`DYLD_LIBRARY_PATH=/opt/homebrew/lib` is required on EVERY invocation (the
framework Python does not search Homebrew lib dirs). Once running, WeasyPrint
69+ handles Arabic RTL correctly with proper fonts.

## Arabic copy/paste — rebuild the text layer after Chrome

Chrome's text layer breaks Arabic copy: Skia writes RTL runs in visual order but stores each ligature glyph's two
letters (لأ، لا، في، بي، ئي… — 22 kinds, 139 places in the guide) in logical order via `/ActualText` or a multi-letter
`/ToUnicode`, and readers reverse the whole run, flipping the pair (الأتمتة → األتمتة, في → يف). Measured on the guide:
words in order — Preview 81%, PDFium 37%, pdf.js 12%.

Fix (house default, last step of `build.py`): `scripts/fix_text_layer.py` — every glyph carries exactly ONE base code
point (Presentation Forms folded to base letters); a ligature keeps its glyph for its last letter and gets an INVISIBLE
copy (`3 Tr`) of the same outline for each remaining letter; kerning gaps inside a word get a duplicate
glyph alias with hmtx = /W (C1). Drawing is
untouched (0 differing pixels at 300 dpi). After: Preview 98% (0.982 with PDFKit, gate metric), PDFium 95%, poppler 95% words in order. The gate checks
it twice: `text-layer` (no Presentation Forms, no multi-letter glyph) and `copy-fidelity` (PDFium vs the source words).
Glyph widths (PDF/A 6.2.11.5, PDF/UA 7.21.5: a DRAWN glyph's /W must equal the embedded font program; hidden
`3 Tr` glyphs are exempt). veraPDF 1.28.2 on the guide: Chrome's own output 0 failures of this rule, the first
text-layer rebuild 22, now 0 (C1: the drawn glyph is a duplicate with hmtx = /W; the old default was 1). What it took: (a) the drawn
ligature glyph keeps its full width and carries the second-to-last letter; earlier letters are hidden 0.02 em
copies just left of it, the last letter a hidden copy 0.12 em short of its right edge (closer, MuPDF drops it as
fake bold when the next glyph is the same letter — سس، لل); the jump back from the glyph's end to that copy must
stay under 0.2 em or pdf.js starts a new item (0.32 em cut the line at «لله»); (b) the space redrawn in the word's
font is a hidden glyph; (c) a kerning gap after a DRAWN glyph: C1 (10 Dec 2026) adds a COPY of the glyph to the
embedded TrueType program with `hmtx` advance = the real advance, maps an alias CID through `CIDToGIDMap` to it,
and draws the letter with that CID; `/W` equals the font program (PDF/A 6.2.11.5), the show stays at the same
absolute position, and no U+2060 or hidden copy exists. Measured: U+2060 = 0 in PDFium, PDFKit, MuPDF, poppler,
pdfminer and pdf.js on the guide/report/print, pixels SAME 17/17, veraPDF 3b/ua1 = 0. The old U+2060 + hidden
copy path was removed. Dead ends, all measured: a width-only alias (fails 6.2.11.5), a hidden blank filler
mapped to U+200B (Preview/pdf.js still read a space), the drawn glyph mapped to U+200B (Preview turns an in-line
U+200B into a space), the hidden copy before the drawn glyph (pixels moved).
veraPDF does NOT count every offender: one page of the old build alone gave 27 failures while the whole file gave
22 — use `fix_text_layer.drawn_width_mismatches()` for the count (60 → 5 → 0 pairs), veraPDF for the verdict.
Text in PDFium, MuPDF, poppler, pdf.js and Preview: identical to the previous build, 0 pixels changed.

Line order for stream-order readers: Skia paints one `BT..ET` per word and per space, the space in a Latin subset
font. MuPDF resets the text direction at every `BT` (each word reversed alone → words of the line come out
backwards) and pdf.js starts a new item at every `Tf` and marked-content boundary. The same script merges a line's
text objects, draws spaces with a blank glyph of the neighbouring word's font, drops redundant `Tf` and joins
`/ReversedChars` regions across spaces: MuPDF 16→80%, pdf.js 17→59% words in order; gate check `line-order`.
Still open: punctuation, Latin words and bold runs still cut the line for pdf.js/MuPDF; MuPDF reverses Arabic-Indic
numbers. Acrobat pastes «†» for the spaces of an Arabic run into rich-text targets: its RTF clipboard flavour
writes them as `\'A0` (MacArabic) under a MacRoman header; the plain-text flavour of the same copy is correct
(clipboard inspected). An Acrobat defect, not a property of the PDF — paste as plain text.

Vocalised text (tashkeel): mark glyphs are drawn above/below the letters inside the line's glyph sequence, so
readers cut the line at every mark and the basmala was uncopyable. The script (a) moves the DRAWN marks to a text
object of their own before the line (same positions → same pixels) and maps them to U+200B, (b) gives each letter
invisible 0.02 em copies of its marks on the baseline immediately left of it (stream order = reversed logical
order, x never jumps back), (c) splits a ligature inside a cluster («لله») into letter glyphs with different
outlines (two identical invisible glyphs with the same letter are dropped by PDFium as fake bold), (d) starts the
line with an invisible RLM (MuPDF starts each BT with no direction). Result: «بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ»
copies exactly in Preview, PDFium and MuPDF; gate check `vocalised`. poppler still fragments it; pdf.js puts a
space before a word-final mark. Tried and dropped: text rise (`Ts`) and composite glyphs carrying the offset.

Whole vocalised paragraphs (measured on Surah 93, GeezaPro, two paragraphs; regression test
`scripts/test_vocalised.py` on `tests/vocalised_raw.pdf`): words exact with their marks, in order — raw Chrome 0% in
every reader; fixed: Preview 100%, PDFium 100%, MuPDF 100%, pdf.js 25% (every letter and mark present, a space
before each word-final mark), poppler 93%. Three more rules were needed beyond the basmala:
(e) a lam-alef ligature whose marks are drawn in their own `Tj` (لَا لْآ لْأُ لًّا) is split into its letters, each
preceded by hidden copies of ITS marks; left as one `/ActualText` cluster it cut the line in Preview and PDFium;
(f) the marks that open a line end with one more invisible copy 0.1 em–0.8 × next-glyph-width above the line:
PDFium keeps consecutive objects on one line while they are vertically closer than a fraction of their widths and
then sorts that line by x, so the last drawn mark landed inside the line's first word («وَمَ ا»). Not mid-line: there
the extra object cuts the line for MuPDF, and moving the marks to the line start pulls the heading above into the
line in Preview (both measured);
(g) the hidden companion of a 3-letter ligature takes the inked glyph whose vertical extent is closest to the
ligature's: an arbitrary one (a mark glyph, say) made Preview put that letter on a line of its own.
PDFium needs `/ViewerPreferences /Direction /R2L` here (its text page takes an `rtl` flag from it): the same fixed
page WITHOUT the entry comes back with every line in visual order (measured: 0% vs 100%). build.py sets it; gate
check `rtl-direction`.
Clean paste (measured on the same fixture): the drawn marks used to be pasted as invisible U+2060 — a tail of them
after every line in Preview, 150 filler lines in PDFium. Two things together remove them: the drawn marks map to
U+200B (Preview drops a run of it; it kept U+2060, U+200C, U+200F, U+FEFF, U+00AD) and the block of drawn marks is
wrapped in `/Span <</ActualText <FEFF0009>>> BDC … EMC` — PDFium skips a marked-content block whose ActualText has
nothing printable, poppler and MuPDF replace the block by the one tab. Tab is the only value Preview ignores
completely (LF gave a blank line per line, CR/FF/NUL/U+FFFF were pasted). Result: Preview, PDFium paste the text
and nothing else; MuPDF inserts a tab where the wrapper's first character sits, which can be mid-line (30 lines in `report.pdf` v3.2.1 carry a mid-line tab); poppler rises 5→93% words exact (it no longer cuts the line
at each mark). Test: `clean-paste` in `scripts/test_vocalised.py`.

Latin phrase inside an Arabic line: it is a bidi isolate in the HTML but the PDF carries no isolate, so Preview moved
its bracket and the sentence period («Business Process(», «.Model and Notation)»). The script adds invisible
zero-width glyphs mapped to direction marks — LRM outside a bracket that belongs to the Latin run, RLM outside
sentence punctuation at the line edge — and Preview returns «(Business Process» / «Model and Notation).». PDFium
still swaps the words of a multi-word Latin phrase (it treats the space between them as RTL; neither marks nor
`/ActualText` over the phrase changed that — measured).

### Read-aloud limits in PDF (2026-12-29; PR #107 closed unmerged)

No-regression in copy/paste outranks read-aloud improvements inside the PDF. The two limits below remain open in PDF
by design; **anyone who needs read-aloud should be given the EPUB reading copy**. The owner listened to the EPUB
reading copy in ReadEra on Android and found it sound — this is **one person's test on one app, not a screen-reader
test** (screen readers: لم يُقس). ReadEra's underlying engine is unknown; do **not** assume or claim it is MuPDF.

#### Limit 1 — Diacritic wrappers (`MARKS_ACTUAL`) can cut lines in MuPDF

Because MuPDF inserts a tab at the position of the wrapper's first character (not always at line start), a wrapped
mark block can land mid-line and split the line in MuPDF (`report.pdf` v3.2.1: 30 lines with a mid-line tab). Every
alternative tested was rejected:

- **Anchor placement (`A`, PR #107 @ `22f484e`):** `A-anchor-pr.pdf` matches a fresh build from `22f484e`
  (`0` differing parsed content streams, MuPDF text, or MuPDF 300 dpi pixels); raised mid-line-tab lines in `report.pdf` from `30` to `49`,
  failed `copied-words` in CI run `51693210566` with `3` new MuPDF glued words in `report.pdf` (`p9 «كل + الدرس»`,
  `p10 «في + الحكم»`, `p12 «بمحرك + النص»`) and `4` in `report-print.pdf` (plus `p12 «صفحته + التفاعل»`), pushing
  script-boundary joins to `55 > 53`, and mimicked MuPDF's internal line-breaking rules (fragile across reader updates).
- **Wrapper moved to end of `BT..ET` (`B`):** reduced mid-line tabs (`report.pdf`: `30→1`, `report-print.pdf`: `31→1`,
  `guide-v3-ar.pdf`: `10→0`; `najd-gift.pdf`: `0→0`) and held veraPDF baselines on all four, **but worsened copy**:
  - `report.pdf` & `report-print.pdf` p8: PDFKit moves «نفسه.» from the end of the sentence to its start; `report.pdf`
    also fails `copied-words` with `2` new MuPDF glued words on p8 (`«أظهرت + الرسم»`, `«يجدا + النسخة»`)
    (`report-print.pdf` `B` `copied-words`: لم يُقس).
  - `guide-v3-ar.pdf` p14: PDFKit reverses `UserVoice #51965133` and `#51973031` ahead of their sentences (and drops
    the space before `)` on p3, p7, p17).
  - `najd-gift.pdf` p8: PDFKit reorders `3` items and PDFium places `RLM` (`U+200F`) before the final diacritic on
    `4` hemistichs (`0` mid-line tabs existed originally).
  - 300 dpi pixels on p10 of `report.pdf` and `report-print.pdf`: `8` changed values in MuPDF, `26` in PDFium,
    `17` in poppler (max `1/255`). `guide-v3-ar.pdf` and `najd-gift.pdf`: `0` in MuPDF, PDFium, and poppler.
- **Wrapper moved to start of `BT..ET` (`start`):** `0` pixel diffs at 300 dpi in MuPDF across all four (PDFium/poppler
  300 dpi pixels: لم يُقس), mid-line tabs `30→7` (`report.pdf`), `31→7` (`report-print.pdf`), `10→2` (`guide-v3-ar.pdf`),
  `0→0` (`najd-gift.pdf`), **but** PDFKit reorders/merges lines on `8` pages of `report.pdf` and `report-print.pdf`
  (`p3, p5, p6, p8, p9, p12, p13, p14`) and `5` pages of `guide-v3-ar.pdf`.
- **Own `BT..ET` at end of `/MCID` (`mcid`):** kept PDFKit regressions in all four (`report.pdf`/`report-print.pdf`:
  p1, p3; `guide-v3-ar.pdf`: p3, p7, p14, p17; `najd-gift.pdf`: p8 plus PDFium p8), and shifted 300 dpi pixels in MuPDF
  on `16/17` pages of `report.pdf` and `report-print.pdf`, `6` pages of `guide-v3-ar.pdf`, and p8 of `najd-gift.pdf`
  (up to `243/255`; PDFium/poppler pixels: لم يُقس; the pixel shift may come from the experiment script rather than the
  approach — cause لم يُقس).
- **Drawn marks removed from text (`CTL`, e.g. marks as vector paths):** veraPDF baselines held on all four, **but**
  `najd-gift.pdf` p8 worsened copy (`2` PDFKit reorderings; `4` hemistichs with `RLM` before the final diacritic in
  PDFium), and `report.pdf`/`report-print.pdf` changed `1` PDFKit line (p3) and failed `copied-words` with `5` and `6`
  new MuPDF glued words (`boundary 55 > 53`). `guide-v3-ar.pdf` improved `3` PDFKit pages and passed `copied-words`
  (`declared positions: 48 · reader defects: 2`).
- **Alternative wrapper semantics on `report.pdf` v3.2.1** (`0` differing pixels at 300 dpi in MuPDF and PDFium for all
  four; poppler 300 dpi pixels: لم يُقس):

| Variant | PDFium split words | poppler split words | New MuPDF glued words | p6 title in MuPDF | PDFKit | veraPDF |
|---|---|---|---|---|---|---|
| `ActualText=""` | `18` | `2` (as original) | `5` (`boundary 55 > 53`) | unbroken | p3 | لم يُقس |
| `ActualText=U+200B` | `18` | `36` (`moved 6`) | `2` (`boundary 55 > 53`) | split | unchanged | PASS (`3b:0`, `ua1:0`, `4f:6`) |
| `/Artifact BMC` | `19` | `52` (`moved 5`) | `2` (`boundary 55 > 53`) | split | p3 | FAIL PDF/UA-1 (`7.1-1`, `7.1-2`) |
| `ActualText=" "` | `34` | `2` (as original) | `0` (`boundary 53`) | split | unchanged | لم يُقس |

#### Limit 2 — Mixed lines (Arabic + Latin or numerals) in MuPDF

Lines mixing Arabic with Latin words or numerals come out with reordered segments in MuPDF — already present in
`report.pdf` v3.2.1 before `B` (for example the p6 box «لماذا «قبل» رقم صادم؟» around `Chrome` and `٥٩`). Likely cause:
Chrome draws the line left-to-right in visual order; exact MuPDF internals were not traced. Measured on a copy of `B`
(experiment scripts kept outside the repository):

| Attempt | Result |
|---|---|
| Repaint mixed lines in logical RTL order (p6 only, `5` lines) | MuPDF 300 dpi pixels: `0` diff (PDFium/poppler pixels: لم يُقس); PDFium & poppler p6 text unchanged (`0` diff lines); MuPDF p6 text changed (`21` diff lines); **rejected**: PDFKit split/reordered p6 lines (`41 → 55` lines). |
| Same rewrite on the whole file (`49` lines) | **Rejected**: PDFKit changed on `13/17` pages; unexplained p5 defect (`1029` differing bytes at 300 dpi in MuPDF; PDFium/poppler p5 text also changed). |
| Wrap the whole line in `/ActualText` (p6 only) | MuPDF 300 dpi pixels: `0` diff (PDFium/poppler pixels: لم يُقس); PDFKit unchanged (`41 → 41`); **rejected**: corrupted PDFium (`10` diff lines), poppler (`10` diff lines), and MuPDF (`11` diff lines) on p6. |

## Engine alternative — in-process, no browser

Chrome is the house default, not the only correct answer. A Rust→WASM engine (`formepdf`, MIT,
`pip install "formepdf[local]"`) shapes Arabic in-process and — measured on the same one-page HTML
— **keeps a text layer Chrome corrupts**: `pdftotext` reproduced «المملكة» and lam-alef «المؤهلات»
verbatim, where Chrome's output transposed letters inside the word. Same order of wall time and
peak memory on a single page (≈0.9 s, ≈250 MB for both); line up the memory advantage only for
LONG or concurrent renders, which was not measured.

Use it when the text layer is part of the contract (ATS, searchable report, TOC located by
string). Keep Chrome when visual/CSS fidelity is the whole contract. Never ship one document from
two engines — the pagination differs and the gate measures one of them.

Three traps before adoption: the Python API does **not** subset fonts (Reactive Resume subsets
with harfbuzz first), a fallback face can appear beside the declared family, and the extraction
carries bidi control characters (`U+202B/202C`, `U+202A`) that break byte-equal comparisons on a
correct document. Measurements, commands and the decision rule:
`references/in-process-pdf-engine.md`.

## Pitfalls

1. **(Hermes only) Raw terminal + Chrome path → false-positive guard crash.** See "Agent notes".
2. **fpdf2 cannot shape Arabic.** Letters render disconnected — do not attempt
   RTL reports with fpdf2. Use Chrome HTML→PDF (or WeasyPrint after the fix).
3. **WeasyPrint on macOS needs `DYLD_LIBRARY_PATH=/opt/homebrew/lib`** set per
   invocation, and prefers a `uv` venv over the framework Python.
4. **Keep the HTML `dir="rtl"`** on both `<html>` and the layout — CSS
   `text-align` alone is not enough for proper RTL column/bullet layout.
5. **Page counter font**: set the `@bottom-center` content font-family to an
   Arabic-capable font or numerals may fall back oddly.
6. **Flex rows reverse under `dir="rtl"`.** A nav strip built with
   `display:flex` inside the RTL document lays items right-to-left and
   physically reverses the row, so left-to-right link rects land on the wrong
   icons. Set `direction: ltr` on the strip, and verify with an ink-density
   scan of each button slot in a rendered page.
7. **Assume no interactive layer until proven.** Bookmarks and nav buttons
   come only from the PyMuPDF post-pass; after building, read them back with
   `get_toc()` / `get_links()` and check every button's target — aliasing two
   buttons to one destination passes every code review and fails on first
   click. Recipe: `references/interactive-pdf-layer.md`.
8. **Tashkeel + webfonts don't mix in the print engine.** See the section
   above: strip marks from prose; produce vocalized text with system fonts
   from a sourced string (`api.alquran.cloud`), never hand-typed.
9. **Chrome's Arabic text layer is VISUAL-ORDER and unshaped — never locate
   content by searching for an Arabic string.** `page.search_for("<heading>")`
   either misses or matches the wrong page, because the extracted glyphs come
   out in visual order with the marks detached, so a generated table of
   contents picks up wrong page numbers. Locate headings by LAYOUT instead:
   collect the text spans with `size >= ~15pt` per page in order, and identify
   each heading by an ORDER-INDEPENDENT character multiset (letters only —
   strip diacritics, spaces and digits — with intersection/min-length ≥ ~0.8).
   Then close the loop with the gate above: compare the printed numbers with the
   measured outline, feed the measured pages back, and rebuild — bounded to
   about three passes, since replacing a placeholder number with a real one does
   not change the layout, so it converges. A page whose headings are located
   from the wrong source produces a TOC that is confidently and uniformly off by
   one, which no code review catches and a reader sees immediately.

   **Simpler and deterministic — do not locate headings at all: stamp an
   invisible LATIN anchor into each one at authoring time.** A heading written as
   `<h2><span style="font-size:1pt;color:#ffffff">SECMARK3</span>النص العربي</h2>`
   is findable with a plain `page.search_for("SECMARK3")` — Latin text survives
   the text layer intact, so no multiset matching, no tolerance tuning, and the
   mapping is exact rather than inferred. Generate the anchors with a regex pass
   over the built HTML (`re.sub(r'<h2>(.*?)</h2>', …)`) so they cannot be
   forgotten, keep the section titles in the build script in the same order, and
   **assert the anchor count equals the title count** before writing the TOC — a
   missing anchor must fail the build, not silently shorten the outline. Use this
   for the printed-TOC/outline lock; keep the multiset method for a document you
   did not author.
10. **Publish generated PDFs atomically, and make the cover fit the PRINTABLE box.**
   Build into a sibling `<name>.partial.pdf` in the SAME directory (same
   filesystem ⇒ atomic `os.replace`) and swap the target only after every gate
   passes, so a failed or stale run leaves a previously delivered file untouched.
   Separately, size the cover/art block against `page height − top margin −
   bottom margin` exactly: a canvas a few millimetres taller silently overflows
   onto a second page, and the blank-page check above is what catches it.
11. **Arrows and symbol glyphs fall back to a system font — draw them, do not
   type them.** Google-Fonts woff2 subsets cover only part of the arrows block
   (`U+2191`, `U+2193` are in the Latin range; `U+2190` / `U+2192` are NOT), so
   a typed `←` embeds `ArialMT` alongside the intended family and breaks the
   one-family rule. Emit an inline SVG (`<svg class="arw" viewBox="0 0 20 10">`
   with a path) — deterministic, colours with the palette, and no glyph
   coverage question. Same rule for any symbol the subset omits.

12. **A lone Arabic-only system family silently routes Latin runs AND the page-counter footer to the default Serif face.**
   Declaring `font-family: 'GeezaPro'` (or any Arabic-only face) alone makes Chrome pick `Times-Roman`/`Times-Bold`
   for digits and Latin — visibly in the body and in `@page`/`@bottom-center` counters — with no warning and no tofu.
   `pdffonts` then shows `ArialMT`/`Times-Roman` beside the intended family (measured 2026-10-11: 4 of 5 pages,
   footer-only trigger isolated by ablation). **Declare an explicit Arabic+Latin PAIR everywhere, including inside
   `@page` margin boxes** (`font-family: 'GeezaPro','Helvetica Neue'`); a `@page` rule carrying only the Arabic face
   is enough to re-introduce the fallback. Verify with `pdffonts` and require the family list to contain nothing else.
   Two traps when diagnosing this: (a) a control page built with the SAME single Arabic family also falls back, so
   "it appears in my minimal test too" proves nothing — the control must declare the paired stack to be meaningful;
   (b) symbol characters are their own trap — measured fallbacks: `⇒` U+21D2 → HiraginoSans, `⟷` U+27F7 → AppleSymbols,
   `←`/`→` → Arial, while `≤ ≥ ≈ ± ° × · — – « » ؛ ،` are safe. Test symbols ONE AT A TIME, and replace a falling-back
   symbol with an Arabic word rather than chasing a font that has it.
   (c) **Every stack needs an Arabic face Chrome actually RESOLVES — a listed name is not proof.** Measured
   2026-11-13: footer stack `"SF Arabic","Helvetica Neue"` resolved no Arabic face, so the system chose the
   fallback, and the choice VARIED WITH PAGE CONTENT — `GeezaPro` when the body was Latin, `ArialMT` for the
   footer word «الصفحة» when the body was Arabic (reproduced twice, located with `get_text("rawdict")`). A clean
   control page therefore proves nothing; test the real page. Fix: `"GeezaPro","Helvetica Neue"` in the `@page`
   box and the body → only `GeezaPro` + `HelveticaNeue` embedded. Deterministic across machines: embed the woff2.

13. **A line-oriented markdown→HTML filter leaves `**` literal when a bold pair spans a line break.**
   Markdown wraps long prose, so `**وإعادةُ الحكم` and its closing `…**` often sit on two lines; a converter
   that runs its inline regexes per line never pairs them and the markers print verbatim (measured: 4 leaks in
   a 12-page report, all inside wrapped list items, while page-count, font, RTL and blank-page checks passed
   green). **Join continuation lines into their paragraph/list item FIRST, then apply inline markup** — and
   keep a gate that counts literal markers (`**`, `##`) in the EXTRACTED text; that one-line check is what
   catches the class, since structure gates cannot see legibility.

14. **Inline SVG carries its own font choices into the PDF and breaks the one-family gate.**
   An `<img src="data:image/svg+xml">` or an inline `<svg>` whose text styles name
   `GeezaPro`/`Tahoma` embeds those faces in the PDF; a gate that allows only the house
   family then fails with `unexpected ['GeezaPro', 'Tahoma-Bold', …]`. First try the
   house stack in the SVG and re-run the font check. If the SVG is generated (archify
   and similar), the robust route is: render the SVG to PDF with Chrome, reopen it with
   PyMuPDF and `page.get_svg_image(text_as_path=True)`, then embed that font-free SVG
   as an `<img>` data URI. Text becomes paths (not selectable, expected for a diagram),
   the page stays vector, and the gate sees no foreign font. Measured on a production
   report: the same figure went from a font-gate failure to a clean build with a
   smaller PDF.

## Tag tree and mixed-direction lines — binding rules

Sources: PDF Association, *Tagged PDF Best Practice Guide: Syntax* v1.0.1 (2023), §3.2.1 (semantic
appropriateness: the list marker goes in `<Lbl>`, not `<LBody>`; a `<TH>` needs `Scope`), §4.2.1.2 (`<P>`
must not enclose several paragraphs), §4.2.2.3 (a sidebar title may be `<P>`; we use `<H2>` to match our
guide), §4.2.4.1 (`<L> > <LI> > <Lbl> + <LBody>`), §4.2.5.2 (the list marker in `<Lbl>`, the item's
content — inline or complex — in `<LBody>`), §5.2.1 (`ListNumbering`).

1. **Never declare an order exception before comparing the printed page with the source.** A declared
   "reader limit" hid the page-17 footer line: the Latin names were re-ordered in our own tags, not by
   the reader. Compare the printed page with the source first; an exception needs a written reviewer
   decision plus the page image and the source side by side.
2. **Latin names in a row separated by a neutral symbol (arrow, image):** isolate each name in
   `<bdi dir="ltr">`, and write `&rlm;` **inside** the `<bdi>` at the start of every name followed by a
   symbol. Isolation alone fixes the display and PDFium, but Preview copies the names reversed. A mark
   outside the `<bdi>` produces an empty span.
3. **Every order fix is measured in Preview on macOS too — never in PDFium alone.** PDFKit and PDFium
   disagree on a mixed-direction line; a fix only PDFium reads right is half a fix.
4. **One paragraph per independent block.** Do not wrap chips, badges or separate labels in one `P`:
   three chips are `role="list"` with three `role="listitem"`; two metadata lines are two `P`s.
5. **The number and its explanation are one list item.** A `.big` number and its `.cap` caption are one
   `LI` (one card = one item) — never two paragraphs.
6. **The step number is `Lbl` and its text is `LBody`.** Chrome emits `/Lbl` and `/LBody` only for
   native list markers, not from ARIA (Chromium 389991132). Declare the label in the source
   (`data-list-label` on the number span) and build `/Lbl` + `/LBody` in `postprocess.py`
   (`feature_structure_semantics`, `structure_repair.py`) with `ListNumbering /Decimal` on the `/L`; do not leave a labelled
   `role="listitem"` as a `/LI` with no `Lbl`. Gate: `screen_reader.py` compares every block role
   (`P`, `LI`, `Lbl`, `LBody`, `H1`–`H6`, `TH`, `TD`), refuses a `/P` that merges source blocks and a
   list item split across blocks, and reports mark positions (`٪`, `«»`) as a declared measurement. A
   declared label that gets no `/Lbl` stops the build by name.
7. **A tag change can change what readers copy, because the text-layer passes read the structure tree.**
   Making a number and its text one item moved the line-end space into the number's text object, and the
   number was then drawn last: two readers copied it inside its own sentence while every tag was right.
   After every tag change, compare the copy of every page in every required reader (and `pdftotext -raw`)
   with the previous build. Gate: `label-position` (list numbers only — the full comparison is still yours).

## Words a reader copies — spaces, lines and drawings (measured 2026-12-23)

The file can carry every space (ISO 32000-1 §14.8.2.5) and still paste two words together: PDFium skips a text
object of no width (a blank space glyph) and guesses spaces and lines from the glyphs around them. These are
project rules measured against `cpdf_textpage.cpp`, not the standard; we avoid the reader's limit, we do not fix a
violation.

1. **Gate the words, not the letters.** Compare each page's words with each reader's, both directions. A check
   that joins a reader's pieces with a space hides exactly this defect. PDFium: zero glued, zero split, no words
   lost while others appear (a join and a cut can hand each other's words), and the same word count; every other
   reader's remaining position listed by name, a fixed one removed. A word's letters in another order are excused
   only when the word is not purely Arabic (judged by its letters: harakat, digits and brackets aside): `js.pdf` is a reader reordering a run, «عمل» for «علم»
   is another word. The only PDFium finding that may be declared is a `recombined` that is the reader's own defect,
   in `reader_defect`, with its page, its words and the link of its bug report; it is warned on every run.
   The source is not above suspicion: two Arabic words touching at an inline element's edge (`</b>مقابل`) are a
   space left out, so the truth splits them there — a faithful copy of a typo must fail. What Arabic writes onto one
   word stays joined: a proclitic chain (`وبالتالي`, `ولذلك`), an ending (`مكتبة`, `مهندسون`, `أخبرني`), a single
   letter either side, a tatweel — but a pronoun after a definite noun (`الصحيح|كما`) is a word, because Arabic does
   not attach one there.
2. **A space is read only if the gap beats the wider neighbour's advance ÷ 2, 4, 5 or 6** (below 400, 700, 800,
   above). A merged ligature of 1426 units asks for 237.7 while the space is 236. Narrow that glyph's ADVANCE
   (a copied glyph, so `/W` equals `hmtx`), never below where its hidden letters start.
3. **A raised mark can cut a line in two** (more than half the wider advance above the rightmost glyph): a list
   number then pastes inside its sentence and a word loses its last letter. Widen the advance of the line's
   rightmost letter or digit only. Do not move the marks: it changes pixels and other readers.
4. **Never move ink to fix copy.** Only advances change; a show with no `Td` of its own gets one so it stays put.
5. **A space alone between an element and `<svg>` is not tagged by Chrome.** Write `&nbsp;` (a `margin` removes
   the space from the text). Inside a sentence, a drawing is `aria-hidden="true"`: `role="img"` reorders the
   sentence in Preview and pastes `U+FFFC`.
6. **In a content-stream regex a NAME is not an operator:** `\bTD\b` matches the tag in `/TD <<…>> BDC`.
7. **Text read from the structure tree is in drawing order** (a mark can precede its letter): compare characters,
   not words.
8. **An invisible direction mark stands AT the glyph it guards**, never at the line origin beside it: PDFium
   orders a line by x and copied an RLM between a letter and its mark, which stops the build on a line that ends
   in a marked word.
9. **A Latin name followed by a number or a symbol, inside an Arabic line, is copied from PDFium in the wrong
   order** (`Ace 1.4.6` → `1.4.6 Ace`, `PDF/UA` → `UA/PDF`, `pdf.js` → `js.pdf`). It breaks UAX #9 (W7, N1):
   `CFX_BidiString` cuts the line into runs and reverses the whole list — on every line of a `/Direction /R2L`
   document. No spelling in the source is known to fix
   it — no-break spaces, LRM, a word joiner, no space, a hyphen and a slash all reverse too. The fix belongs to
   PDFium ([issue 593531962](https://issues.chromium.org/issues/593531962)); do not spend a round on the source.
   A word gate that ignores order names only the places where the Arabic prefix moves from one word to another
   (`وAce 1.4.6` → `و1.4.6 Ace`); a one-word name passes even with the prefix on it (`وPDF/UA`, `وpdf.js`).

## Reflow-reader order — what @Voice reads (قارئات إعادة التدفق)

**Rule:** a reflow reader does not read the tag tree. It follows **draw order**, infers headings from **font
size**, and merges vertically close lines into one paragraph. Tag-only gates (Acrobat, screen-reader structure
checks) can be green while @Voice hears a caption before its image, a 12 pt card heading as body text, a
display number inside its sentence, or two verse hemistichs as one line.

**Binding rules (all four):**
1. **Draw order = reading order for every block.** A caption is painted **after** its image; a word overlaid on
   an image is painted **after** the image; the caption comes after both. Never let the caption paint first.
2. **A heading is clearly larger than its text and sits on its own line.** A Latin line belonging to a heading
   gets its own line below it, at a size that fits the card without wrapping.
3. **Every verse hemistich is its own line with a separator that does not merge** — no close baseline grid.
4. **Text over an image never precedes the image**; paint image → overlay text → caption.

**Sources:** ISO 32000-1 §14.8.2.3.3 (`/ReversedChars` — a marked-content tag for glyphs painted in reverse
order; it does not oblige a reader to reorder); PDF Association, *Tagged PDF Best Practice Guide: Syntax*
v1.0.1 (2023), **Caption** — “a brief portion of text describing a table or figure”, placed first or last
inside the parent; the guide defines semantic order in the tree and does not claim every reader honours it;
@Voice Aloud Reader (`com.hyperionics.avar` 41.6.3, https://hyperionics.com/), whose APK carries xpdf 4.x
(`libHyperionics_pdf.so`) and PDFBox (`com.tom_roush.pdfbox`); measured 2026-12-17 — its “HTML with images”
converter reads draw order and merges close blocks, independent of tags.

**Gate:** `scripts/reflow_gate.py` extracts blocks in **draw order with font size** with two engines —
**PDFium** (`pypdfium2` through `scripts/reading_pdf.py`) and **pdf.js** (`scripts/pdfjs_reflow.mjs`,
`pdfjs-dist 6.5.438`) — and checks `figure-caption-order`, `caption-text`, `display-number-separation`,
`verse-line-separation`, `back-cover-title-separation`, `heading-size-floor`. A finding may be waived only
by a written `REFLOW_WAIVERS` entry in the document spec (the gate prints WAIVED and still exits 0 only when
no unwaived finding remains). Planted-defect tests: `scripts/test_reflow_gate.py` (wired in CI). Details and
the @Voice measurements on Najd pp.8/10/11/12/16 are in `references/reflow-reader-order.md`.

## Agent notes — the only agent-specific part of this skill

Everything above applies to every agent. This file lives in ONE place — the `pdf-gold-standard` repo,
`skill/arabic-rtl-pdf/` — and each agent reads that copy; change it there first (PR → CI gate + selftest → merge).

- **Hermes:** loaded via `skills.external_dirs` in `~/.hermes/config.yaml`. Run Chrome with `execute_code` +
  `subprocess.run`, not the raw `terminal` tool: its lifecycle guard false-positives on the Chrome binary path
  ("embedded null byte" from `pathlib.resolve`). Deliver with `MEDIA:/absolute/path.pdf` in the response.
- **Claude:** the account copy holds this SKILL.md only. The `references/` files and the reference implementation
  (`build.py`, `nav_spec.py`, `scripts/verify_pdf.py`, `scripts/gate_selftest.py`) are in the repo — when linked to
  the owner's computer: `~/Projects/pdf-gold-standard/`; otherwise clone
  `github.com/jahfaliabdulrahman-dev/pdf-gold-standard`. Deliver the PDF as a file to the user.
