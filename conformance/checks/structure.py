"""The general structural checks — what the file is supposed to say, and what it is tagged as saying.

Every check returns `{"id", "status": pass|fail|na, "reason"}`. Three rules:

  · **A check that cannot read its input fails**, never passes by default (the pipeline's own rule).
  · **Text is compared as a word multiset, not as a sequence.** Attribution — *which* text is under *which*
    element — is this module's subject; *order* is the readers' metric (`order`, `exact`), and each reader is
    scored separately. A structure check that also demanded order would report the same defect twice, once
    without naming the reader that caused it.
  · **`n/a` carries its reason.** The model boundary applies only when our post-processing ran; on another
    engine's raw output it is `n/a` with that sentence, not a pass.

The anchors are the published ones: tagging and language are PDF/UA-1 requirements (Matterhorn 01, 09, 11,
14, 15), the font rules are Matterhorn 31-027 (ToUnicode) and 31-030 (`.notdef`), and the profile verdicts
come from veraPDF's own rule set at clause-testNumber granularity.
"""
import os
import re
import unicodedata
from collections import Counter

import pikepdf

from .. import pdfops
from ..adapters import fonts, html
from .. import outline
from . import mcid_text, verapdf as verapdf_mod
from . import metrics

HEADING_TAGS = {f"/H{i}": i for i in range(1, 7)}
BLOCK_TAGS = set(HEADING_TAGS) | {"/P", "/L", "/Table", "/Figure", "/Sect", "/Div"}
WRAPPERS = {"/NonStruct", "/Span", "/Link", "/Lbl", "/LBody", "/Annot", "/Form", "/Document", "/Part"}


class Node:
    __slots__ = ("tag", "page", "mcids", "children")

    def __init__(self, tag, page=None):
        self.tag, self.page, self.mcids, self.children = tag, page, [], []

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def text_slots(self):
        for page, mcid in self.mcids:
            yield page, mcid
        for child in self.children:
            yield from child.text_slots()


def read_tree(pdf) -> Node:
    """The structure tree as Nodes, with /Pg inherited and MCIDs resolved to (page, mcid)."""
    root = pdf.Root.get("/StructTreeRoot")
    if root is None:
        raise ValueError("no /StructTreeRoot")
    page_of = {page.objgen: i + 1 for i, page in enumerate(pdf.pages)}
    top = Node("/StructTreeRoot")

    def fill(node, elem, inherited_page):
        pg = elem.get("/Pg") or inherited_page
        page_no = page_of.get(pg.objgen) if pg is not None else None
        node.page = page_no
        k = elem.get("/K")
        if k is None:
            return
        items = list(k) if isinstance(k, pikepdf.Array) else [k]
        for item in items:
            if isinstance(item, int):
                node.mcids.append((page_no, int(item)))
            elif isinstance(item, pikepdf.Dictionary) and str(item.get("/Type")) == "/MCR":
                # a marked-content reference (Word, Acrobat): /MCID + /Pg, and no /S
                mref = item.get("/Pg") or pg
                mpage = page_of.get(mref.objgen) if mref is not None else page_no
                if item.get("/MCID") is not None:
                    node.mcids.append((mpage, int(item.get("/MCID"))))
            elif isinstance(item, pikepdf.Dictionary) and str(item.get("/Type")) == "/OBJR":
                continue                       # an object reference carries no text
            elif isinstance(item, pikepdf.Dictionary):
                tag = str(item.get("/S", ""))
                child = Node(tag)
                node.children.append(child)
                fill(child, item, pg)

    kids = root.get("/K")
    for item in (list(kids) if isinstance(kids, pikepdf.Array) else [kids]):
        if isinstance(item, pikepdf.Dictionary):
            tag = str(item.get("/S", ""))
            child = Node(tag)
            top.children.append(child)
            fill(child, item, None)
    return top


ARABIC = metrics.ARABIC
LATIN_OR_DIGIT = re.compile("[A-Za-z0-9]")


def _token(token: str) -> str:
    """One token of a LAYER text, in the order a comparison can use.

    NFKC first, so an Arabic presentation form reads as its base letter: the form itself is a defect of the
    layer, not a disagreement about which text is tagged, and it has its own check (`presentation-forms`).

    Then: the layer stores an RTL run in **visual** order (the glyphs are drawn right to left), so an
    RTL-only token is reversed before comparison. A token carrying Latin letters or digits is left alone —
    those are stored in reading order inside the run. This is a property of reading the *file*, never a
    normalization of a reader's output (readers are compared with `metrics.N` untouched).
    """
    # Invisible joiners are stripped FOR ATTRIBUTION ONLY: whether the producer inserted them is the separate
    # check `invisible-format`, and counting the same defect twice would hide which one it is. `exact` keeps
    # them (metrics.N is literal), so the product metric still prices them.
    token = metrics.ZERO_WIDTH.sub("", unicodedata.normalize("NFKC", token))
    if ARABIC.search(token) and not LATIN_OR_DIGIT.search(token):
        # sorted characters, not a reversal: a vocalised token stores its marks beside the base letter in an
        # order a naive reversal would corrupt (measured on «الْحَمْدُ»). Within one token the characters are
        # what attribution needs; the order of tokens and of characters is the readers' metric.
        return "".join(sorted(token))
    return token


def words_multi(text: str) -> Counter:
    """The word multiset of a layer text under `_token` — attribution, not order."""
    return Counter(_token(t) for t in metrics.N(text).split())


def same_words(a: str, b: str) -> bool:
    return words_multi(a) == words_multi(b)


def font_verdicts(scan: dict, gap_high: float = 0.0, inside_words_only: bool = False,
                  recovered: bool | None = None,
                  recovered_by_font: dict[str, bool] | None = None) -> list[dict]:
    """The ONE per-font ToUnicode rule, shared by the gate and the checker.

    · simple font, no /ToUnicode → declared (Matterhorn 31-027 allows it) **only** when its /Encoding is a
      standard one (WinAnsi/MacRoman/Standard) and carries no /Differences: the exception rests on the
      encoding or the glyph names naming every code, and this module does not verify a custom table.
    · composite font, no /ToUnicode → high: nothing names its codes
    · a map exists and misses codes → high when the missing SHARE is above `gap_high` **and** (when
      `inside_words_only`) at least one gap sits inside a word; a gap between words (a bullet, a tab) is a
      warning. The certificate gate passes `inside_words_only=False`: certifying a file means no gap at all.
    · a SYMBOL font (name, or every drawn code mapped into the PUA) is not a text defect: its codes ARE
      icons. Its PUA characters are noted, never raised.
    · PUA / U+FFFD / U+0000 / U+FEFF / drawn .notdef in a text font → high (Matterhorn 31-028 … 31-030)

    One rule with two parameters — the gate and the report must not grow two opinions.
    """
    out = []
    for key, row in sorted(scan["fonts"].items()):
        problems, warnings, notes = [], [], []
        family = row.get("family") or row.get("name") or ""
        pua, codes = row.get("pua", 0), row.get("codes", 0)
        symbol = bool(re.search(r"(?i)wingdings|webdings|symbol|zapfdingbats|marlett|dingbat", family)
                      or (pua and pua >= codes))
        # ONE status per font: the row's flags are evidence, `status` is the verdict. A synthetic row from a
        # older caller may omit `status`; derive it with the same precedence the scanner uses, never a
        # different order. The problems loop below still adds the surrogate/range/overlap evidence.
        status = row.get("status")
        if not status:
            if row.get("unparsable"):
                status = "unparsable"
            elif row.get("capped"):
                status = "capped"
            elif row.get("width_mismatch"):
                status = "width-mismatch"
            elif any("usecmap" in p for p in row.get("problems") or []):
                status = "usecmap"
            else:
                status = "ok"
        if status == "unparsable":
            problems.append("ToUnicode could not be parsed completely: "
                            + (row.get("problem") or "named parse problem"))
        elif status == "capped":
            problems.append(f"{row['capped']} bfrange(s) exceeded 65,536 codes and were capped")
        elif status == "width-mismatch":
            warnings.append("ToUnicode parsed, but its code width does not match the font: "
                            + (row.get("problem") or "named width mismatch")
                            + " — a conforming reader may ignore the map")
        # A non-fatal parser problem can still leave the map SHORT: a bfrange tail that overflows UTF-16, a
        # count that disagrees with the entries, an array with fewer destinations than codes. The old parser
        # threw on the first of these and the caller silently replaced the whole map with `{}`; this parser
        # keeps the valid entries, so the remaining defect must be named instead of disappearing into a
        # clean-looking font row. It is a warning (medium): the drawn codes were measured, and recovery is
        # handled by the one `recovered` rule.
        partial = [p for p in row.get("problems") or []
                   if "mapping stops there" in p or "count says" in p or "array has" in p]
        if partial:
            warnings.append("ToUnicode map is incomplete: " + "; ".join(partial)[:240]
                            + " — the mapped entries are used, the missing tail is not invented")
        # The parser's other non-fatal problems are NOT cosmetic: a lone UTF-16 surrogate is a destination
        # that cannot be shown (Matterhorn 31-029), a range wider than 256 codes is a range the spec bounds,
        # and an overlap means one entry was silently superseded. Each gets a named home; the parser's
        # `problems` list is the source, not a substring allowlist that can drift from it.
        for p in row.get("problems") or []:
            if "lone UTF-16 surrogate" in p:
                problems.append("ToUnicode destination problem: " + p)
            elif "wider than 256" in p:
                warnings.append("ToUnicode range problem: " + p + " — the later entries may be lost")
            elif "usecmap" in p.lower():
                warnings.append("ToUnicode map inherits an unresolved /UseCMap: " + p
                                + " — the local entries are used; the inherited map is not guessed")
            elif "overlapping mapping" in p:
                notes.append("ToUnicode note: " + p)
        if row.get("notdef"):
            problems.append(f"{row['notdef']} .notdef glyph(s) drawn")
        if not row["tounicode"]:
            if row["two_byte"]:
                problems.append("composite font drawn with no /ToUnicode")
            else:
                base = (row.get("encoding") or "").lstrip("/")
                standard = base in ("WinAnsiEncoding", "MacRomanEncoding", "StandardEncoding")
                if standard:
                    notes.append("simple font without /ToUnicode — Matterhorn 31-027: a standard encoding "
                                 f"({base}) names every code"
                                 + ("; its /Differences glyph names are not verified here" if
                                    row.get("encoding_differences") else "")
                                 + "; declared, not alarmed")
                elif not base and not row.get("encoding_differences"):
                    # No /Encoding at all: the font's built-in encoding applies, and this scan cannot verify
                    # it. Declared as a limitation (the same stance as the pre-existing report), not raised.
                    notes.append("simple font without /ToUnicode and no /Encoding — the built-in mapping is "
                                 "not verified here; declared as a limitation, not alarmed")
                else:
                    problems.append(
                        "simple font without /ToUnicode and "
                        + (f"encoding /{base}" if base else "no /Encoding")
                        + (" with /Differences" if row.get("encoding_differences") else "")
                        + " — the mapping is not verifiable; 31-027 rests on a standard encoding")
        ratio = (row.get("missing_unicode", 0) / codes) if codes else 0.0
        if row.get("missing_unicode") and row["tounicode"]:
            detail = _gap_detail(row)
            text = f"{row['missing_unicode']} of {codes} drawn codes have no Unicode value{detail}"
            over = ratio > gap_high
            inside = bool(row.get("missing_in_word", 0))
            empty_map = bool(codes) and row.get("missing_unicode", 0) >= codes
            if over and (inside or empty_map or not inside_words_only):
                problems.append(text)
            else:
                warnings.append(text + (" (between words: a bullet/tab, not a broken word)"
                                        if not inside else ""))
        if pua:
            if symbol:
                notes.append(f"symbol font: {pua} icon code(s) in the private use area — not text")
            else:
                problems.append(f"{pua} mapped character(s) in the private use area")
        if row.get("replacement"):
            problems.append(f"{row['replacement']} mapped character(s) to U+FFFD")
        if row.get("zero_value"):
            problems.append(f"{row['zero_value']} mapped character(s) to U+0000 (Matterhorn 31-028)")
        if row.get("bom"):
            problems.append(f"{row['bom']} mapped character(s) to U+FEFF/U+FFFE (Matterhorn 31-029)")
        empty_mapping = (not row["tounicode"]) or bool(row["tounicode"] and codes
                                                      and row.get("missing_unicode", 0) >= codes)
        level = "high" if problems else ("medium" if warnings else None)
        # The owner's P1 (2026-11-23): an empty map is a structural fact, not a verdict. Two files carried the
        # same empty map and opposite realities — readers inferred the letters from the embedded font in one,
        # and returned lexically nonexistent words in the other. When the caller measured that the readers
        # RECOVER the text (lexical validity), the empty map is a declared warning: a reader that does not
        # infer from the font will still copy nothing. The certificate gate passes recovered=None and keeps
        # the strict rule (it has the truth text; the report has only readings).
        rec = recovered_by_font.get(key, recovered) if recovered_by_font else recovered
        if rec is True and level == "high" and empty_mapping and all(
                ("/ToUnicode" in p or "no Unicode value" in p) for p in problems):
            warnings.extend(problems)
            problems = []
            warnings.append("readers recover the text from the embedded font (lexical validity) — declared, "
                            "not raised; a reader that does not infer letters from the font will copy nothing")
            level = "medium"
        out.append({"key": key, "name": row["family"] or row["name"], "family": row["family"],
                    "subtype": row["subtype"], "embedded": row["embedded"],
                    "tounicode": row["tounicode"], "two_byte": row["two_byte"], "codes": codes,
                    "encoding": row.get("encoding", ""),
                    "encoding_differences": row.get("encoding_differences", False),
                    "missing_unicode": row.get("missing_unicode", 0),
                    "missing_in_word": row.get("missing_in_word", 0), "gap_ratio": round(ratio, 4),
                    "missing_examples": _gap_codes(row),
                    "notdef": row["notdef"], "pua": pua, "replacement": row["replacement"],
                    "zero_value": row["zero_value"], "bom": row["bom"], "symbol": symbol,
                    "unparsable": bool(row.get("unparsable")), "capped": int(row.get("capped") or 0),
                    "width_mismatch": bool(row.get("width_mismatch")), "status": status,
                    "level": level,
                    "problems": problems, "warnings": warnings, "note": " · ".join(notes) or None})
    return out


def _gap_codes(row: dict, limit: int = 5) -> list[str]:
    names = row.get("glyph_names") or {}
    codes = row.get("missing_codes") or {}
    top = sorted(codes.items(), key=lambda kv: -kv[1])[:limit]
    return [f"0x{int(c):02X}" + (f" ({names[c]})" if c in names else "") for c, _ in top]


def _gap_detail(row: dict) -> str:
    codes = _gap_codes(row, 4)
    return f" [{', '.join(codes)}]" if codes else ""


def layer_seq(text: str) -> list[str]:
    """The tokens of a LAYER text in reading order — a run stored in visual order is reversed as a sequence.

    Only a layer is reversed; the truth is already logical, and reversing both sides would cancel the very
    difference the check exists to see (measured: the heading check failed on a clean file because of it).
    A run carrying Latin or digits is left alone: its order is the readers' metric, not this module's. Per-token
    characters are sorted in `_token`, so a vocalised token whose marks sit beside the base letter survives.
    """
    norm = metrics.N(text)
    tokens = [_token(t) for t in norm.split()]
    if norm and not LATIN_OR_DIGIT.search(norm):
        tokens = list(reversed(tokens))
    return tokens


def truth_seq(text: str) -> list[str]:
    return [_token(t) for t in metrics.N(text).split()]


def same_sequence(got_layer: str, want_truth: str) -> bool:
    return layer_seq(got_layer) == truth_seq(want_truth)


def _block_tags(case: dict) -> list[str]:
    out = []
    for block in case["blocks"]:
        if block["type"] == "heading":
            out.append(f"/H{block['level']}")
        elif block["type"] == "paragraph":
            out.append("/P")
        elif block["type"] == "list":
            out.append("/L")
        elif block["type"] == "table":
            out.append("/Table")
    return out


def _collapse(tags: list[str]) -> list[str]:
    out = []
    for t in tags:
        if not out or out[-1] != t:
            out.append(t)
    return out


def _case_cells(block: dict) -> list[list[str]]:
    header = block["header"]
    rows = [header] if header and not isinstance(header[0], list) else list(header)
    return [list(map(str, r)) for r in rows] + [list(map(str, r)) for r in block["rows"]]


def a3b_target(producer: dict, pdf_path: str) -> str:
    """The file that may be judged for PDF/A-3b — never a file the producer did not declare.

    An engine that cannot put PDF/UA-1 and PDF/A-3b in one file writes two, and the claim lives in the second
    one (WeasyPrint: `<id>.a3b.pdf`). Judging the UA-1 file for A-3b reported 60/60 failures on files veraPDF
    passes. But a path alone is not a claim: it is honoured ONLY when the producer also declares the second
    file by name, so a certificate cannot be handed a different document than the one it names.
    """
    second = (producer or {}).get("a3b_path")
    if not second:
        return pdf_path
    declared = (producer.get("variants") or {}).get("also")
    named = producer.get("second_file")
    if declared != "pdf/a-3b" or not named or os.path.basename(second) != named:
        raise ValueError(
            "a3b_path without a declared second file — refusing to judge a document the producer did not name "
            f"(declared also={declared!r}, second_file={named!r})")
    if not os.path.exists(second):
        raise ValueError(f"a3b_path {second!r} does not exist — a missing second file is a failed claim, not a pass")
    return second


def file_checks(pdf, pdf_path: str, scan: dict, producer: dict | None = None,
                honour_second_file: bool = True) -> tuple[list[dict], Node | None]:
    """The half of `evaluate` that needs only the file — and therefore also applies to a free text.

    `pdf` is an OPEN pikepdf document (one parse per certificate), `scan` is `mcid_text.scan` of the same
    file. Returns the checks and the structure tree (or None) so `evaluate` can continue with the case-only
    checks without reading the tree twice. `evaluate` and the checker's reference mode both call THIS
    function: a check that exists in two places can disagree with itself.

    What is here: tagging, language, the house key, every-character-tagged, fonts drawn, .notdef,
    invisible format characters, presentation forms, ToUnicode coverage, and the two numeral rules.
    What is not: anything that compares the file to a document's expected text (headings, tables, block
    order, outline, the case's font family) — those need a case and stay in `evaluate`.
    """
    checks: list[dict] = []

    def add(cid: str, ok: bool | None, reason: str) -> None:
        checks.append({"id": cid, "status": "na" if ok is None else ("pass" if ok else "fail"), "reason": reason})

    # Joined with a NEWLINE: MCID boundaries are line/element boundaries, and gluing them with "" merges the
    # last word of one element with the first of the next (measured: «ةمدقملوألا»). N collapses it to a space.
    file_text = "\n".join(scan["text"].values())

    mark = pdf.Root.get("/MarkInfo")
    marked = bool(mark is not None and mark.get("/Marked") is True)
    add("markinfo", marked, "/MarkInfo /Marked true" if marked else "no /MarkInfo with /Marked true")
    lang = str(pdf.Root.get("/Lang", "")).strip("()")
    add("lang", lang.lower().startswith("ar"), f"/Lang {lang!r}" if lang else "no /Lang")

    # --- no house key in the delivered file ---------------------------------------------------------
    # PDF/A does not forbid private data and no validator judges it (TechNote 0010, A009: Annex E is
    # outside ISO 19005's scope), so a leaked `/PL*` key has to fail HERE — the gate that issues the
    # certificate — not only in the document-specific gate. A file whose objects cannot be read is a
    # FAIL, never a pass by default.
    try:
        keys = pdfops.private_keys(pdf)
        if honour_second_file and (producer or {}).get("a3b_path"):
            # A bake-off may judge the A-3b claim on a second file; the key rule follows the claim.
            # An undeclared or missing second file is refused by the veraPDF check, by name.
            try:
                second = a3b_target(producer, pdf_path)
            except ValueError:
                second = None
            if second and os.path.realpath(second) != os.path.realpath(pdf_path):
                with pikepdf.open(second) as second_pdf:
                    keys += [f"{os.path.basename(second)}: {k}" for k in pdfops.private_keys(second_pdf)]
        add("private-keys", not keys, ", ".join(keys[:6]) or "no /PL* key in the object graph")
    except Exception as exc:
        add("private-keys", False, f"cannot read the objects: {exc}")

    try:
        tree = read_tree(pdf)
    except ValueError as exc:
        add("tagged", False, str(exc))
        tree = None
    else:
        add("tagged", True, "structure tree present and readable")

    # --- every character is tagged (no text outside any MCID) ---------------------------------------
    # TXT-7: a show inside `/Artifact` with `/Type /Pagination` is marked content the standard names — it
    # carries no MCID but it is not loose text, so it is accepted here. A bare `/Artifact` (no `/Type`) and
    # a show outside any sequence have no such standing: the scan carries them in `untagged_text`, and they
    # fail. (A scan made before `untagged_text` existed falls back to the old count.)
    if "untagged_text" in scan:
        untagged = scan["untagged_text"]
    else:
        untagged = {k: v for k, v in scan["text"].items() if k[1] < 0}
    untagged_words = sum(len(metrics.N(v).split()) for v in untagged.values())
    add("all-text-tagged", untagged_words == 0,
        "every text show carries an MCID (or is /Artifact /Pagination)" if untagged_words == 0 else
        f"{untagged_words} word(s) sit outside every marked-content sequence")

    add("notdef", scan["notdef"] == 0,
        "no glyph 0 drawn" if scan["notdef"] == 0 else f"{scan['notdef']} .notdef glyph(s) drawn")
    # Invisible format characters are judged on THE TEXT AS READ: a closed marked-content scope carrying
    # /ActualText contributes the value, not the glyph text drawn inside it (PDF 32000-1 §14.9.4 — the
    # text-layer repair wraps the hoisted marks in `/Span /ActualText <FEFF0009>`, and the readers copy the
    # value, not the U+200B the drawn mark glyphs decode to). Three cases still fail, by name in the reason:
    # a hidden character outside any /ActualText scope; a hidden character inside the value itself; and a
    # scope never closed in the content (it would replace only part of its drawn text).
    if "text_read" in scan:
        read_text = "\n".join(scan["text_read"].values())
    else:                                       # a scan built by hand before this reading existed
        read_text = file_text
    act = scan.get("actualtext") or {}
    invisible = sum(1 for ch in read_text if 0x200B <= ord(ch) <= 0x200D or ord(ch) == 0x2060)
    unclosed = int(act.get("unclosed") or 0)
    if invisible == 0 and not unclosed:
        add("invisible-format", True,
            "no invisible joiner in the text as read (an /ActualText scope is read by its value)")
    else:
        inside = min(invisible, int(act.get("hidden_in_values") or 0))
        outside = invisible - inside
        bits = []
        if invisible:
            bits.append(f"{invisible} U+200B/200C/200D/2060 in the text as read — {outside} outside any "
                        f"/ActualText scope, {inside} inside an /ActualText value")
        if unclosed:
            bits.append(f"{unclosed} /ActualText scope(s) not closed when the content ends — it covers only "
                        f"part of the drawn text")
        add("invisible-format", False, " · ".join(bits))
    core = metrics.PRESENTATION_FORM
    forms = sum(1 for ch in file_text
                if core[0] <= ord(ch) <= core[1] or core[2] <= ord(ch) <= core[3])
    add("presentation-forms", forms == 0,
        "no presentation form in the text layer" if forms == 0 else
        f"{forms} presentation-form character(s) in the layer — a reader that trusts the CMap shows a glyph "
        f"name, not a letter")
    verdicts = font_verdicts(scan, 0.0)
    bad_fonts = [v for v in verdicts if v["level"] == "high"]
    add("tounicode-coverage", not bad_fonts,
        "every drawn code has a Unicode value" if not bad_fonts else
        f"{len(bad_fonts)} font(s) with an unreadable code: " +
        " · ".join(f"{v['name']}: {v['problems'][0]}" for v in bad_fonts[:3]))

    # --- numerals: one system per number, and never the Persian one ---------------------------------
    # Owner decision (19 Nov 2026): Western digits default; Arabic-Indic (٠-٩) is an explicit per-document
    # choice; identifiers stay Western. The gate can judge the two universal rules without knowing the
    # choice: a Persian digit (۰-۹) is never an Arabic document's digit, and one number never mixes the
    # systems. Separator STYLE (Arabic ٬/٫ vs ASCII ,/.) is not mixed here — the owner's decision names
    # numerals and identifiers, not separators; the corpus case `num-ids-latn-in-arab` covers identifiers.
    persian = persian_digits(file_text)
    add("numerals-persian", bool(file_text) and not persian,
        "no text layer to read" if not file_text else
        ("no U+06F0–U+06F9 digit in the layer" if not persian else
         f"{len(persian)} Persian digit(s) in the layer — an ar file uses ٠-٩ or 0-9, never ۰-۹"))
    mixed = mixed_numbers(file_text)
    add("numerals-mixed", bool(file_text) and not mixed,
        "no text layer to read" if not file_text else
        ("no number mixes digit systems" if not mixed else
         f"{len(mixed)} number(s) mix digit systems: " + ", ".join(mixed[:4])))

    # --- the declared model, read from the same open file (one parse per certificate) ---------------
    if (producer or {}).get("postprocess"):
        problems = pdfops.model_boundary(pdf)
        add("model-boundary", not problems, "; ".join(problems[:3]) or "inside the declared model")
    else:
        add("model-boundary", None, "n/a — our post-processing did not run, and the boundary is its guard")

    return checks, tree


def evaluate(pdf_path: str, case: dict, producer: dict, run_verapdf: bool = True,
             honour_second_file: bool = True, scan: dict | None = None) -> list[dict]:
    checks: list[dict] = []

    def add(cid: str, ok: bool | None, reason: str) -> None:
        checks.append({"id": cid, "status": "na" if ok is None else ("pass" if ok else "fail"), "reason": reason})

    # One parse per certificate: `certify` passes the scan it already made for the metrics. A second scan of
    # the same file is how two blocks of one certificate start disagreeing.
    scan = scan if scan is not None else mcid_text.scan(pdf_path)
    file_text = "\n".join(scan["text"].values())

    with pikepdf.open(pdf_path) as pdf:
        file_part, tree = file_checks(pdf, pdf_path, scan, producer, honour_second_file)
        checks.extend(file_part)
        nodes = list(tree.walk()) if tree is not None else []

        # --- the tagged words are the case's words (attribution, not order) -------------------------
        want_text = _truth_text(case)
        ok_text = same_words(file_text, want_text)
        add("tagged-text", ok_text,
            f"{len(metrics.N(file_text).split())} tagged words match the case" if ok_text else
            f"tagged words differ: missing {_missing(file_text, want_text)[:60]} · "
            f"extra {_extra(file_text, want_text)[:60]}")

        # --- headings: one element per heading, same level, same words ------------------------------
        heads = [n for n in nodes if n.tag in HEADING_TAGS]
        want_heads = [(b["level"], b["text"]) for b in case["blocks"] if b["type"] == "heading"]
        got_levels = [HEADING_TAGS[n.tag] for n in heads]
        got_texts = [_node_text(n, scan) for n in heads]
        levels_ok = got_levels == [lvl for lvl, _ in want_heads]
        text_ok = len(got_texts) == len(want_heads) and all(
            same_sequence(g, w) for g, (_, w) in zip(got_texts, want_heads))
        add("headings", levels_ok and text_ok,
            f"{len(heads)} heading element(s), levels {got_levels}"
            + ("" if levels_ok else f" — the case declares {[lvl for lvl, _ in want_heads]}")
            + ("" if text_ok else " — heading text does not match the case"))

        # --- tables: Table > TR > (TH…|TD…), same shape and same cells -------------------------------
        tables = [n for n in nodes if n.tag == "/Table"]
        want_tables = [b for b in case["blocks"] if b["type"] == "table"]
        table_problems = []
        if len(tables) != len(want_tables):
            table_problems.append(f"{len(tables)} /Table element(s) for {len(want_tables)} table(s) in the case")
        for k, (node, block) in enumerate(zip(tables, want_tables)):
            cells = _case_cells(block)
            rows = [c for c in node.children if c.tag == "/TR"]
            if len(rows) != len(cells):
                table_problems.append(f"table {k+1}: {len(rows)} TR for {len(cells)} rows")
                continue
            for r, (row, want) in enumerate(zip(rows, cells)):
                cs = [c for c in row.children if c.tag in ("/TH", "/TD")]
                if len(cs) != len(want):
                    table_problems.append(f"table {k+1} row {r+1}: {len(cs)} cells for {len(want)}")
                    continue
                if r < _header_rows(block) and any(c.tag != "/TH" for c in cs):
                    table_problems.append(f"table {k+1} row {r+1}: header cells not /TH")
                texts = [_node_text(c, scan) for c in cs]
                if not all(same_sequence(t, w) for t, w in zip(texts, want)):
                    table_problems.append(f"table {k+1} row {r+1}: cell text differs from the case")
        add("tables", not table_problems, "; ".join(table_problems[:3]) or
            f"{len(tables)} table(s) · TR/TH/TD match the case cell by cell")

        # --- block order: the document's own children follow the case's blocks -----------------------
        expected = _block_tags(case)
        top = [c for c in (tree.children if tree is not None else [])]
        doc = next((c for c in top if c.tag == "/Document"), None)
        seq = [n.tag for n in (doc.children if doc is not None else top) if n.tag in BLOCK_TAGS]
        add("block-order", seq == expected,
            f"top-level tags {seq}" + ("" if seq == expected else f" — the case declares {expected}"))

        # --- fonts: embedded, named ToUnicode, and only the family the case declares ----------------
        declared = _family(case["font"])
        # The declared last-resort face is allowed to draw what the case family cannot (U+20C1 is in neither
        # corpus font). It is named in fonts.FONTS, pinned by sha256 and OFL — an embedded family outside
        # {case family, declared fallback} is still a failure, which is the point of this check.
        def norm(x: str) -> str:
            return "".join(ch for ch in (x or "").lower() if ch.isalnum())

        allowed = {norm(declared), norm(fonts.FONTS["riyal"]["family"])}
        verdicts = {v["key"]: v for v in font_verdicts(scan, 0.0)}
        bad_fonts = []
        for name, info in scan["fonts"].items():
            if not info["embedded"]:
                bad_fonts.append(f"{info['family'] or name}: not embedded")
            # The Matterhorn 31-027 exception is OWNED by font_verdicts: a simple font with no /ToUnicode is
            # level None there and passes here; a composite one, or a map with gaps, is high and fails. The
            # gate consumes that verdict instead of restating the rule.
            v = verdicts.get(name) or {}
            if v.get("level") == "high" and (not v.get("tounicode") or v.get("missing_unicode")):
                bad_fonts.append(f"{info['family'] or name}: {v['problems'][0]}")
            if not any(norm(info["family"]).startswith(a) for a in allowed if a):
                bad_fonts.append(f"{info['family'] or name}: not the case's font ({declared}) nor the declared "
                                 f"fallback")
        add("fonts", not bad_fonts, "; ".join(sorted(set(bad_fonts))[:4]) or
            f"{len(scan['fonts'])} font(s) used for text, all embedded; every composite font has /ToUnicode")

        # --- the outline says what the headings say -------------------------------------------------
        # Read with pikepdf (`conformance/outline.py`), not PyMuPDF: the AGPL engine is an optional extra and
        # nothing on the checker's path may depend on it. A malformed outline is a failed check with its reason,
        # not an exception that kills the certificate.
        try:
            # `pdf` is the document already open above: one parse per certificate, and the outline is read from
            # the same object every other check judges.
            toc = [(level, unicodedata.normalize("NFC", title)) for level, title in outline.entries(pdf)]
            outline_error = None
        except outline.OutlineError as exc:
            toc, outline_error = [], str(exc)
        want_toc = [(lvl, unicodedata.normalize("NFC", t)) for lvl, t in html.outline(case)]
        ok_toc = outline_error is None and len(toc) == len(want_toc) and all(
            int(entry[0]) == lvl and metrics.N(entry[1]) == metrics.N(text)
            for entry, (lvl, text) in zip(toc, want_toc))
        add("outline", ok_toc, (f"the outline could not be read: {outline_error}" if outline_error else
                                f"{len(toc)} entr(y/ies)") + ("" if ok_toc else
            f" — the case declares {[(l, t[:16]) for l, t in want_toc]}"))

    if run_verapdf:
        # A CERTIFICATE judges the file it names: `certificate.py` passes honour_second_file=False, so the A-3b
        # claim can never be satisfied by a different document than the certified one.
        a3b_path = a3b_target(producer or {}, pdf_path) if honour_second_file else pdf_path
        for flavour, cid in (("ua1", "verapdf-ua1"), ("3b", "verapdf-pdfa3b")):
            target = a3b_path if flavour == "3b" else pdf_path
            try:
                fails = verapdf_mod.failing(target, flavour)
            except Exception as exc:
                add(cid, False, f"veraPDF could not judge the file: {type(exc).__name__}: {exc}")
                continue
            add(cid, not fails, "no failing rule" if not fails else
                f"{len(fails)} failing rule(s): " + ", ".join(k for k, _ in fails[:6]))

    return checks


def _family(key: str) -> str:
    from ..adapters import fonts
    return fonts.family(key)


def _header_rows(block: dict) -> int:
    header = block["header"]
    return 1 if (header and not isinstance(header[0], list)) else len(header)


def _truth_text(case: dict) -> str:
    from ..corpus.truth import truth
    return truth(case)


def _node_text(node: Node, scan: dict) -> str:
    return "".join(scan["text"].get(slot, "") for slot in node.text_slots())


def _missing(got: str, want: str) -> str:
    return repr(" ".join((words_multi(want) - words_multi(got)).elements()))


def _extra(got: str, want: str) -> str:
    return repr(" ".join((words_multi(got) - words_multi(want)).elements()))


# A number, as the gate reads it: digits plus the separators that bind one number together (ASCII and Arabic
# decimal/thousands marks). A hyphen, slash or space ends the token: `2026-11-19` is three numbers, and a phone
# written with spaces is several — judging those as one number would invent a rule the owner did not set.
_NUMERAL_TOKEN = re.compile(
    r"[0-9\u0660-\u0669\u06F0-\u06F9]+(?:[.,\u066B\u066C][0-9\u0660-\u0669\u06F0-\u06F9]+)*")


def _digit_system(ch: str) -> str:
    o = ord(ch)
    if o < 0x80:
        return "ascii"
    if 0x0660 <= o <= 0x0669:
        return "arab"
    return "persian"


def mixed_numbers(text: str) -> list[str]:
    """Tokens whose digits come from more than one **displayed** system: ASCII and Arabic-Indic.

    Persian digits are excluded on purpose: `numerals-persian` owns them, and one defect must not be reported
    twice (the module's own rule). A Persian+ASCII token fails `numerals-persian` alone.
    """
    out = []
    for m in _NUMERAL_TOKEN.finditer(text):
        systems = {_digit_system(ch) for ch in m.group() if ch.isdigit()} & {"ascii", "arab"}
        if len(systems) > 1:
            out.append(m.group())
    return out


def persian_digits(text: str) -> list[str]:
    """The Persian digits (U+06F0–U+06F9) in a text.

    One rule, one function: the gate (`evaluate`), the checker's blind mode and any future consumer read the
    same predicate, so a document cannot pass one and fail the other on the same characters.
    """
    return [ch for ch in (text or "") if 0x06F0 <= ord(ch) <= 0x06F9]
