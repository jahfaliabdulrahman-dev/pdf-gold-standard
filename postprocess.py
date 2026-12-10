#!/usr/bin/env python3
"""Stage-5 post-processing: metadata and structure that must not change the drawing.

Applied AFTER fix_text_layer (which rewrites content) and BEFORE the gate. The feature list and its
order live in features.toml, not in this file: build.py knows nothing about features, and the gate
verifies the file against the same declaration.

Why a separate stage: PageLabels, named destinations, XMP, the output intent and attachments are
catalog-level objects. Adding them cannot move a glyph, so the 300-dpi pixel proof still holds; doing
them inside build.py's PyMuPDF pass would mix drawing and metadata in one place.
"""
import hashlib
import json
import os
import tomllib
from collections import Counter, defaultdict

import pikepdf

PROJ = os.path.dirname(os.path.abspath(__file__))


def _srgb_icc() -> bytes:
    """A full sRGB ICC profile. The system profile is 3.1 KB; Pillow's littlecms fallback is a
    588-byte minimal profile, which a print check must not accept as an output intent."""
    system = "/System/Library/ColorSync/Profiles/sRGB Profile.icc"
    if os.path.exists(system):
        data = open(system, "rb").read()
        if len(data) > 1024:
            return data
    from PIL import ImageCms
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def feature_page_labels(pdf, spec, ctx=None) -> None:
    """Printed numbering lives in the design; /PageLabels governs what the READER shows.

    Unstyled rules (style=None) write `/P` as a prefix-only label; styled rules (`D`/`r`/`R`/`a`/`A`)
    write `/S` and optional integer `/St` without writing `/P` from an integer start value.
    """
    import spec_loader
    NS = spec_loader.load()
    nums = pikepdf.Array()
    for start, style, value in NS.PAGE_LABELS:
        d = pikepdf.Dictionary()
        if not style and isinstance(value, str) and value:
            d["/P"] = pikepdf.String(value)
        if style:
            d["/S"] = pikepdf.Name("/" + style)
            if isinstance(value, int):
                d["/St"] = value
        nums.append(start)
        nums.append(d)
    pdf.Root.PageLabels = pikepdf.Dictionary(Nums=nums)


def feature_named_destinations(pdf, spec, ctx=None) -> None:
    """A name -> page map, so a target is an identity, not an index that shifts when a page is added."""
    import spec_loader
    NS = spec_loader.load()
    names = pikepdf.Array()
    for name, page in NS.DEST_NAMES:
        names.append(pikepdf.String(name))
        names.append(pikepdf.Dictionary(D=pikepdf.Array([pdf.pages[page].obj, pikepdf.Name.Fit])))
    pdf.Root.Names = pikepdf.Dictionary(Dests=pikepdf.Dictionary(Names=names))


from pdfops import PAINT_OPS, TEXT_OPS, MARK_CIDS_KEY, model_boundary, text_shows, outside_bands  # noqa: E402  (one definition, shared with the gate)


def _wrap_untagged(instructions, bands=None, page_no=0):
    """Wrap untagged painting runs in an artifact; return (new list, blocks added).

    Text inside a run is judged before it is wrapped (B1): a show outside every declared band is body text
    Chrome failed to tag, and wrapping it as /Pagination would hide it from a screen reader while the file
    still passes veraPDF — it stops the build by name instead. A run that carries text becomes a TYPED
    /Pagination artifact; a run of pure painting (backgrounds, rules, icons) stays a bare /Artifact BMC.

    Only painting operators enter the block. Every container operator — BMC/BDC/EMC, q/Q, BT/ET, colour
    and text state — closes the block first, so an artifact can never hold a tagged sequence (7.1-2) and
    can never straddle a state container.
    """
    # untagged shows that sit OUTSIDE every marked-content block — the only ones this function wraps
    shows = [s for s in text_shows(instructions) if s[0] is None and s[4] == 0]
    pending = iter(shows)
    out, buf, buf_text, added = [], [], False, 0

    def flush():
        nonlocal buf, buf_text, added
        if not buf:
            return
        wrapper = ([pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination"))]
                   if buf_text else [pikepdf.Name("/Artifact")])
        out.append(pikepdf.ContentStreamInstruction(wrapper, pikepdf.Operator("BDC" if buf_text else "BMC")))
        out.extend(buf)
        out.append(pikepdf.ContentStreamInstruction([], pikepdf.Operator("EMC")))
        added += 1
        buf, buf_text = [], False

    mc = 0                       # marked-content depth: only painting OUTSIDE every block is wrapped
    for ins in instructions:
        op = str(ins.operator)
        if op in ("BMC", "BDC"):
            flush()
            out.append(ins)
            mc += 1
        elif op == "EMC":
            flush()
            out.append(ins)
            mc = max(0, mc - 1)
        elif op in ("q", "Q", "BT", "ET"):
            flush()
            out.append(ins)
        elif op in PAINT_OPS and mc == 0:
            if op in TEXT_OPS:
                _kind, _x, y, _size, _depth = next(pending)
                # bands is None inside a Form XObject: its coordinates are the form's, and the page-level
                # check follows Do to judge them in page space.
                # both ends of the drawn glyph: a 300 pt line with its origin in the band still reaches out
                if bands is not None and not any(lo <= y <= hi and lo <= y + _size <= hi for lo, hi in bands):
                    raise ValueError(f"page {page_no}: untagged text at y={y:.0f} (top {y + _size:.0f}) is outside "
                                     f"the declared furniture band {list(bands)} — marking it /Pagination would "
                                     "hide it from a screen reader")
                buf_text = True
            buf.append(ins)
        elif mc > 0:
            out.append(ins)       # inside a tag: not ours to wrap
        else:
            flush()
            out.append(ins)
    flush()
    return out, added


def _tag_orphan_runs(pdf, page, instructions, bands=(), page_no=0):
    """Mark every top-level marked-content run Chrome left unlinked as page furniture — inside the band only.

    Chrome wraps reversed RTL text in a bare `BMC /ReversedChars … EMC` with no MCID. At depth 0 those runs
    are the running head/footer, which a screen reader should skip: they become /Artifact /Pagination. The
    text stays where it is; only its ownership changes.

    A run outside the band the spec declares is NOT furniture — it is body text Chrome failed to tag, and
    marking it /Pagination would hide it from a screen reader while the file still passes veraPDF. It stops
    the build by name instead.
    """
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/ParentTree" not in st:
        return instructions
    sp = page.obj.get("/StructParents")
    if sp is None:
        return instructions
    nums = st.ParentTree.get("/Nums")
    table = {}
    if nums is not None:
        for i in range(0, len(nums) - 1, 2):
            table[int(nums[i])] = nums[i + 1]
    arr = table.get(int(sp))
    if arr is None:
        return instructions
    document = st.get("/K")
    if isinstance(document, pikepdf.Array):
        document = document[0] if len(document) else None
    if document is None:
        return instructions

    out, depth, added = [], 0, 0
    for ins in instructions:
        op = str(ins.operator)
        if op in ("BMC", "BDC"):
            if depth == 0 and op == "BMC" and str(ins.operands[0]) != "/Artifact":
                # Outside every marked-content block sits page furniture: the printed once-per-page head,
                # footer and number. Chrome leaves them untagged, and turning them into /P paragraphs made
                # a screen reader read the running head twelve times AFTER the last section. They are what
                # they are — pagination artifacts, not reading order.
                out.append(pikepdf.ContentStreamInstruction(
                    [pikepdf.Name("/Artifact"), pikepdf.Dictionary(Type=pikepdf.Name("/Pagination"))],
                    pikepdf.Operator("BDC")))
                depth += 1
                added += 1
                continue
            depth += 1
            out.append(ins)
        elif op == "EMC":
            depth = max(0, depth - 1)
            out.append(ins)
        else:
            out.append(ins)

    # A run outside every marked-content block is page furniture ONLY if it sits in a declared band. Wrapping
    # body text as /Pagination hides it from a screen reader while the file still passes veraPDF, so a run
    # outside the band stops the build by name instead of being swept along.
    stray = outside_bands(out, bands)
    if stray:
        raise ValueError(f"page {page_no}: untagged text at y={stray[0][1]:.0f} is outside the declared furniture "
                         f"band {list(bands)} — marking it /Pagination would hide it from a screen reader")
    return out


def _unparse_hex_text(instructions) -> bytes:
    """Serialize content stream instructions, preserving hex strings on Tj/TJ when CIDs resemble ASCII."""
    chunks, batch = [], []

    def flush() -> None:
        if batch:
            chunks.append(pikepdf.unparse_content_stream(batch))
            batch.clear()

    for ins in instructions:
        op = str(ins.operator)
        if (op == "Tj" and len(ins.operands) == 1 and isinstance(ins.operands[0], pikepdf.String)) or (
            op == "TJ" and len(ins.operands) == 1 and isinstance(ins.operands[0], pikepdf.Array)
        ):
            if b"(" in pikepdf.unparse_content_stream([ins]):
                flush()
                if op == "Tj":
                    chunks.append(f"<{bytes(ins.operands[0]).hex()}> Tj".encode())
                else:
                    parts = [
                        f"<{bytes(x).hex()}>".encode()
                        if isinstance(x, pikepdf.String)
                        else pikepdf.unparse_content_stream([([x], pikepdf.Operator("x"))])[:-2]
                        for x in ins.operands[0]
                    ]
                    chunks.append(b"[ " + b" ".join(parts) + b" ] TJ")
                continue
        batch.append(ins)
    flush()
    return b"\n".join(chunks)


def feature_pdfua(pdf, spec=None) -> None:
    """Mark every untagged painting run as an Artifact, so the file reaches PDF/UA's 7.1 rule.

    Chrome tags the text it draws (BDC … EMC with an /MCID) but leaves backgrounds, rules, icons and the
    cover wall untagged; veraPDF reports each as «Content is neither marked as Artifact nor tagged as real
    content» (256 on Najd, 612 on the report). The fix is a container, not a redraw.

    Chrome also splits a page into Form XObjects, so the same treatment has to reach inside a form — but
    only when the form is invoked OUTSIDE any tagged sequence. A form invoked inside a BDC holds real
    content; marking its interior as an artifact there would violate 7.1-1. The usage map below decides,
    and a form used in both contexts is left alone (and reported) rather than guessed at.
    """
    import spec_loader
    # `spec` is the feature's entry from features.toml, not the document spec: only a module that carries
    # the document's own constants may override the loaded spec.
    import types
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    if not getattr(NS, "PDFUA", False):
        return

    pdf.Root["/MarkInfo"] = pikepdf.Dictionary(Type=pikepdf.Name("/MarkInfo"), Marked=True, Suspects=False)

    def resources(container):
        return container.get("/Resources", {}) if hasattr(container, "get") else {}

    # pass 1: which forms exist, and in which context each one is invoked
    import collections
    forms: dict = {}
    queue = collections.deque()
    for page in pdf.pages:
        queue.append((page.obj, page.obj, list(pikepdf.parse_content_stream(page))))
    while queue:
        _owner, container, instrs = queue.popleft()
        mc = 0
        for ins in instrs:
            op = str(ins.operator)
            if op in ("BMC", "BDC"):
                mc += 1
            elif op == "EMC":
                mc = max(0, mc - 1)
            elif op == "Do" and ins.operands:
                xo = resources(container).get("/XObject", {})
                target = xo.get(str(ins.operands[0]))
                if target is None or str(target.get("/Subtype")) != "/Form":
                    continue
                key = target.objgen
                rec = forms.setdefault(key, {"obj": target, "tagged": False, "artifact": False, "seen": False})
                rec["tagged" if mc > 0 else "artifact"] = True
                if not rec["seen"]:
                    rec["seen"] = True
                    try:
                        queue.append((target, target, list(pikepdf.parse_content_stream(target))))
                    except Exception:
                        pass

    # pass 2: inside artifact-only forms, the same wrap; forms used in tagged context are left untouched
    marks = 0
    skipped = 0
    for rec in forms.values():
        if rec["artifact"] and not rec["tagged"]:
            out, added = _wrap_untagged(pikepdf.parse_content_stream(rec["obj"]))
            if added:
                rec["obj"].write(_unparse_hex_text(out))
                marks += added
        elif rec["tagged"] and rec["artifact"]:
            skipped += 1

    # pass 3: the pages themselves — wrap the untagged painting, then give the leftover runs an owner
    for page_no, page in enumerate(pdf.pages, 1):
        out, added = _wrap_untagged(pikepdf.parse_content_stream(page),
                                     getattr(NS, "FURNITURE_BANDS", []), page_no)
        out = _tag_orphan_runs(pdf, page, out, getattr(NS, "FURNITURE_BANDS", []), page_no)
        if added or out:
            page.Contents = pdf.make_stream(_unparse_hex_text(out))
            marks += added

    if marks:
        print(f"      pdfua: wrapped {marks} untagged run(s) as artifacts")
    if skipped:
        print(f"      pdfua: {skipped} form(s) used in both contexts were left alone")


_PDFUA_NS = (
    ("pdfaExtension", "http://www.aiim.org/pdfa/ns/extension/"),
    ("pdfaSchema", "http://www.aiim.org/pdfa/ns/schema#"),
    ("pdfaProperty", "http://www.aiim.org/pdfa/ns/property#"),
)

PDFUA_XMP_SCHEMA = (
    "<pdfaExtension:schemas><rdf:Bag><rdf:li rdf:parseType=\"Resource\">"
    "<pdfaSchema:schema>PDF/UA identification schema</pdfaSchema:schema>"
    "<pdfaSchema:namespaceURI>http://www.aiim.org/pdfua/ns/id/</pdfaSchema:namespaceURI>"
    "<pdfaSchema:prefix>pdfuaid</pdfaSchema:prefix>"
    "<pdfaSchema:property><rdf:Seq><rdf:li rdf:parseType=\"Resource\">"
    "<pdfaProperty:name>part</pdfaProperty:name>"
    "<pdfaProperty:valueType>Integer</pdfaProperty:valueType>"
    "<pdfaProperty:category>external</pdfaProperty:category>"
    "<pdfaProperty:description>Part of ISO 14289 standard</pdfaProperty:description>"
    "</rdf:li></rdf:Seq></pdfaSchema:property></rdf:li></rdf:Bag></pdfaExtension:schemas>"
)


def _pdfua_description() -> str:
    """A Description of its own: the schema's prefixes are declared here, not borrowed from a neighbour."""
    ns = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in _PDFUA_NS)
    return f'<rdf:Description rdf:about="" {ns}>{PDFUA_XMP_SCHEMA}</rdf:Description>'


def feature_xmp(pdf, spec, ctx=None) -> None:
    """XMP is what archive/search tools read; Info alone is invisible to them."""
    import spec_loader
    # `spec` is the feature's entry from features.toml, not the document spec: only a module that carries
    # the document's own constants may override the loaded spec.
    import types
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    sha = pdf.docinfo.get("/SourceSHA256", "")
    title = getattr(NS, "XMP_TITLE", None) or f"معيار إنتاج ملفات PDF — دليل المعيار · الإصدار {NS.GUIDE_VERSION_AR}"
    description = getattr(NS, "XMP_DESCRIPTION", None) or "معيار جودة إنتاج ملفات PDF التفاعلية العربية"
    with pdf.open_metadata() as m:
        m["dc:title"] = title
        m["dc:creator"] = [getattr(NS, "XMP_CREATOR", "م. عبدالرحمن جحفلي")]
        m["dc:description"] = description
        m["dc:language"] = ["ar"]
        m["xmp:CreatorTool"] = "Hermes PDF Gold Standard pipeline"
        m["pdf:Producer"] = str(pdf.docinfo.get("/Producer", "PyMuPDF + pikepdf"))
        m["xmpMM:DocumentID"] = f"sha256:{sha}" if sha else "urn:pdf-gold-standard"
        # A conformance identifier only when the spec declares it; the gate refuses a claim whose baseline
        # still lists failures, so this line cannot turn into decoration.
        for key, value in (getattr(NS, "CONFORMANCE", None) or {}).items():
            m[key] = value
        if "dc:source" in m:
            del m["dc:source"]
    # PDF/A and PDF/UA together need more than the identifier: PDF/A 6.6.2.3.1 accepts a foreign XMP
    # property only if its schema is described in pdfaExtension. pikepdf merges nested dictionaries, so
    # the description is written as XMP text, not through the mapping API (measured: merging produced a
    # malformed schema and four 6.6.2.3.3 failures).
    if any(k.startswith("pdfuaid:") for k in (getattr(NS, "CONFORMANCE", None) or {})):
        xmp = pdf.Root.Metadata.read_bytes().decode("utf-8")
        if "pdfaExtension:schemas" not in xmp:
            # a description of its own: the identifier's namespace is not declared on any existing element,
            # so merging the schema into one of them would attach it to a foreign subject
            patched = xmp.replace("</rdf:RDF>", _pdfua_description() + "</rdf:RDF>", 1)
            if patched == xmp:
                raise SystemExit("postprocess: XMP has no rdf:RDF to carry the pdfuaid schema, "
                                 "so PDF/A 6.6.2.3.1 cannot pass")
            pdf.Root.Metadata.write(patched.encode("utf-8"))
            with pdf.open_metadata() as check:
                if check.get("pdfuaid:part") in (None, ""):
                    raise SystemExit("postprocess: the pdfuaid schema block did not survive the XMP write")


def feature_output_intent(pdf, spec, ctx=None) -> None:
    """sRGB output intent + Trim/Bleed boxes. No design change: boxes equal MediaBox (no bleed)."""
    icc = _srgb_icc()
    profile = pdf.make_stream(icc)
    profile["/N"] = 3          # RGB
    intent = pikepdf.Dictionary(
        Type=pikepdf.Name.OutputIntent,
        S=pikepdf.Name("/GTS_PDFA1"),
        OutputConditionIdentifier=pikepdf.String("sRGB IEC61966-2.1"),
        Info=pikepdf.String("sRGB IEC61966-2.1"),
        DestOutputProfile=pdf.make_indirect(profile),
    )
    pdf.Root.OutputIntents = pikepdf.Array([pdf.make_indirect(intent)])
    for page in pdf.pages:
        box = page.obj.get("/MediaBox")
        page.obj["/TrimBox"] = box
        page.obj["/BleedBox"] = box


def feature_attachments(pdf, spec, ctx=None) -> None:
    """The file carries its build data and a manifest of hashes: reproduction is content, not a claim.

    The file list lives in the spec (`ATTACHMENT_FILES`: name, repo-relative path, mime, /AFRelationship), so a
    second document adds evidence without touching this code. A name with no path is generated here (the
    manifest), which is how the hashes always describe the file that was actually built. A spec without the
    list is refused by name: the code no longer keeps a default that only one document happens to satisfy.
    `rendered_sha` is passed in by `apply()` — no module state stands between the producer and the manifest.
    """
    import spec_loader
    NS = spec_loader.load()
    rendered_sha = (ctx or {}).get("rendered_sha")
    chrome_version = (ctx or {}).get("chrome_version")
    declared = getattr(NS, "ATTACHMENT_FILES", None)
    if not declared:
        raise SystemExit("postprocess: the spec declares no ATTACHMENT_FILES — the file list is a contract, not a default")
    if not rendered_sha:
        raise SystemExit("postprocess: manifest.json needs the hash of the markup handed to Chrome; "
                         "none was passed to apply(rendered_sha=...)")
    if not chrome_version:
        raise SystemExit("postprocess: manifest.json needs the version of the binary that printed the file; "
                         "none was passed to apply(chrome_version=...)")
    src_path = os.path.join(PROJ, NS.SOURCE_HTML)
    data = open(src_path, "rb").read()
    manifest = {
        "source": NS.SOURCE_HTML,
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "rendered_sha256": rendered_sha,
        "chrome_version": chrome_version,
        "guide_version": NS.GUIDE_VERSION,
        "pages": NS.PAGES,
    }
    payloads = []
    for name, rel, mime, relationship in declared:
        if rel is None:
            payloads.append((name, json.dumps(manifest, ensure_ascii=False, indent=1).encode(), mime, relationship))
        else:
            payloads.append((name, open(os.path.join(PROJ, rel), "rb").read(), mime, relationship))
    for name, payload, mime, relationship in payloads:
        spec_obj = pikepdf.AttachedFileSpec(pdf, payload, mime_type=mime, filename=name)
        spec_obj.obj["/AFRelationship"] = pikepdf.Name("/" + relationship)
        spec_obj.obj["/Params"] = pikepdf.Dictionary(ModDate=pikepdf.String("D:20261114210000+03'00'"))
        pdf.attachments[name] = spec_obj
    # /AF on the document lists the associated files (PDF/A-3 asks for it)
    pdf.Root.AF = pikepdf.Array([pdf.attachments[name].obj for name, *_ in payloads])


FORM_FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "IBMPlexSansArabic-Regular.ttf")
FORM_FONT_KEY = "/PlexForm"


def form_font(pdf):
    """A COMPLETE Arabic font for form fields — never a page subset.

    Chrome writes each page font as a subset with no ToUnicode: the glyphs of the words on that page and
    nothing else. A field that borrows one can only ever display those glyphs, so typing «ملاحظات» gives
    empty boxes. This embeds the full IBM Plex Sans Arabic (OFL) as Type0/Identity-H, CIDToGIDMap
    /Identity, with a ToUnicode CMap so the value can also be copied out.
    """
    from fontTools.ttLib import TTFont
    ttf = TTFont(FORM_FONT_PATH)
    upem = ttf["head"].unitsPerEm
    order = ttf.getGlyphOrder()
    hmtx, head, hhea = ttf["hmtx"], ttf["head"], ttf["hhea"]
    scale = lambda v: round(v * 1000 / upem)
    widths = [scale(hmtx[g][0]) for g in order]
    data = open(FORM_FONT_PATH, "rb").read()

    ff = pdf.make_stream(data)
    ff["/Length1"] = len(data)
    descriptor = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.FontDescriptor, FontName=pikepdf.Name("/IBMPlexSansArabic-Regular"),
        Flags=4, FontBBox=pikepdf.Array([scale(v) for v in (head.xMin, head.yMin, head.xMax, head.yMax)]),
        ItalicAngle=0, Ascent=scale(hhea.ascent), Descent=scale(hhea.descent),
        CapHeight=scale(getattr(ttf["OS/2"], "sCapHeight", hhea.ascent)), StemV=80, FontFile2=ff))
    cid = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.CIDFontType2,
        BaseFont=pikepdf.Name("/IBMPlexSansArabic-Regular"),
        CIDSystemInfo=pikepdf.Dictionary(Registry=pikepdf.String("Adobe"),
                                         Ordering=pikepdf.String("Identity"), Supplement=0),
        FontDescriptor=descriptor, DW=600, W=pikepdf.Array([0, pikepdf.Array(widths)]),
        CIDToGIDMap=pikepdf.Name.Identity))

    # ToUnicode: one entry per glyph that has a character — without it the value cannot be copied or read.
    reverse = {}
    for cp, name in ttf.getBestCmap().items():
        reverse.setdefault(ttf.getGlyphID(name), cp)
    lines = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
             "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
             "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def", "1 begincodespacerange",
             "<0000> <FFFF>", "endcodespacerange"]
    pairs = sorted((gid, cp) for gid, cp in reverse.items() if cp <= 0xFFFF)
    for i in range(0, len(pairs), 100):
        chunk = pairs[i:i + 100]
        lines.append(f"{len(chunk)} beginbfchar")
        lines += [f"<{gid:04X}> <{cp:04X}>" for gid, cp in chunk]
        lines.append("endbfchar")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    tu = pdf.make_stream("\n".join(lines).encode("ascii"))

    font = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type0,
        BaseFont=pikepdf.Name("/IBMPlexSansArabic-Regular"), Encoding=pikepdf.Name("/Identity-H"),
        DescendantFonts=pikepdf.Array([cid]), ToUnicode=tu))
    return font, FORM_FONT_KEY

def _space_gid(font):
    """The glyph id the embedded font maps U+0020 to, or None when it cannot be read.

    Conservative on purpose: the rewrite is only safe when the glyph really is the font's space. A face
    that maps U+0020 elsewhere, or a subset whose cmap is unreadable, keeps its original mapping.
    """
    try:
        from fontTools.ttLib import TTFont
        import io as _io
        desc = font["/DescendantFonts"][0]["/FontDescriptor"]
        stream = desc.get("/FontFile2") or desc.get("/FontFile3")
        if stream is None:
            return None
        font = TTFont(_io.BytesIO(stream.read_bytes()))
        name = (font.getBestCmap() or {}).get(0x20)
        # getBestCmap returns a GLYPH NAME; the /W array and the ToUnicode map are keyed by glyph ID
        return font.getGlyphID(name) if name else None
    except Exception:
        return None


def _cid_widths(font) -> dict:
    """CID -> width (1000-unit em) from a Type0 font's /W array; {} when the array is absent."""
    try:
        desc = font["/DescendantFonts"][0]
        arr = desc.get("/W")
        if arr is None:
            return {}
        out, items, i = {}, list(arr), 0
        while i < len(items):
            first = int(items[i])
            if i + 1 < len(items) and isinstance(items[i + 1], pikepdf.Array):
                for k, w in enumerate(items[i + 1]):
                    out[first + k] = float(w)
                i += 2
            else:
                last, w = int(items[i + 1]), float(items[i + 2])
                for cid in range(first, last + 1):
                    out[cid] = w
                i += 3
        return out
    except Exception:
        return {}


def feature_bidi_space(pdf) -> None:
    """Repair the space glyph's Unicode mapping — a producer defect, fixed where it occurs.

    Chrome maps the glyph it uses for a space to U+200F (RLM) when the face also maps a bidi control to
    that glyph. Readers that trust /ToUnicode (MuPDF, and the RAG extractors built on it) then read every
    word boundary as a control character, so a page copies as «سبعة‌مداخل» instead of «سبعة مداخل».
    Measured on Najd: repairing two fonts moved one page's word order from 0.14 to 0.83.

    This is a mapping correction, not a text edit: no glyph, position or word changes — only what the glyph
    is called. A bidi control a reader cannot see has no business owning a visible space's width, so the rule
    is exactly that: a glyph that occupies width is a space, and a glyph our text layer published in
    `/PLMarkCids` is never renamed (it is a mark we placed on purpose).
    """
    import re as _re
    seen, repaired, blind = set(), 0, 0
    for page in pdf.pages:
        for _key, font in (page.obj.get("/Resources", {}).get("/Font", {}) or {}).items():
            # The CIDs the text layer created for direction marks, published by it in `/PLMarkCids` (see
            # fix_text_layer.FontState.finish). A mark is a decision, not an accident: it is never renamed.
            ours = {int(c) for c in (font.get(MARK_CIDS_KEY) or [])}
            # Consumed here, then removed: a house key is our bookkeeping, not the customer's document. It was
            # shipping inside the delivered font dict (measured on mon-negative-table.pdf), and an unregistered
            # private key does not belong in a PDF/A-3b file.
            if MARK_CIDS_KEY in font:
                del font[MARK_CIDS_KEY]

            tu = font.get("/ToUnicode")
            if tu is None or font.objgen in seen:
                continue
            seen.add(font.objgen)
            src = tu.read_bytes().decode("latin-1")
            widths = _cid_widths(font)

            # The glyph the FACE itself calls U+0020, read from its cmap. Needed as its own branch: a subset whose
            # /W cannot be read still names its space, and before the width rule that was the case the repair
            # still worked on (a silent change the review caught — the repair must not depend on ONE reading of
            # the font when a second one is available).
            space_gid = _space_gid(font)

            def _remap(m):
                cid = int(m.group(2), 16)
                if cid in ours:
                    return m.group(3)                       # a mark we placed: not a space, whatever its width
                if space_gid is not None and cid == space_gid:
                    is_space = True                         # this CID *is* the font's space, misnamed a control
                else:
                    # A glyph that occupies width is a space, whatever the ToUnicode calls it: a real bidi control
                    # has zero advance. No threshold, no reference glyph — a page that draws the misnamed space
                    # ONCE is repaired too (measured: a single-word caption).
                    is_space = (widths or {}).get(cid, 0) > 0
                return m.group(1) + ("<0020>" if is_space else m.group(3))

            dst = _re.sub(r"(<([0-9A-Fa-f]{4})>\s*)(<200[EF]>)", _remap, src)
            if not widths and space_gid is None:
                blind += 1                                  # neither reading available: no rule can be applied
            if dst != src:
                # never install something that stopped being a CMap: a silent break here would pass every
                # structural gate and only fail in the reader
                if ("beginbfchar" in dst and "endbfchar" in dst and "endcmap" in dst
                        and len(_re.findall(r"<[0-9A-Fa-f]{4}>\s*<0020>", dst)) >
                        len(_re.findall(r"<[0-9A-Fa-f]{4}>\s*<0020>", src))):
                    font["/ToUnicode"] = pdf.make_stream(dst.encode("latin-1"))
                    repaired += 1
    if repaired:
        print(f"      bidi-space: repaired the space mapping in {repaired} font(s)")
    if blind:
        print(f"      bidi-space: {blind} font(s) with no readable widths and no named space — left as they are")


def feature_acroform(pdf, spec, ctx=None) -> None:
    """Real text fields with an Arabic /TU and the COMPLETE house font in /DR.

    The fields live in the spec (`ACROFORM_FIELDS`: name, /TU, page, rect in PDF points, optional multiline),
    so the report can carry three and the guide one. Each widget is borderless (/BS W 0) and moves no pixel;
    /Q 2 asks for right alignment (bidi is the reader's job — Acrobat is not automatable here).
    """
    import spec_loader
    NS = spec_loader.load()
    import spec_loader as _sl
    if _sl.declares_no_acroform(NS):
        return                       # a filled copy typesets the values; nothing is left to type
    fields = getattr(NS, "ACROFORM_FIELDS", None) or [
        {"name": "applicant_name", "tu": "الاسم الكامل لمقدم الطلب", "page": NS.PAGES - 1,
         "rect": [60, 80, 360, 112]},
    ]
    font, key = form_font(pdf)
    da = pikepdf.String(f"{key} 11 Tf 0 g")
    st = pdf.Root.StructTreeRoot
    pt = st["/ParentTree"]
    nums = pt.get("/Nums", pdf.make_indirect(pikepdf.Array()))
    n = int(st.get("/ParentTreeNextKey", 0))
    widgets = []
    for f in fields:
        page = pdf.pages[f["page"]]
        rect = [float(v) for v in f["rect"]]
        widget = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Widget, FT=pikepdf.Name.Tx,
            T=pikepdf.String(f["name"]), TU=pikepdf.String(f["tu"]),
            Q=2, DA=da, Rect=pikepdf.Array(rect), F=4,
            BS=pikepdf.Dictionary(W=0), P=page.obj,
        ))
        if f.get("multiline"):
            widget["/Ff"] = 4096                       # bit 13: multiline
        ap = pdf.make_stream(b"")
        ap["/Type"] = pikepdf.Name.XObject
        ap["/Subtype"] = pikepdf.Name.Form
        ap["/BBox"] = pikepdf.Array([0, 0, rect[2] - rect[0], rect[3] - rect[1]])
        ap["/Resources"] = pikepdf.Dictionary(Font=pikepdf.Dictionary({key: font}))
        widget["/AP"] = pikepdf.Dictionary(N=pdf.make_indirect(ap))
        ann = page.obj.get("/Annots", pikepdf.Array())
        ann.append(widget)
        page.obj["/Annots"] = ann
        page.obj["/Tabs"] = pikepdf.Name("/S")        # tab order follows the structure tree
        # 7.18.4: a Widget must be nested in a /Form structure element with an OBJR and a StructParent
        form = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name.StructElem, S=pikepdf.Name.Form, Pg=page.obj,
            K=pikepdf.Dictionary(Type=pikepdf.Name.OBJR, Obj=widget, Pg=page.obj)))
        form["/P"] = st          # 7.1-12: every structure element carries its parent
        nums.append(n); nums.append(form)
        widget["/StructParent"] = n
        n += 1
        k = st.get("/K")
        if isinstance(k, pikepdf.Array):
            k.append(form)
        elif k is None:
            st["/K"] = pikepdf.Array([form])
        else:
            st["/K"] = pikepdf.Array([k, form])
        widgets.append(widget)
    pt["/Nums"] = nums
    st["/ParentTreeNextKey"] = n

    pdf.Root.AcroForm = pikepdf.Dictionary(
        Fields=pikepdf.Array(widgets),
        DR=pikepdf.Dictionary(Font=pikepdf.Dictionary({key: font})),
        DA=da)


def feature_link_tagging(pdf, spec, ctx=None) -> None:
    """Every Link annotation gets a /Link structure element, an OBJR and an Arabic /Contents.

    A screen reader announces the label; without it the link is silent. Geometry comes from the document's spec.
    """
    import spec_loader
    import types
    NS = spec if isinstance(spec, types.ModuleType) else spec_loader.load()
    st = pdf.Root.StructTreeRoot
    pt = st["/ParentTree"]
    nums = pt.get("/Nums", pdf.make_indirect(pikepdf.Array()))
    keys = [int(nums[i]) for i in range(0, len(nums) - 1, 2)]
    n = max(keys + [int(st.get("/ParentTreeNextKey", 0))]) + 1
    for pi, page in enumerate(pdf.pages):
        h = float(page.obj["/MediaBox"][3])
        links = [a for a in page.obj.get("/Annots", []) if a.get("/Subtype") == pikepdf.Name.Link]
        rows = sorted([a for a in links if float(a["/Rect"][3]) <= h - 70],   # the nav strip is not a row
                      key=lambda a: -float(a["/Rect"][3]))
        row_of = {a.objgen: k for k, a in enumerate(rows)}
        for annot in links:
            r = [float(v) for v in annot["/Rect"]]
            if r[3] > h - 70:                                   # nav strip (top of page in PDF space)
                role = min(NS.SLOTS, key=lambda k: abs(NS.SLOTS[k] - r[0]))
                label = NS.LINK_LABELS[role]
            elif pi == NS.CONTENTS:
                labels = getattr(NS, "CONTENTS_LABELS", [])
                k = row_of.get(annot.objgen, len(labels))
                label = labels[k] if k < len(labels) else "قسم من جدول المحتويات"
            elif pi == NS.REF_PAGE:
                labels = getattr(NS, "REF_LABELS", [])
                k = row_of.get(annot.objgen, len(labels))
                label = labels[k] if k < len(labels) else "مرجع خارجي"
            else:
                label = "رابط"
            annot["/Contents"] = pikepdf.String(label)
            # §8.4.1 is enforced before this feature (split_shared_annotations): one annotation belongs to
            # exactly one page, so one /Link element with one OBJR is the correct structure. The /K array
            # reader in link_tagging_problems stays: it reads any shape the tree actually has.
            elem = pdf.make_indirect(pikepdf.Dictionary(
                Type=pikepdf.Name.StructElem, S=pikepdf.Name.Link, P=st, Pg=page.obj,
                K=pikepdf.Dictionary(Type=pikepdf.Name.OBJR, Obj=annot, Pg=page.obj)))
            nums.append(n); nums.append(elem)
            annot["/StructParent"] = n; n += 1
            k = st.get("/K")
            if isinstance(k, pikepdf.Array):
                k.append(elem)
            elif k is None:
                st["/K"] = pikepdf.Array([elem])
            else:
                st["/K"] = pikepdf.Array([k, elem])
    pt["/Nums"] = nums
    st["/ParentTreeNextKey"] = n


STAGE5 = {
    "link-tagging": feature_link_tagging,
    "acroform": feature_acroform,
    "page-labels": feature_page_labels,
    "named-destinations": feature_named_destinations,
    "xmp": feature_xmp,
    "output-intent": feature_output_intent,
    "attachments": feature_attachments,
}

# Profiles this build can actually produce. secure/signed are NOT implemented: refusing them by name is
# better than producing a file that omits declared features while the gate still demands them.
SUPPORTED_PROFILES = {"web", "print", "archive"}


def split_shared_annotations(pdf) -> int:
    """ISO 32000-1 §8.4.1: an annotation dictionary may be referenced from only ONE page's /Annots.

    The sharing is ours, not Chrome's: the raw file Chrome prints has zero annotations; PyMuPDF's
    `save(garbage=3)` in `build.interactivize` deduplicates identical link dictionaries, so the two
    page-independent nav buttons become one object referenced by 13 pages (measured 2026-12-10:
    garbage=3 → 2 shared, garbage=2 → 0 shared, raw Chrome → 0 annots). A shared annotation gives the
    reader one /Link element for 13 pages, whose /Pg is page 4, and §8.4.1 calls the behaviour
    undefined. Split the object per page before anything tags it; /P is stamped in `normalise`.
    """
    owners = defaultdict(list)
    for pi, page in enumerate(pdf.pages):
        for index, annot in enumerate(page.obj.get("/Annots", [])):
            owners[annot.objgen].append((pi, index))

    clones = 0
    for key, refs in owners.items():
        if len(refs) < 2:
            continue
        for pi, index in refs[1:]:                       # the first page keeps the object
            page = pdf.pages[pi]
            original = page.obj["/Annots"][index]
            copy = pikepdf.Dictionary()
            for name, value in original.items():
                copy[name] = value
            page.obj["/Annots"][index] = pdf.make_indirect(copy)
            clones += 1
    return clones


def normalise(pdf) -> None:
    """PDF/A hygiene owned by the file, not by a feature. Measured causes, not guesses:
    - 6.9: the OC configuration dictionary must carry /Name and must NOT carry /AS (PDF/A forbids it).
    - 6.6.4/6.7.3: Info must not carry keys XMP cannot mirror (SourceFile/SourceSHA256).
    - §8.4.1: every annotation belongs to exactly one page, and /P names that page."""
    for page in pdf.pages:                     # 6.3.2: every annotation prints
        for a in page.obj.get("/Annots", []):
            if a.get("/Subtype") in (pikepdf.Name.Link, pikepdf.Name.Widget):
                a["/F"] = 4
            a["/P"] = page.obj
    oc = pdf.Root.get("/OCProperties")
    if oc is not None:
        ocgs = list(oc.get("/OCGs", []))
        pdf.Root["/OCProperties"] = pikepdf.Dictionary(
            OCGs=pikepdf.Array(ocgs),
            D=pikepdf.Dictionary(Name=pikepdf.String("الطبقات"),
                                 BaseState=pikepdf.Name.On,
                                 Order=pikepdf.Array(ocgs)))
    for k in ("/SourceFile", "/SourceSHA256"):
        if k in pdf.docinfo:
            del pdf.docinfo[k]
    assert "/SourceFile" not in pdf.docinfo and "/SourceSHA256" not in pdf.docinfo


def _parent_array(pdf, page):
    """The page's ParentTree array (StructParents key → [MCID] → structure element), or None."""
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/ParentTree" not in st:
        return None
    sp = page.obj.get("/StructParents")
    if sp is None:
        return None
    nums = st.ParentTree.get("/Nums")
    if nums is None:
        return None
    for index in range(0, len(nums) - 1, 2):
        if int(nums[index]) == int(sp):
            return nums[index + 1]
    return None


def _page_index(pdf):
    return {page.obj.objgen: index for index, page in enumerate(pdf.pages)}


def feature_structure_semantics(pdf, spec=None) -> None:
    """Fill the semantics Chrome's role mapping leaves implicit: /TH needs /Scope, /LI needs /LBody.

    Measured on the role=table/list build: 4/4 TH had no /Scope and 53/53 LI had no /LBody, and veraPDF
    UA-1 reported 7.2-20. The text and the drawing are untouched; only the structure tree changes.
    """
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/K" not in st:
        return
    index_of = _page_index(pdf)
    pages = list(pdf.pages)

    def page_for(node, current=None):
        if isinstance(node, pikepdf.Dictionary) and "/Pg" in node:
            try:
                return index_of.get(node["/Pg"].objgen, current)
            except Exception:
                return current
        return current

    def walk(node, page=None):
        if isinstance(node, pikepdf.Array):
            for child in node:
                walk(child, page)
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        page = page_for(node, page)
        role = str(node.get("/S")) if "/S" in node else None
        if role == "/TH" and "/Scope" not in node:
            node["/Scope"] = pikepdf.Name("/Column")
        if role == "/LI":
            kids = node.get("/K", [])
            kids = list(kids) if isinstance(kids, pikepdf.Array) else [kids]
            if not any(isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) == "/LBody" for kid in kids):
                label = next((kid for kid in kids
                              if isinstance(kid, pikepdf.Dictionary) and str(kid.get("/S")) == "/Lbl"), None)
                moved = [kid for kid in kids if kid is not label]
                body = pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"),
                                                             S=pikepdf.Name("/LBody"), P=node))
                if page is not None and page < len(pages):
                    body["/Pg"] = pages[page].obj
                body["/K"] = moved[0] if len(moved) == 1 else pikepdf.Array(moved)
                for child in moved:
                    if (isinstance(child, pikepdf.Dictionary)
                            and (str(child.get("/Type", "")) == "/StructElem" or "/S" in child)):
                        child["/P"] = body
                node["/K"] = pikepdf.Array([label, body]) if label is not None else body
                mcids = []
                # Only the MCIDs whose DIRECT parent is the new LBody move with it. A nested struct element
                # (/NonStruct, /Figure) keeps its own children: recursing into it corrupted 182 entries.
                body_kids = body.get("/K", [])
                body_kids = list(body_kids) if isinstance(body_kids, pikepdf.Array) else [body_kids]
                for kid in body_kids:
                    if isinstance(kid, int):
                        mcids.append((page, int(kid)))
                    elif isinstance(kid, pikepdf.Dictionary) and "/MCID" in kid:
                        mcids.append((page_for(kid, page), int(kid.MCID)))
                for mcid_page, mcid in mcids:
                    if mcid_page is None or mcid_page >= len(pages):
                        continue
                    parent_array = _parent_array(pdf, pages[mcid_page])
                    if parent_array is not None and mcid < len(parent_array):
                        parent_array[mcid] = body
        if "/K" in node:
            walk(node["/K"], page)

    walk(st["/K"])


def _page_mcid_texts(pdf) -> dict:
    """{page_index: {mcid: painted text}} — the text layer as drawn, for identifying page furniture.

    The same decode rule as the writer: one base code point per glyph through the font's old map
    (`FontStates` is the one owner of that cache). Visual order is not corrected here; the caller verifies
    the logical reading with `logical_order.invert_verified`, the same function the gate uses.
    """
    import sys as _sys
    if os.path.join(PROJ, "scripts") not in _sys.path:
        _sys.path.insert(0, os.path.join(PROJ, "scripts"))
    from fix_text_layer import FontStates

    states = FontStates()
    out = {}
    for pi, page in enumerate(pdf.pages):
        texts = defaultdict(str)
        current, stack = None, [None]
        for operands, operator in pikepdf.parse_content_stream(page):
            op = str(operator)
            if op == "Tf":
                current = str(operands[0])
            elif op == "BDC":
                mcid = stack[-1]
                try:
                    if len(operands) > 1 and "/MCID" in operands[1]:
                        mcid = int(operands[1]["/MCID"])
                except Exception:
                    pass
                stack.append(mcid)
            elif op == "BMC":
                stack.append(stack[-1])
            elif op == "EMC":
                if len(stack) > 1:
                    stack.pop()
            elif op in ("Tj", "TJ"):
                mcid = stack[-1]
                if mcid is None or current is None:
                    continue
                try:
                    state = states(page.obj.Resources.Font[current])

                    def decode(value):
                        hexed = bytes(value).hex()
                        return "".join(state.old.get(int(hexed[i:i + 4], 16), "")
                                       for i in range(0, len(hexed), 4))

                    if op == "Tj":
                        texts[mcid] += decode(operands[0])
                    else:
                        texts[mcid] += "".join(decode(x) for x in operands[0]
                                               if isinstance(x, (bytes, pikepdf.String)))
                except Exception:
                    pass
        out[pi] = dict(texts)
    return out


def _detach_mcid(pdf, page_obj, mcid) -> bool:
    """Remove the structure leaf that paints (page, mcid); drop a /NonStruct left with no content.

    The running header sits as a bare integer under a /NonStruct element whose /Pg is the page (measured
    2026-12-10: owner `/S /NonStruct`, `/K 32`). Removing the integer and its empty wrapper is what takes
    the header out of the tag tree; the ParentTree slot is nulled by the caller.
    """
    page_key = page_obj.objgen

    def prune(node, page):
        if isinstance(node, pikepdf.Array):
            children, changed = [], False
            for child in node:
                new, child_changed = prune(child, page)
                changed = changed or child_changed
                if new is not None:
                    children.append(new)
            if not changed:
                return node, False
            return (pikepdf.Array(children) if children else None), True
        if isinstance(node, int):
            return (None, True) if page == page_key and int(node) == mcid else (node, False)
        if not isinstance(node, pikepdf.Dictionary):
            return node, False
        if "/Pg" in node:
            try:
                page = node["/Pg"].objgen
            except Exception:
                pass
        if "/MCID" in node and page == page_key:
            try:
                if int(node.MCID) == mcid:
                    return None, True
            except Exception:
                pass
        if "/K" in node:
            new_k, changed = prune(node["/K"], page)
            if changed:
                if new_k is None:
                    # only an untyped grouping with nothing left is droppable; a semantic element with no
                    # content is a different decision, and this feature does not make it silently.
                    if str(node.get("/S", "")) == "/NonStruct" and "/Alt" not in node and "/ActualText" not in node:
                        return None, True
                    del node["/K"]
                else:
                    node["/K"] = new_k
                return node, True
        return node, False

    _new, changed = prune(pdf.Root.StructTreeRoot["/K"], None)
    return changed


def feature_header_artifact(pdf, spec=None) -> None:
    """Turn the running header into `/Artifact /Pagination /Subtype /Header`, out of the tag tree.

    Chrome tags `.running-cat` as ordinary marked content (10 MCIDs on the guide); the reader then speaks
    "القسم الأول · الجذور والهوية" as body text on every page, after the content it belongs to. The
    producer knows the text from the source (one definition in `render_markup.furniture_texts`), matches the
    MCID's logical reading with the same inverter the gate uses, and rewrites only the marked-content
    operator: the glyphs and their positions are untouched (`render_sha --same` is the proof).
    """
    import sys as _sys
    if os.path.join(PROJ, "scripts") not in _sys.path:
        _sys.path.insert(0, os.path.join(PROJ, "scripts"))
    import logical_order
    import spec_loader

    NS = spec if isinstance(spec, __import__("types").ModuleType) else spec_loader.load()
    source = os.path.join(PROJ, getattr(NS, "SOURCE_HTML", ""))
    if not getattr(NS, "SOURCE_HTML", "") or not os.path.exists(source):
        return
    headers = {" ".join(text.split()) for text in
               __import__("render_markup").furniture_texts(open(source, encoding="utf-8").read())}
    if not headers:
        return
    texts = _page_mcid_texts(pdf)
    converted = 0
    for pi, page in enumerate(pdf.pages):
        targets = set()
        for mcid, raw in texts.get(pi, {}).items():
            logical, _why = logical_order.invert_verified(raw)
            if logical is not None and " ".join(logical.split()) in headers:
                targets.add(mcid)
        if not targets:
            continue
        out = []
        for operands, operator in pikepdf.parse_content_stream(page):
            if (str(operator) == "BDC" and len(operands) > 1 and "/MCID" in operands[1]
                    and int(operands[1]["/MCID"]) in targets):
                out.append(pikepdf.ContentStreamInstruction(
                    [pikepdf.Name("/Artifact"),
                     pikepdf.Dictionary(Type=pikepdf.Name("/Pagination"), Subtype=pikepdf.Name("/Header"))],
                    pikepdf.Operator("BDC")))
            else:
                out.append(pikepdf.ContentStreamInstruction(operands, pikepdf.Operator(str(operator))))
        page.Contents = pdf.make_stream(_unparse_hex_text(out))
        parent_array = _parent_array(pdf, page)
        for mcid in sorted(targets):
            _detach_mcid(pdf, page.obj, mcid)
            if parent_array is not None and mcid < len(parent_array):
                parent_array[mcid] = None
            converted += 1
    if converted:
        print(f"      header: {converted} running header MCID(s) converted to /Artifact /Pagination /Subtype /Header")


def _dom_text_and_words(NS):
    """The rendered markup, the accessible text the gate compares against, and their word spans (NFC)."""
    import render_markup
    import text_contract
    source = os.path.join(PROJ, getattr(NS, "SOURCE_HTML", ""))
    if not getattr(NS, "SOURCE_HTML", "") or not os.path.exists(source):
        return None, None, None
    markup = render_markup.rendered_markup(NS, open(source, encoding="utf-8").read(), PROJ)
    text = __import__("unicodedata").normalize("NFC", text_contract.dom_text(markup))
    spans = [match.span() for match in text_contract.WORD_RUN.finditer(text)]
    return text, text_contract.words(text), spans


def feature_actualtext(pdf, spec=None) -> None:
    """Wrap every at-read block that is not contiguous in the DOM in a `/Span /ActualText` holding the DOM
    window's own text.

    Chrome paints Arabic words in visual order and merges lines at element boundaries, so blocks decode as a
    rotation/merge of the source (measured 2026-12-10: 54 non-contiguous of 333, plus 12 that never
    round-trip and 14 whose only defect is a control inside a word; e.g. "حللت صفحة بعد صفحةصفحة"). The engines ignore structure /ActualText (STAGE2-DECISION §2), but at-read and a structure
    walker honour it — that is the declared scope of this fix. The window is chosen by a character-multiset
    match (letters, digits and marks only) from a monotonic cursor, so two blocks cannot claim overlapping
    DOM text. A block with no unique window is left as it is and stays visible in at-read; nothing is
    guessed.
    """
    import sys as _sys
    if os.path.join(PROJ, "scripts") not in _sys.path:
        _sys.path.insert(0, os.path.join(PROJ, "scripts"))
    import ctrl_chars
    import logical_order
    import spec_loader
    import text_contract

    NS = spec if isinstance(spec, __import__("types").ModuleType) else spec_loader.load()
    dom_text, dom_words, spans = _dom_text_and_words(NS)
    if not dom_words:
        return
    texts = _page_mcid_texts(pdf)
    page_index = {page.obj.objgen: i for i, page in enumerate(pdf.pages)}
    st = pdf.Root.get("/StructTreeRoot")
    if st is None or "/K" not in st:
        return

    # collect leaves in structure order: (page, mcid, node, owner)
    leaves = []

    def collect(node, page, owner):
        if isinstance(node, pikepdf.Array):
            for child in node:
                collect(child, page, owner)
            return
        if isinstance(node, int):
            leaves.append((page, int(node), node, owner))
            return
        if not isinstance(node, pikepdf.Dictionary):
            return
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        if str(node.get("/Type", "")) == "/MCR":
            if "/MCID" in node:
                leaves.append((page, int(node.MCID), node, owner))
            return
        if "/MCID" in node:
            leaves.append((page, int(node.MCID), node, owner))
            return
        if "/K" in node:
            collect(node["/K"], page, node if "/S" in node or "/Type" in node else owner)

    collect(st["/K"], None, None)

    cursor = 0
    targets = {}
    for page, mcid, node, owner in leaves:
        if page is None:
            continue
        raw = texts.get(page, {}).get(mcid, "")
        if not raw.strip():
            continue
        logical, _why = logical_order.invert_verified(raw)
        # A block that does not round-trip is still a block: the character-multiset match is order-free, so
        # its visual text finds the same DOM window and the /ActualText carries the DOM's own reading.
        words = text_contract.words(logical) if logical else text_contract.words(raw)
        if not words:
            continue
        contiguous = any(dom_words[start:start + len(words)] == words
                         for start in range(0, len(dom_words) - len(words) + 1))
        # A block that does not round-trip never becomes an at-read unit (blocks_from_units drops it), and a
        # control inside a word is a failure of the unit's raw text even when its words are contiguous.
        # Both are fixed by the same /ActualText: the DOM text carries no U+2060.
        has_ctrl = bool(ctrl_chars.violations(raw, arabic_only=True))
        if contiguous and logical is not None and not has_ctrl:
            for start in range(cursor, len(dom_words) - len(words) + 1):
                if dom_words[start:start + len(words)] == words:
                    cursor = start + len(words)
                    break
            continue
        target = Counter("".join(words))
        # A block that does not round-trip has no logical reading to place at the cursor; its Latin/number
        # runs are searched from the top and accepted only when the window is unique. Everything else starts
        # at the cursor, so two blocks cannot claim the same DOM text.
        search_from = 0 if logical is None else cursor
        hits = []
        for start in range(search_from, len(dom_words)):
            for end in range(start + max(1, len(words) - 2), min(len(dom_words), start + len(words) + 10) + 1):
                if Counter("".join(dom_words[start:end])) == target:
                    hits.append((start, end))
            if hits and logical is not None:
                break
            if len(hits) > 1:
                break
        if not hits or (logical is None and len(hits) != 1):
            continue
        start, end = hits[0]
        actual = " ".join(dom_text[spans[start][0]:spans[end - 1][1]].split())
        targets[(page, mcid)] = actual
        if end > cursor:
            cursor = end

    if not targets:
        return
    applied = 0

    def wrap(node, page, owner):
        nonlocal applied
        if isinstance(node, pikepdf.Array):
            for index, child in enumerate(node):
                node[index] = wrap(child, page, owner)
            return node
        if isinstance(node, int):
            key = (page, int(node))
            if key not in targets:
                return node
            mcr = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"), Pg=pdf.pages[page].obj, MCID=int(node))
            span = pikepdf.Dictionary(
                Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"), Pg=pdf.pages[page].obj,
                ActualText=pikepdf.String(targets[key]), K=mcr)
            if owner is not None:
                span["/P"] = owner
            applied += 1
            return pdf.make_indirect(span)
        if not isinstance(node, pikepdf.Dictionary):
            return node
        if "/Pg" in node:
            try:
                page = page_index.get(node["/Pg"].objgen, page)
            except Exception:
                pass
        if str(node.get("/Type", "")) == "/MCR" and "/MCID" in node:
            key = (page, int(node.MCID))
            if key not in targets:
                return node
            span = pikepdf.Dictionary(
                Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"),
                Pg=node.get("/Pg", pdf.pages[page].obj), ActualText=pikepdf.String(targets[key]))
            if owner is not None:
                span["/P"] = owner
            span["/K"] = node
            applied += 1
            return pdf.make_indirect(span)
        if "/MCID" in node:
            key = (page, int(node.MCID))
            if key in targets and "/K" not in node:
                mcr = pikepdf.Dictionary(Type=pikepdf.Name("/MCR"),
                                         Pg=node.get("/Pg", pdf.pages[page].obj), MCID=int(node.MCID))
                del node["/MCID"]
                node["/K"] = pdf.make_indirect(pikepdf.Dictionary(
                    Type=pikepdf.Name("/StructElem"), S=pikepdf.Name("/Span"),
                    P=node, Pg=node.get("/Pg", pdf.pages[page].obj),
                    ActualText=pikepdf.String(targets[key]), K=mcr))
                applied += 1
            return node
        if "/K" in node:
            node["/K"] = wrap(node["/K"], page, node if "/S" in node else owner)
        return node

    st["/K"] = wrap(st["/K"], None, None)

    # The ParentTree entry must name the Span now, not its parent (the direct-parent rule §14.7.4.4).
    def fix_parent_tree(node, page):
        if isinstance(node, pikepdf.Dictionary):
            if "/Pg" in node:
                try:
                    page = page_index.get(node["/Pg"].objgen, page)
                except Exception:
                    pass
            span = node
            if str(node.get("/S", "")) == "/Span" and "/ActualText" in node and isinstance(node.get("/K"), pikepdf.Dictionary):
                mcr = node["/K"]
                if "/MCID" in mcr and page is not None:
                    arr = _parent_array(pdf, pdf.pages[page])
                    if arr is not None and int(mcr.MCID) < len(arr):
                        arr[int(mcr.MCID)] = span
            if "/K" in node:
                fix_parent_tree(node["/K"], page)
        elif isinstance(node, pikepdf.Array):
            for child in node:
                fix_parent_tree(child, page)

    fix_parent_tree(st["/K"], None)
    skipped = len(targets) - applied
    print(f"      actualtext: {applied} block(s) wrapped in /Span /ActualText"
          + (f" · {skipped} target(s) had another /K and were left alone" if skipped else ""))


def apply(src: str, dst: str, profile: str = "web", features_path: str = None,
          rendered_sha: str | None = None, chrome_version: str | None = None,
          doc_spec=None) -> list[str]:
    """Apply every declared stage-5 feature allowed in `profile`; returns the names applied, in order.

    `rendered_sha` is the hash of the markup this build handed to Chrome. The producer passes it; the
    manifest carries it, and the gate recomputes it from the same spec and source. This file is never
    read back from disk, so no copy beside the output can go stale.

    `doc_spec` is a module-like object that replaces the loaded document spec. The conformance gate
    (`conformance/`) has no document spec — its cases are the document — so it passes a case spec instead
    of letting the default load a calibrated one. `None` is the pipeline's own path, unchanged.
    """
    if doc_spec is not None and not isinstance(doc_spec, __import__("types").ModuleType):
        raise SystemExit("postprocess: doc_spec must be a module object — anything else would fall back to the "
                         "loaded document spec silently, which is the leak this parameter exists to close")
    if profile not in SUPPORTED_PROFILES:
        raise SystemExit(f"postprocess: profile {profile!r} is not implemented (supported: {sorted(SUPPORTED_PROFILES)})")
    spec = tomllib.load(open(features_path or os.path.join(PROJ, "features.toml"), "rb"))
    applied = []
    with pikepdf.open(src) as pdf:
        # The model boundary, BEFORE anything is tagged: the pipeline refuses the structures it does not
        # model instead of growing an interpreter for them (review P2, second round). A Chrome upgrade that
        # starts emitting nested forms or text inside a form stops the build here, by name.
        outside = model_boundary(pdf)
        if outside:
            raise SystemExit("postprocess: the document is outside the declared model — refused, not interpreted:\n  "
                             + "\n  ".join(outside[:8]))
        # §8.4.1 BEFORE tagging: the nav links PyMuPDF's garbage=3 save merged into one object per button
        # become one object per page, so every OBJR has a page of its own. /P is stamped in normalise.
        split_shared_annotations(pdf)
        for name, f in spec.get("features", {}).items():
            if f.get("stage") != 5 or profile not in f.get("profiles", []):
                continue
            if name not in STAGE5:
                raise SystemExit(f"postprocess: feature {name!r} is declared but has no implementation")
            # One signature for every feature; only `attachments` reads the build context.
            STAGE5[name](pdf, doc_spec or f, {"rendered_sha": rendered_sha, "chrome_version": chrome_version})
            applied.append(name)
        for k in ("/SourceFile", "/SourceSHA256"):
            if k in pdf.docinfo:
                del pdf.docinfo[k]
        assert "/SourceFile" not in pdf.docinfo and "/SourceSHA256" not in pdf.docinfo
        normalise(pdf)
        feature_bidi_space(pdf)
        feature_structure_semantics(pdf, doc_spec)
        # The running header is furniture, not content: after the tree is complete (so its owner is known)
        # and before pdfua (which must not see it as untagged body text).
        feature_header_artifact(pdf, doc_spec)
        # Structure-level ActualText for the blocks the visual text layer cannot place in the DOM. It runs
        # after the header leaves the tree (so the 54 are measured against the final block list) and before
        # pdfua, which must judge the structure as it will ship.
        feature_actualtext(pdf, doc_spec)
        feature_pdfua(pdf, doc_spec)
        pdf.save(dst)
    return applied


if __name__ == "__main__":
    import sys
    print(apply(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "web",
                rendered_sha=sys.argv[4] if len(sys.argv) > 4 else None,
                chrome_version=sys.argv[5] if len(sys.argv) > 5 else None))
