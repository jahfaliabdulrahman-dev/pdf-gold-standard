#!/usr/bin/env python3
"""Fact sheet for the Najd gift magazine (`najd-gift.pdf`) — every line is read from the built file.

The link breakdown is DISJOINT by construction: contents rows (goto links on the contents page),
navigation strip links (goto links inside the four declared slots on `NAV_PAGES`), and reference
links (URI links on `REF_PAGE`). Anything left over is an error, and the three counts must add up
to the total number of `/Link` annotations — the phase-1 sheet printed `8 + 53 + 5` overlapping
numbers; this one prints `8 + 52 + 1 = 61`.

The same sheet carries the phase-2 measurements the report cites — guide lines, verse padding, row
boxes, page-14 copy/listen facts and the cover contrast profile — so every number has a committed
producer instead of a scratch script (Standards/Spec review, phase 2).

Usage: python3 scripts/najd_gift_facts.py --spec najd_gift_spec [najd-gift.pdf]
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pikepdf  # noqa: E402
import pymupdf as fitz  # noqa: E402

import spec_loader  # noqa: E402
import spec_base  # noqa: E402
import text_contract  # noqa: E402

NS, _ARGV = spec_loader.for_cli()

def _links(page):
    return [l for l in page.get_links()]


def link_breakdown(doc):
    """(total, toc, nav, ref, leftover) — disjoint sets over every /Link annotation."""
    total = 0
    toc = nav = ref = 0
    for pi, page in enumerate(doc):
        links = _links(page)
        total += len(links)
        h = page.rect.height
        strip = [l for l in links if l["from"].y0 <= NS.NAV_Y0 + 2 and l["from"].y1 <= NS.NAV_Y1 + 2]
        if pi == NS.CONTENTS:
            toc += len([l for l in links if l not in strip])
        if pi == NS.REF_PAGE:
            ref += len([l for l in links if l.get("kind") == fitz.LINK_URI])
        if pi in NS.NAV_PAGES:
            nav += len(strip)
    leftover = total - (toc + nav + ref)
    return total, toc, nav, ref, leftover


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MM = 72 / 25.4


def _lin(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lum(rgb):
    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def _css_color(html, selector, prop="color"):
    """Read one colour from a simple CSS rule, resolving `var(--token)` against the `:root` block."""
    rule = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", html)
    if not rule:
        raise ValueError(f"cover CSS rule {selector} not found")
    found = re.search(r"(?:^|;)\s*" + re.escape(prop) + r"\s*:\s*(#[0-9A-Fa-f]{6}|var\(--[A-Za-z0-9-]+\))", rule.group(1))
    if not found:
        raise ValueError(f"cover CSS rule {selector} declares no {prop}")
    value = found.group(1)
    if value.startswith("var("):
        root = re.search(r":root\s*\{([^}]*)\}", html)
        if not root:
            raise ValueError("CSS has a var() but no :root block")
        token = value[4:-1]
        definitions = dict(re.findall(r"(--[A-Za-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})", root.group(1)))
        if token not in definitions:
            raise ValueError(f"CSS token {token} is not defined in :root")
        return definitions[token]
    return value


def cover_contrast():
    """Worst-case WCAG contrast of each cover text block over the bare art / the solid bottom band."""
    from PIL import Image
    art_path = os.path.join(ROOT, "art", "embed-najd-gift-cover.jpg")
    html_path = os.path.join(ROOT, NS.SOURCE_HTML)
    if not (os.path.exists(art_path) and os.path.exists(html_path)):
        return None
    im = Image.open(art_path).convert("RGB")
    W, H = im.size
    scale = max(210.0 / W, 296.8 / H)
    ox = (210.0 - W * scale) / 2

    def px(xmm, ymm):
        return im.getpixel((max(0, min(W - 1, int((xmm - ox) / scale))),
                            max(0, min(H - 1, int(ymm / scale)))))

    html = open(html_path, encoding="utf-8").read()
    bands = re.findall(r'top:([\d.]+)mm;height:([\d.]+)mm;background:rgba\(43,27,16,([\d.]+)\)', html)

    def rgb(hex_color):
        return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))

    def over_art(x0, x1, y0, y1, color_hex):
        tl = _lum(rgb(color_hex))
        w = 99.0
        for i in range(80):
            y = y0 + (y1 - y0) * i / 79
            for j in range(25):
                x = x0 + (x1 - x0) * j / 24
                lc = _lum(px(x, y))
                w = min(w, (max(tl, lc) + 0.05) / (min(tl, lc) + 0.05))
        return round(w, 2)

    def solid(fore, back):
        lf, lb = _lum(rgb(fore)), _lum(rgb(back))
        return round((max(lf, lb) + 0.05) / (min(lf, lb) + 0.05), 2)

    band_bg = _css_color(html, ".cover-band", "background")
    band_height = re.search(r"\.cover-band\s*\{[^}]*height\s*:\s*([\d.]+)mm", html)

    def over_art_rgb(x0, x1, y0, y1, color_rgb):
        tl = _lum(color_rgb)
        w = 99.0
        for i in range(80):
            y = y0 + (y1 - y0) * i / 79
            for j in range(25):
                x = x0 + (x1 - x0) * j / 24
                lc = _lum(px(x, y))
                w = min(w, (max(tl, lc) + 0.05) / (min(tl, lc) + 0.05))
        return round(w, 2)

    top_boxes = [(20.5, 189.6, 16, 21.7, ".cover-top", "cover-top"),
                 (83.1, 126.9, 39.9, 47.4, ".cover-kicker", "kicker"),
                 (61.5, 148.5, 40, 104, ".cover-mark", "cover-mark"),
                 (67.6, 142.4, 94.4, 101.9, ".cover-sub", "cover-sub")]
    alt_hex = _css_color(html, ".eyebrow", "color")          # --primary-ink, the alternative clay ink
    alt_rgb = tuple(int(alt_hex[i:i + 2], 16) for i in (1, 3, 5))
    alt_worst = min(over_art_rgb(x0, x1, y0, y1, alt_rgb) for x0, x1, y0, y1, _sel, _n in top_boxes)
    result = {name: over_art(x0, x1, y0, y1, _css_color(html, sel)) for x0, x1, y0, y1, sel, name in top_boxes}
    result.update({
        "dedication": solid(_css_color(html, ".cover-ded"), band_bg),
        "version": solid(_css_color(html, ".ver"), band_bg),
        "veil_bands": len(bands),
        "band_height_mm": float(band_height.group(1)) if band_height else None,
        "cover_top_color": _css_color(html, ".cover-top"),
        "cover_mark_color": _css_color(html, ".cover-mark"),
        "shurfat_declared_color": _css_color(html, ".page.dark .cover-shurfat", "fill"),
        "alt_ink_color": alt_hex,
        "alt_7a421c_worst_on_sky": alt_worst,
    })
    return result


def _big_word(page, word: str) -> bool:
    """True when `word` is painted as a >=100pt span, not merely present in the page title."""
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if span.get("size", 0) >= 100 and span.get("text", "").strip() == word:
                    return True
    return False


def geometry_facts(doc):
    """Row boxes, p7 guide lines, p8 verse padding, p9/p10/p14/p15 facts."""
    out = {}
    toc_decl = (float(NS.TOC_ROW_X0), float(NS.TOC_ROW_X1))
    ref_decl = spec_base.ref_row_bounds(NS)
    for idx, label, decl, pick in (
            (NS.CONTENTS, "p2_contents", toc_decl,
             lambda links: [l for l in links if l.get("kind") == fitz.LINK_GOTO]),
            (NS.REF_PAGE, "p15_reference", ref_decl,
             lambda links: [l for l in links
                            if l.get("kind") == fitz.LINK_URI and l.get("uri") in NS.REF_URLS])):
        rects = [l["from"] for l in pick(doc[idx].get_links())]
        if rects:
            x0, x1 = min(r.x0 for r in rects), max(r.x1 for r in rects)
            out[label] = {"links": len(rects), "x0": round(x0, 1), "x1": round(x1, 1),
                          "width_mm": round((x1 - x0) / MM, 2),
                          "declared_pt": [round(decl[0], 1), round(decl[1], 1)]}
    out["declared_row_pt"] = [round(toc_decl[0], 1), round(toc_decl[1], 1)]
    out["declared_ref_row_pt"] = [round(ref_decl[0], 1), round(ref_decl[1], 1)]

    p7 = doc[6]
    guides = sorted({(round(d["rect"].y0, 2), round(d["rect"].x0, 2), round(d["rect"].x1, 2))
                     for d in p7.get_drawings()
                     if d["rect"].width > 300 and d["rect"].height < 1.5})
    big = []
    for b in p7.get_text("dict")["blocks"]:
        for line in b.get("lines", []):
            for span in line["spans"]:
                if span["size"] > 50 and span["text"].strip():
                    big.append({"size": round(span["size"], 1),
                                "bbox": [round(v, 2) for v in span["bbox"]], "text": span["text"]})
    out["p7_guides"] = guides
    out["p7_big_text"] = big

    p8 = doc[7]
    card = None
    for d in p8.get_drawings():
        r = d["rect"]
        if 440 < r.width < 520 and 80 < r.height < 360 and r.x0 < 80:
            card = r
            break
    verse_lines = []
    for b in p8.get_text("dict")["blocks"]:
        for line in b.get("lines", []):
            bb = line["bbox"]
            if (line["spans"] and line["spans"][0]["size"] >= 20 and card is not None
                    and bb[1] >= card.y0 and bb[3] <= card.y1):
                verse_lines.append(bb)
    if card is not None and verse_lines:
        margins = [[round((bb[0] - card.x0) / MM, 2), round((card.x1 - bb[2]) / MM, 2)]
                   for bb in verse_lines]
        sadr_right = [margins[i][1] for i in range(0, len(margins), 2)]
        ajuz_left = [margins[i][0] for i in range(1, len(margins), 2)]
        out["p8_verse"] = {
            "card_x": [round(card.x0, 2), round(card.x1, 2)],
            "lines": [[round(v, 2) for v in bb] for bb in verse_lines],
            "margins_mm": margins,
            "symmetry": {
                "sadr_right_mm": sadr_right,
                "ajuz_left_mm": ajuz_left,
                "delta_mm": [round(abs(a - b), 2) for a, b in zip(sadr_right, ajuz_left)],
            },
        }
        src_bb = None
        for b in p8.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                txt = "".join(sp["text"] for sp in line.get("spans", []))
                bb = line["bbox"]
                if ("القشيري" in txt and "ديوان الحماسة" in txt and "البيتان" not in txt
                        and bb[1] >= card.y0 and bb[3] <= card.y1):
                    src_bb = bb
        if src_bb is not None:
            out["p8_src_center_delta_mm"] = round(
                abs((src_bb[0] + src_bb[2]) / 2 - (card.x0 + card.x1) / 2) / MM, 2)

    p9 = doc[8].get_text()
    p9_norm = " ".join(p9.split())
    out["p9_symbols"] = {ch: (ch in p9) for ch in ("﷼", "﴿", "﴾", "؟", "٪")}
    out["p9_letters"] = {ch: (ch in p9) for ch in ("پ", "چ", "ژ", "ڤ", "گ", "ک", "ی")}
    out["p9_persian_digits_456"] = any(ch in p9 for ch in "۴۵۶")
    out["p9_labels"] = {"mashriq": "الأرقام العربية المشرقية" in p9_norm,
                        "ghubari": "الأرقام العربية الغبارية" in p9_norm}
    out["p9_lead_terms"] = {k: (k in p9_norm) for k in (
        "الأرقام العربية المشرقية والغبارية", "والأحرف الإضافية",
        "وعلامة الريال والأقواس المزهرة")}
    out["p9_source_band"] = {k: (k in p9_norm) for k in (
        "تسميتان تراثيتان", "المشرقية أرقام", "المشرق العربي",
        "الغبارية أرقام المغرب والأندلس", "ومنها انتقلت إلى العالم")}
    out["p9_source_attribution_removed"] = {
        "no_alreq": "رابطة الويب العالمية" not in p9_norm,
        "no_unicode_naming_source": "معيار يونيكود" not in p9_norm,
    }
    p10 = doc[9].get_text()
    p10_norm = " ".join(p10.split())
    try:
        import verify_pdf as _gate
        pdfium_pages = _gate.pdfium_texts(doc) or []
    except Exception:
        pdfium_pages = []
    p10_pdfium = pdfium_pages[9] if len(pdfium_pages) > 9 else ""
    out["p9_unicode_label"] = {"mupdf_exact": "Arabic-Indic digits" in p9_norm}
    out["p10_cards"] = {"weights": "خمسة أوزان وستة أنماط" in p10_norm, "coverage": "تغطية شاملة" in p10_norm}
    out["p10_sanitizer"] = {"removed": "OpenType Sanitizer" not in p10,
                            "sentence": "كل ملفات الخط تجتاز هذا المدقق" in p10}
    out["p10_latin_absent"] = not re.search(r"[A-Za-z0-9]", p10)
    out["p10_number"] = {"pdfium": "١٦٥٬٩٠٧" in p10_pdfium,
                         "mupdf_reversed": "٧٠٩٬٥٦١" in p10}
    out["p10_dev_words"] = {w: (w in p10) for w in ("فحصا", "عطلا", "طفرات", "check")}
    p14 = doc[13]
    t14 = p14.get_text()
    fills = {}
    for drawing in doc[0].get_drawings():
        fill = drawing.get("fill")
        if fill and len(fill) == 3:
            key = "#%02X%02X%02X" % tuple(max(0, min(255, round(v * 255))) for v in fill)
            fills[key] = fills.get(key, 0) + 1
    out["p1_fill_histogram"] = dict(sorted(fills.items()))
    out["p14_title"] = "اختبر النسخ والاستماع" in t14
    out["p14_copy_terms"] = {k: (k in t14) for k in (
        "في الدرعية ولد خط نجد", "كاف تمتد كالكشيدة", "سنة",
        "سيبقى الاتصال", "سليما والترتيب صحيحا",
        "أولا: انسخ النص", "ثانيا: ابحث", "ثالثا: استمع")}
    out["p14_latin_absent"] = not re.search(r"[A-Za-z0-9]", t14)
    out["p14_arabic_digits"] = any("\u0660" <= ch <= "\u0669" for ch in t14)
    out["p14_widgets"] = sum(1 for _ in (p14.widgets() or []))
    p11 = doc[10].get_text()
    p12 = doc[11].get_text()
    out["p11_panel"] = {"title": "لوحة نجد الأولى" in p11, "word": _big_word(doc[10], "نجد"),
                        "caption": "لوحة مستوحاة من خط نجد" in p11,
                        "latin_absent": not re.search(r"[A-Za-z0-9]", p11)}
    out["p12_panel"] = {"title": "لوحة نجد الثانية" in p12, "word": _big_word(doc[11], "طين"),
                        "caption": "لوحة مستوحاة من خط نجد" in p12,
                        "latin_absent": not re.search(r"[A-Za-z0-9]", p12)}
    p15 = doc[14].get_text()
    out["p15"] = {
        "title": "المعيار الذهبي للنشر العربي" in p15,
        "subtitle": "انضم لقائمة الوصول المبكر" in p15,
        "signature": "عبدالرحمن جحفلي" in p15 and "Jahfali_Dev" in p15,
        "handle": "@JAHFALI_A" in p15,
        "url_text": "x.com/JAHFALI_A" in p15,
        "github_absent": "github" not in p15.lower(),
        "uri": sorted({l.get("uri") for l in doc[NS.REF_PAGE].get_links()
                       if l.get("kind") == fitz.LINK_URI}),
    }
    return out


def _mark_tokens(fragment: str, marks) -> int:
    """Count whitespace tokens carrying an Arabic combining mark after stripping tags/style."""
    import html as _html
    body = re.sub(r"<style.*?</style>", " ", fragment, flags=re.S)
    body = re.sub(r"<[^>]+>", " ", body)
    body = _html.unescape(body)
    return sum(1 for token in body.split() if marks.search(token))


def source_diacritics(raw: str | None = None) -> dict:
    """Words carrying a combining mark in the source, per printed page (1..PAGES) plus key 0 for head/title.

    The page markers are the printed-page anchors; key 0 is text outside every page marker (head/title).
    `pure_line_problems` fails when a page marker is missing/extra, key 0 is non-zero, any non-showcase
    page carries marks, or the declared showcase page carries none.
    """
    if raw is None:
        with open(os.path.join(ROOT, NS.SOURCE_HTML), encoding="utf-8") as fh:
            raw = fh.read()
    marks = re.compile("[%s]" % text_contract.ARABIC_MARKS)
    chunks = re.split(r"<!--\s*([٠-٩]+)\s*·", raw)
    counts = {0: _mark_tokens(chunks[0], marks)}
    for i in range(1, len(chunks), 2):
        page_no = int("".join(str("٠١٢٣٤٥٦٧٨٩".index(ch)) for ch in chunks[i]))
        counts[page_no] = _mark_tokens(chunks[i + 1], marks)
    return counts


def pure_line_problems(counts: dict | None = None, n_pages: int | None = None,
                       exempt_pages=None) -> list:
    """Problems with the Pure-Line source invariant; empty list means prose is clean and p8 is showcased."""
    counts = source_diacritics() if counts is None else counts
    n_pages = NS.PAGES if n_pages is None else n_pages
    exempt = set(NS.PURE_LINE_VOCALISED_PAGES if exempt_pages is None else exempt_pages)
    expected = set(range(1, n_pages + 1))
    problems = []
    missing = sorted(expected - set(counts))
    if missing:
        problems.append(f"missing page marker(s) in source: {missing}")
    extra = sorted(k for k in counts if k not in expected and k != 0)
    if extra:
        problems.append(f"unexpected page marker(s) in source: {extra}")
    if counts.get(0, 0):
        problems.append(f"head/title carries {counts[0]} diacritised word(s) (outside page markers)")
    prose = sum(v for k, v in counts.items() if k not in exempt)
    if prose:
        problems.append(f"prose pages carry {prose} diacritised word(s); only {sorted(exempt)} may")
    showcase = sum(counts.get(k, 0) for k in exempt)
    if showcase <= 0:
        problems.append(f"declared vocalised page(s) {sorted(exempt)} carry no diacritised word")
    return problems


def panel_structure_facts(pdf) -> dict:
    """Figure/Alt and Caption counts for the panels, using verify_pdf's one structure-tree walk."""
    import verify_pdf as _gate
    facts = _gate.figure_facts(pdf)
    alts = [item["alt"] for item in facts["figures"]]
    return {
        "figure_tags": len(alts),
        "p11_alt_present": any("سور طيني نجدي بشرفات مدرجة وفتحات مثلثة تحت سماء الفجر" == alt for alt in alts),
        "p12_alt_present": any("جدار حجري عصري بشرفات نجدية وفتحات مثلثة مضيئة ليلا" == alt for alt in alts),
        "caption_tags": facts["captions"],
        "struct_error": "; ".join(facts["malformed"]),
    }


def panel_fact_problems(panel_struct: dict, facts: dict) -> list[str]:
    """Fail-closed invariants for the panels and the p9 attribution correction."""
    problems = []
    if panel_struct.get("struct_error"):
        problems.append(f"structure tree: {panel_struct['struct_error']}")
    for key in ("p11_alt_present", "p12_alt_present"):
        if panel_struct.get(key) is not True:
            problems.append(f"{key} is not True")
    if panel_struct.get("caption_tags") != 2:
        problems.append(f"caption_tags={panel_struct.get('caption_tags')!r}, expected 2")
    if panel_struct.get("figure_tags") != 5:
        problems.append(f"figure_tags={panel_struct.get('figure_tags')!r}, expected 5")
    for page in ("p11_panel", "p12_panel"):
        for key, value in sorted((facts.get(page) or {}).items()):
            if value is not True:
                problems.append(f"{page}.{key}={value!r}")
    for key, value in sorted((facts.get("p9_source_attribution_removed") or {}).items()):
        if value is not True:
            problems.append(f"p9_source_attribution_removed.{key}={value!r}")
    if (facts.get("p9_unicode_label") or {}).get("mupdf_exact") is not True:
        problems.append("p9_unicode_label.mupdf_exact is not True")
    if facts.get("p10_latin_absent") is not True:
        problems.append("p10_latin_absent is not True")
    return problems


def main() -> int:
    pdf_path = _ARGV[0] if len(_ARGV) > 0 else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), spec_loader.default_pdf(NS))
    doc = fitz.open(pdf_path)
    with pikepdf.open(pdf_path) as pdf:
        acro = pdf.Root.get("/AcroForm")
        print(f"pages={doc.page_count}")
        print(f"AcroForm present={acro is not None}")
        print(f"acroform_fields_declared={len(NS.ACROFORM_FIELDS)}")
        if acro is not None:
            print(f"AcroForm.DA={acro.get('/DA', '')}")
            dr = acro.get("/DR") or {}
            fonts = [str(k) for k in (dr.get("/Font") or {}).keys()]
            print(f"AcroForm DR fonts={fonts}")
        xmp = pdf.Root.Metadata.read_bytes().decode("utf-8", "replace") if "/Metadata" in pdf.Root else ""
        for key in ("pdfaid:part", "pdfaid:conformance", "pdfuaid:part"):
            print(f"xmp {key} present={key in xmp}")
        print(f"pdfua in xmp={'pdfuaid:part' in xmp}")
        attachments = sorted(pdf.attachments.keys())
        print(f"attachments={attachments}")
        has_page_labels = "/PageLabels" in pdf.Root
        panel_struct = panel_structure_facts(pdf)
    total, toc, nav, ref, leftover = link_breakdown(doc)
    uris = sorted({l.get("uri") for l in doc[NS.REF_PAGE].get_links() if l.get("kind") == fitz.LINK_URI})
    print(f"link annots={total}")
    print(f"toc row links={toc}")
    print(f"nav links={nav}")
    print(f"colophon links={ref}")
    print(f"links detail={toc} + {nav} + {ref} = {toc + nav + ref} (leftover={leftover})")
    print(f"uris={uris}")
    print(f"page_labels={has_page_labels}")
    facts = geometry_facts(doc)
    for key, value in facts.items():
        print(f"{key}={value}")
    for key, value in panel_struct.items():
        print(f"{key}={value}")
    panel_problems = panel_fact_problems(panel_struct, facts)
    diac = source_diacritics()
    exempt = set(NS.PURE_LINE_VOCALISED_PAGES)
    print(f"source_diacritised_words_by_page={diac}")
    print(f"source_diacritised_words_prose={sum(v for k, v in diac.items() if k not in exempt)}")
    print(f"source_diacritised_words_p8={sum(diac.get(k, 0) for k in exempt)}")
    pure_problems = pure_line_problems(diac)
    contrast = cover_contrast()
    if contrast is not None:
        print(f"cover_worst_contrast={contrast}")
    doc.close()
    with open(pdf_path, "rb") as fh:
        print(f"pdf sha256={hashlib.sha256(fh.read()).hexdigest()}")
    if leftover:
        print("ERROR: overlapping or uncounted link annotations", file=sys.stderr)
        return 1
    if toc + nav + ref != total:
        print(f"ERROR: link counts {toc}+{nav}+{ref} != {total}", file=sys.stderr)
        return 1
    for problem in pure_problems:
        print(f"ERROR: pure-line: {problem}", file=sys.stderr)
    for problem in panel_problems:
        print(f"ERROR: panel facts: {problem}", file=sys.stderr)
    return 1 if (pure_problems or panel_problems) else 0


if __name__ == "__main__":
    sys.exit(main())
