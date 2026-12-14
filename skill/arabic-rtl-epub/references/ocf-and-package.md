# OCF Container and Package Document (EPUB 3.3)

Sources: EPUB 3.3 §3.9, §4.2–§4.3, §5.3–§5.7, §C.2, §D.1.5, §D.6.1; EPUBCheck 5.4.0 `MessageBundle.properties` (message IDs).

## 1. OCF abstract container (EPUB 3.3 §4.2)

- One root directory holds every container resource; `META-INF/` is a direct child of the root and stores the special files (§4.2.1–4.2.2).
- `META-INF/container.xml` is REQUIRED (§4.2.1). Its root `container@version` MUST be `1.0`; it contains exactly one `rootfiles` with one or more `rootfile` elements; each `rootfile` has `full-path` (path-relative-scheme-less URL string, relative to the root directory) and `media-type` MUST be `application/oebps-package+xml` (§4.2.6.3.1).
- `mimetype` and every file under `META-INF/` are NOT publication resources: MUST NOT be listed in the manifest, and MUST NOT be referenced from the publication (§4.2.2).
- The file name `mimetype` at the root is reserved for OCF ZIP containers (§4.2.2).

Minimal `META-INF/container.xml` used by the house layout:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
```

### File paths and file names (§4.2.3)

- File name ≤ 255 bytes; file path ≤ 65535 bytes.
- Forbidden in file names: `/` `"` `*` `:` `<` `>` `?`, and `.` as the last character; the spec carries a longer restricted list.
- Names SHOULD NOT contain SPACE (U+0020); names in one directory MUST be unique after Unicode canonical normalization and full case folding.
- The spec allows UTF-8 names and warns older ZIP toolchains may support only US-ASCII; the house rule is ASCII-only `[A-Za-z0-9._/-]`. EPUBCheck emits `PKG-012` (non-ASCII file name) and `PKG-010` (spaces).

## 2. OCF ZIP container (§4.3) — fixed invariants

| # | Invariant | Normative location | EPUBCheck id |
| :-- | :-- | :-- | :-- |
| 1 | `mimetype` is the FIRST entry in the ZIP archive | §4.3.3 | `PKG-006` |
| 2 | `mimetype` is stored uncompressed (`ZIP_STORED`, method 0); only stored (0) or Deflate (8) entries are allowed in the container | §4.3.2, §4.3.3 | — |
| 3 | `mimetype` content is exactly `application/epub+zip` in US-ASCII (20 bytes), with no leading/trailing padding, whitespace or newline, and no U+FEFF BOM | §4.3.3 | `PKG-007` |
| 4 | No extra field in the `mimetype` ZIP header | §4.3.3 | `PKG-005` |
| 5 | ZIP entries MUST NOT use ZIP encryption; no multi-disk; entry names encoded UTF-8; `version needed to extract` field must be 10, 20 or 45; compression method field 0 or 8 | §4.3.2 | — |

Stdlib verification (use `execute_code` or `terminal` with `python3 -c`):

```python
import zipfile
z = zipfile.ZipFile(path)
infos = z.infolist()
assert infos[0].filename == "mimetype"
assert infos[0].compress_type == zipfile.ZIP_STORED
assert z.read("mimetype") == b"application/epub+zip"
assert all(i.filename.isascii() for i in infos)
assert all(i.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in infos)
```

## 3. Package document (§5)

### Root `package` (§5.4)

- Attributes: `version` (REQUIRED, MUST be `"3.0"` for EPUB 3), `unique-identifier` (REQUIRED), and optional `dir`, `id`, `prefix`, `xml:lang`.
- Children in order: `metadata` [exactly 1], `manifest` [exactly 1], `spine` [exactly 1], optional legacy `guide`, deprecated `bindings`, `collection` [0 or more].

### Metadata (§5.5)

- REQUIRED minimum: `dc:title`, `dc:identifier`, `dc:language` (1+ each) plus exactly one `dcterms:modified` property (§5.5.1, §5.5.5).
- `dcterms:modified` value is an ISO 8601 date-time, e.g. `2026-01-01T00:00:00Z` (§5.5.5).
- `dc:language` value MUST be a well-formed BCP 47 language tag (`ar`); each `xml:lang` attribute MUST be well-formed BCP 47 too (§5.3.7, §5.5.3.1.3).
- The `property` attribute's default vocabulary is the Meta Properties Vocabulary; `property="dcterms:modified"` uses the reserved `dcterms:` prefix without declaring it (§5.5.2, §D.1.5).
- `refines` takes a path-relative-scheme-less URL string optionally plus `#id`; refinement chains MUST NOT be circular or self-referential (§5.3.6).

### Manifest and spine (§5.6–§5.7)

- Exactly one manifest `item` MUST carry `properties="nav"` (§5.6.2.1).
- `properties` MUST be set for `mathml`, `remote-resources`, `scripted`, `svg`, `switch` when the resource matches the definition (§5.6.2.1).
- `cover-image` on the manifest `item` identifies the cover image; optional but recommended; cardinality zero or one (§5.6.2.1, §D.6.1).
- WOFF2 fonts are declared with `media-type="font/woff2"` (§3.5 core media types table).
- `spine` `page-progression-direction` accepts `ltr`, `rtl`, `default`; set `rtl` for Arabic (§5.7.1).
- All EPUB/foreign content documents hyperlinked from spine resources, and from the EPUB navigation document, MUST be listed in the spine (§5.7.1).

## 4. Vocabularies and prefixes (§C.2, §D.1.5)

- Package document reserved prefixes usable without declaration: `a11y` (`http://www.idpf.org/epub/vocab/package/a11y/#`), `dcterms` (`http://purl.org/dc/terms/`), `marc`, `media`, `onix`, `rendition`, `schema` (`http://schema.org/`), `xsd` (§D.1.5).
- "EPUB creators SHOULD NOT override reserved prefixes in the `prefix` attribute" (§D.1.5). Never declare `prefix="a11y: ... dcterms: ... schema: ..."` again — use them bare; declare only custom prefixes.
- `epub:type`'s default vocabulary is the EPUB 3 Structural Semantics Vocabulary; its reserved prefixes are `msv` and `prism` (§C.2, §D.1.5).
- `epub:type` MAY be used in XHTML content documents; MUST NOT appear on `head` or metadata content (§6.1.3.1).
- `epub:type` does NOT map to accessibility APIs: "Only ARIA roles influence how assistive technologies understand such elements" (§C.2). Use `epub:type` for reading-system hooks AND `role` for assistive technologies.
- Unprefixed values outside the SSV are permitted (prefix preferred for custom semantics) per §C.2 — but the last page/back cover uses the defined SSV 1.1 term `backmatter`, never `backcover` (not an SSV 1.1 term; EPUBCheck `USAGE(OPF-088)`); see `xhtml-and-semantics.md`.

## 5. XML conformance (§3.9)

- Any XML-based media-type resource MUST be a conformant XML 1.0 document.
- MUST NOT contain external entity declarations; MUST NOT use XInclude; DOCTYPE is allowed only with an external identifier appropriate to the media type (or omitted).
- MUST be encoded UTF-8 or UTF-16 (UTF-8 recommended).
- Consequence: undefined HTML named entities and bare boolean attributes are XML parse errors; EPUBCheck reports them as `RSC-005`.

## 6. Wrong → right (fast audit)

| Wrong | Right |
| :-- | :-- |
| `zipfile.ZipFile(w)` writes a `.css` before `mimetype` | write `mimetype` first with `zipfile.ZipInfo("mimetype")` and `ZIP_STORED` |
| `mimetype` written as `"application/epub+zip\n"` (21 bytes) | exact 20 bytes, no newline, no BOM |
| resources named `الفصل-١.xhtml` | ASCII `ch01.xhtml` (avoid `PKG-012`) |
| `prefix="schema: http://schema.org/"` | drop the redeclaration; `schema:` is reserved |
| `spine` without direction | `<spine page-progression-direction="rtl">` |
| second `properties="nav"` item | exactly one nav item |
