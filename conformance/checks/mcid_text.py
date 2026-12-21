"""What each marked-content sequence says — and what the fonts that draw it are.

Why this exists, measured: pdfplumber/pdfminer expose `mcid` per character, but the value is lost as soon as
Chrome nests a `/Span` inside a `/P` — the inner `EMC` resets the extractor's single `cur_mcid` slot, so
almost every character in our files comes back with `mcid=None` while the structure tree lists an MCID for
every leaf. Fixing a third-party library's stack is not our job; reading the content stream with a stack is.

The decoder is **not** new: `fix_text_layer.parse_tu` is the repository's ToUnicode reader, already used to
rebuild the layer. Reusing it here is deliberate — a second CMap parser would be a second opinion that can
drift. The risk that one reader hides a defect in both places is answered by a planted mutation (a character
changed in one heading's ToUnicode must be caught) and by never comparing this text against the pipeline's
own output: the comparison is against the case's truth.

Handled: inline `BDC` dictionaries, named property lists (`/Resources /Properties`), bare `BMC`, `Do` into
Form XObjects with their own resources, and `'` / `"` line moves. Code 0 in an Identity-H font is glyph 0 —
`.notdef` — and is counted, never silently decoded.
"""
import os
import sys

import pikepdf

from conformance.cmap import parse_tu_report
from conformance import pdfops

TEXT_OPS = {"Tj", "TJ", "'", '"'}
# The four invisible format characters the file-level check `invisible-format` names (U+200B, U+200C, U+200D,
# U+2060). Counted here only to split the as-read text: inside an /ActualText value vs outside any scope.
ZW_CHARS = "\u200b\u200c\u200d\u2060"


class _Font:
    """code -> text for one font resource. Type0 uses two-byte codes; anything else, one byte."""

    def __init__(self, name: str, font):
        self.name = name
        self.two_byte = str(font.get("/Subtype")) == "/Type0"
        self.subtype = str(font.get("/Subtype"))
        desc = font.get("/FontDescriptor")
        if desc is None and self.two_byte:
            try:                                   # a Type0 font keeps its descriptor on the descendant
                desc = font["/DescendantFonts"][0].get("/FontDescriptor")
            except Exception:
                desc = None
        self.family = ""
        self.embedded = False
        try:
            if desc is not None:
                self.family = str(desc.get("/FontName", "")).lstrip("/").split("+")[-1]
                self.embedded = any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3"))
            if self.subtype == "/Type3":
                self.embedded = True        # the glyph procedures ARE the font: nothing external to embed
            base = str(font.get("/BaseFont", "")).lstrip("/")
            self.family = self.family or base.split("+")[-1]
        except Exception:
            pass
        tu = font.get("/ToUnicode")
        self.has_tounicode = tu is not None
        # The simple-font exception (Matterhorn 31-027) rests on the ENCODING carrying the mapping, so the
        # encoding has to be read: a custom /Differences or a non-standard base is not verifiable here.
        self.encoding = ""
        self.encoding_differences = False
        self.glyph_names = {}
        try:
            enc = font.get("/Encoding")
            if enc is not None:
                if hasattr(enc, "get"):
                    self.encoding = str(enc.get("/BaseEncoding", "") or "")
                    diffs = enc.get("/Differences")
                    if diffs is not None:
                        self.encoding_differences = True
                        code = 0
                        for item in diffs:
                            if isinstance(item, (int, float)):
                                code = int(item)
                            else:
                                self.glyph_names[code] = str(item).lstrip("/")
                                code += 1
                else:
                    self.encoding = str(enc)
        except Exception:
            self.encoding = ""
        self.map = {}
        self.unparsable = False
        self.width_mismatch = False
        self.capped = 0
        self.problem = ""
        self.problems = []
        self.status = "ok"
        if tu is not None:
            try:
                report = parse_tu_report(tu.read_bytes().decode("latin-1"))
                self.map = report["map"]
                self.capped = int(report.get("capped") or 0)
                self.problems = list(report.get("problems") or [])
                # The source codes must be as wide as the font's codes: `<41>` and `<0041>` are different
                # code spaces, and a map written for one cannot name the other. The codespace range says the
                # same thing from the other side; both are checked because either can be wrong alone. A
                # mismatch is a CONFORMANCE warning, not an unparsable map: the entries can still be usable
                # (a 2-byte codespace declaration over 1-byte keys was measured on a real owner file), so the
                # signal is medium, not the high of a parse failure.
                expected_bytes = 2 if self.two_byte else 1
                widths = set(report.get("src_widths") or [])
                codespace = set(report.get("codespace_widths") or [])
                # `/UseCMap` is legal inheritance the parser does not resolve. The strict writer wrapper still
                # refuses it (it cannot rebuild the inherited map), but the CHECKER must not call a conforming
                # file high: the local entries are used and the inheritance is named as a medium limitation.
                usecmap_only = bool(self.problems) and all("usecmap" in p for p in self.problems)
                if report.get("unparsable") and not usecmap_only:
                    self.unparsable = True
                    self.problem = "; ".join(report.get("problems") or [])[:300]
                elif widths and any(w != expected_bytes for w in widths):
                    self.width_mismatch = True
                    self.problem = (f"ToUnicode source codes are {sorted(widths)} byte(s); "
                                    f"the font uses {expected_bytes}")
                elif codespace and expected_bytes not in codespace:
                    self.width_mismatch = True
                    self.problem = (f"ToUnicode codespace is {sorted(codespace)} byte(s); "
                                    f"the font uses {expected_bytes}")
                elif usecmap_only:
                    self.problem = "; ".join(self.problems)[:300]
            except Exception as exc:
                # A /ToUnicode that is not a stream, or a stream that cannot be read: a named defect, never
                # the silent `{}` that made every code look unmapped and every report look the same.
                self.unparsable = True
                self.problem = f"ToUnicode could not be read: {type(exc).__name__}"
                self.map = {}
        # ONE status per font: the booleans above are the evidence, the status is the verdict the report
        # and `structure.font_verdicts` consume. The precedence is explicit; a fifth flag cannot invent a
        # new severity by being checked in a different order.
        if self.unparsable:
            self.status = "unparsable"
        elif self.capped:
            self.status = "capped"
        elif self.width_mismatch:
            self.status = "width-mismatch"
        elif self.problems and all("usecmap" in p for p in self.problems):
            self.status = "usecmap"

    def decode(self, raw: bytes) -> tuple[str, dict]:
        """(text, counts) — `counts` is per DRAWING of this string, keyed for aggregation.

        A code with no entry decodes to '' and is never invented — the count is what the font check
        reports. The mapped value is inspected character by character: a valid CMap can still map a code to
        the private use area (a glyph name, not a letter), to U+FFFD, to U+0000 (Matterhorn 31-028) or to
        U+FEFF/U+FFFE (31-029), and the reader then shows exactly that. Counting them here is the only place
        that sees the mapping itself rather than a reader's interpretation of it.
        """
        width = 2 if self.two_byte else 1
        out = []
        counts: dict = {"codes": 0, "notdef": 0, "missing_unicode": 0, "pua": 0, "replacement": 0,
                        "zero_value": 0, "bom": 0, "missing_in_word": 0}
        counts["missing_codes"] = {}
        codes = [int.from_bytes(raw[i:i + width], "big") for i in range(0, len(raw) - width + 1, width)]
        for idx, code in enumerate(codes):
            counts["codes"] += 1
            if code == 0:
                counts["notdef"] += 1
                continue
            if code not in self.map:
                counts["missing_unicode"] += 1
                counts["missing_codes"][code] = counts["missing_codes"].get(code, 0) + 1
                # A gap INSIDE a word destroys the word; a gap between words (a bullet, a tab, a rule) does
                # not. The neighbours are read from the same string: previous decoded character, and the
                # first character of the next code's mapping.
                prev = out[-1][-1] if out and out[-1] else ""
                nxt = ""
                if idx + 1 < len(codes):
                    nxt = (self.map.get(codes[idx + 1]) or "")[:1]
                if prev.isalpha() and nxt.isalpha():
                    counts["missing_in_word"] += 1
                continue
            value = self.map[code]
            out.append(value)
            for ch in value:
                cp = ord(ch)
                if 0xE000 <= cp <= 0xF8FF:
                    counts["pua"] += 1
                elif cp == 0xFFFD:
                    counts["replacement"] += 1
                elif cp == 0:
                    counts["zero_value"] += 1
                elif cp in (0xFEFF, 0xFFFE):
                    counts["bom"] += 1
        return "".join(out), counts


def _string_bytes(obj) -> bytes:
    try:
        return obj.read_bytes()
    except Exception:
        pass
    try:
        return bytes(obj)
    except Exception:
        return b""


def _fonts(resources) -> dict:
    out = {}
    try:
        for name, font in (resources or {}).get("/Font", {}).items():
            out[str(name)] = _Font(str(name), font)
    except Exception:
        pass
    return out


def _walk(instructions, resources, page_no, out: dict, stats: dict, depth=0, props=None, pag=None,
          blocks=None, untagged=None, nesting=None, ctx=None, read=None, act=None):
    fonts = _fonts(resources)
    font = None
    # [MCID or None, /Artifact kind or None, text buffer or None, opened inside marked text,
    #  /ActualText of this scope or None, the MCID the scope actually covers (set by its shows)]
    frames: list = []
    outer_marked = bool(ctx and ctx.get("marked"))
    outer_artifact = bool(ctx and ctx.get("artifact"))
    outer_pagination = bool(ctx and ctx.get("pagination"))
    outer_actual = ctx.get("actual") if ctx else None
    for ins in instructions:
        op, operands = str(ins.operator), ins.operands
        if op == "Tf" and operands:
            font = fonts.get(str(operands[0]))
        elif op in ("BMC", "BDC"):
            mcid = None
            kind = None
            actual = None
            if op == "BDC" and len(operands) > 1:
                d = operands[1]
                if isinstance(d, str) and props:
                    d = props.get(d)
                if hasattr(d, "get"):
                    try:
                        mcid = int(d.get("/MCID")) if d.get("/MCID") is not None else None
                    except Exception:
                        mcid = None
                    # /ActualText on the marked-content properties: the scope's text as read is this value,
                    # NOT the glyph text drawn inside it (PDF 32000-1 §14.9.4). Kept on the frame so the
                    # shows inside skip the glyph text and the close appends the value — one walk, no
                    # second reading of the stream.
                    try:
                        at = d.get("/ActualText")
                    except Exception:
                        at = None
                    if at is not None:
                        actual = str(at)
                        if act is not None:
                            act["scopes"] += 1
                # the ONE classifier (conformance.pdfops, shared with the band gate): an /Artifact with
                # /Type /Pagination is `pagination`, any other /Artifact is `artifact`, a tagged block None
                kind = pdfops.marked_kind(operands[0], operands[1], props)
            elif op == "BMC" and operands:
                kind = pdfops.marked_kind(operands[0], None, None)
            # EVERY enclosing frame is read, not the nearest: an /Artifact opened inside any marked-content
            # sequence that carries an /MCID is the nesting defect (`artifact-nesting`), even when the
            # innermost frame is something else.
            inside_marked = outer_marked or any(f[0] is not None for f in frames)
            frames.append([mcid, kind, [] if kind is not None else None, inside_marked, actual, None])
        elif op == "EMC":
            if frames:
                fr = frames.pop()
                if fr[1] is not None:
                    # an /Artifact frame that itself carries /ActualText: its block text is the value, not
                    # the glyph text drawn inside (that text was kept out of the buffer — see below)
                    text = fr[4] if fr[4] is not None else "".join(fr[2])
                    if text.strip():
                        if blocks is not None:
                            blocks.setdefault(page_no, []).append({"kind": fr[1], "text": text})
                        if fr[3] and nesting is not None:
                            nesting.setdefault(page_no, []).append(
                                {"kind": "artifact-in-marked", "text": text})
                    if fr[4] is not None and fr[1] == pdfops.PAGINATION and pag is not None:
                        pag.setdefault(page_no, []).append(text)
                # the /ActualText scope closes: its value is the text as read for what it covered
                if fr[4] is not None:
                    if read is not None:
                        cur = next((f[0] for f in reversed(frames) if f[0] is not None), None)
                        target = fr[5] if fr[5] is not None else (cur if cur is not None else -1)
                        read.setdefault((page_no, target), []).append(fr[4])
                    if act is not None:
                        act["hidden_in_values"] += sum(fr[4].count(c) for c in ZW_CHARS)
                    # the value counts in the /Artifact header/footer text it was drawn inside — exactly
                    # where its glyphs would have: a scope inside a Form XObject under /Artifact
                    # /Pagination (the kind/type arrived through `ctx`), or a scope on the page wrapping
                    # the `Do` call (its value crosses into the form through `ctx["actual"]`)
                    if fr[1] is None:
                        in_pag_close = outer_pagination or any(f[1] == pdfops.PAGINATION for f in frames)
                        if in_pag_close and pag is not None:
                            pag.setdefault(page_no, []).append(fr[4])
                        enc = next((f for f in reversed(frames) if f[1] is not None), None)
                        if enc is not None:
                            enc[2].append(fr[4])
                        elif ctx is not None and ctx.get("buffer") is not None:
                            ctx["buffer"].append(fr[4])
        elif op in TEXT_OPS and font is not None:
            current = next((f[0] for f in reversed(frames) if f[0] is not None), None)
            in_pagination = outer_pagination or any(f[1] == pdfops.PAGINATION for f in frames)
            in_artifact = next((f for f in reversed(frames) if f[1] is not None), None)
            marked_here = current is not None or outer_marked
            artifact_here = in_artifact is not None or outer_artifact
            key = (page_no, current if current is not None else -1)
            # A `TJ` operand is ONE array (`[(...)-120(...)]TJ`), not a list of operands: iterating `operands`
            # handed the array itself to the decoder, which returned b"" and a silent empty string. Our own
            # pipeline writes `Tj`, so the gate never noticed; Typst and WeasyPrint write `TJ`, and every
            # tag-text check then accused their files of carrying no text (measured in E3).
            items = operands
            if op == "TJ" and len(operands) == 1 and type(operands[0]).__name__ in ("Object", "Array"):
                try:
                    items = list(operands[0])
                except Exception:
                    items = operands
            for o in (items if op == "TJ" else operands[:1]):
                if type(o).__name__ in ("int", "float"):
                    continue
                text, counts = font.decode(_string_bytes(o))
                if counts["codes"]:
                    out.setdefault(key, []).append(text)
                    here_actual = next((f[4] for f in reversed(frames) if f[4] is not None), outer_actual)
                    # THE TEXT AS READ: inside a closed /ActualText scope the drawn glyph text is replaced by
                    # the scope's value (appended at its EMC); outside every scope it is the glyph text itself.
                    if read is not None:
                        if here_actual is None:
                            read.setdefault(key, []).append(text)
                        else:
                            if act is not None:
                                act["hidden_replaced"] += sum(text.count(c) for c in ZW_CHARS)
                            for f in reversed(frames):
                                if f[4] is not None:
                                    f[5] = current if current is not None else -1
                                    break
                    # the glyph text inside an /ActualText scope is NOT the text any reader sees: it is
                    # kept out of the /Artifact header/footer reading too — the scope's value lands there
                    # when the scope closes, exactly where this show would have appended
                    if here_actual is None:
                        if in_pagination and pag is not None:
                            pag.setdefault(page_no, []).append(text)
                        if in_artifact is not None:
                            in_artifact[2].append(text)
                        elif ctx is not None and ctx.get("buffer") is not None:
                            # drawn inside an /Artifact frame opened in an enclosing content stream (a Form
                            # XObject called from it): its text belongs to that /Artifact block, so
                            # `pagination`/`artifact_blocks` keep the whole block's text
                            ctx["buffer"].append(text)
                    # text that carries an /MCID AND sits inside an /Artifact sequence: the two markings
                    # contradict each other — `artifact-nesting` names it (word, page), never a silent pass
                    if marked_here and artifact_here and nesting is not None:
                        nesting.setdefault(page_no, []).append({"kind": "mcid-in-artifact", "text": text})
                    # untagged text that is NOT `/Artifact /Pagination`: what `all-text-tagged` must still
                    # fail on (a bare `/Artifact` block and a plain unmarked show both land here)
                    if current is None and not in_pagination and untagged is not None:
                        untagged.setdefault(page_no, []).append(text)
                    for k in ("notdef", "missing_unicode", "pua", "replacement", "zero_value", "bom", "codes",
                              "missing_in_word"):
                        stats[k] += counts[k]
                    # Keyed by resource name AND family: two pages can both name their font «/F1» while one
                    # of them carries a different program, and a merged row would hide the broken one.
                    fkey = f"{font.name}|{font.family or font.subtype}"
                    row = stats["fonts"].setdefault(fkey, {
                        "name": font.name, "family": font.family, "subtype": font.subtype,
                        "embedded": font.embedded, "tounicode": font.has_tounicode,
                        "two_byte": font.two_byte, "encoding": font.encoding,
                        "encoding_differences": font.encoding_differences, "codes": 0, "notdef": 0,
                        "missing_unicode": 0, "missing_in_word": 0, "missing_codes": {}, "glyph_names": {},
                        "pua": 0, "replacement": 0, "zero_value": 0, "bom": 0,
                        "unparsable": False, "capped": 0, "width_mismatch": False, "problem": "",
                        "problems": [], "status": "ok",
                    })
                    row["unparsable"] = row["unparsable"] or font.unparsable
                    row["capped"] = max(row["capped"], font.capped)
                    row["width_mismatch"] = row["width_mismatch"] or font.width_mismatch
                    row["problem"] = row["problem"] or font.problem
                    row["problems"].extend(font.problems)
                    _rank = {"ok": 0, "usecmap": 1, "width-mismatch": 2, "capped": 3, "unparsable": 4}
                    if _rank[font.status] > _rank[row["status"]]:
                        row["status"] = font.status
                    for k in ("codes", "notdef", "missing_unicode", "missing_in_word", "pua", "replacement",
                              "zero_value", "bom"):
                        row[k] += counts[k]
                    for c, n in counts["missing_codes"].items():
                        row["missing_codes"][c] = row["missing_codes"].get(c, 0) + n
                        if c in font.glyph_names:
                            row["glyph_names"][c] = font.glyph_names[c]
        elif op == "Do" and operands and depth < 4:
            try:
                xo = (resources or {}).get("/XObject", {}).get(str(operands[0]))
            except Exception:
                xo = None
            if xo is None or str(xo.get("/Subtype")) != "/Form":
                continue
            try:
                sub = list(pikepdf.parse_content_stream(xo))
            except Exception:
                continue
            sub_res = xo.get("/Resources")
            sub_props = {}
            try:
                sub_props = {str(k): v for k, v in (sub_res or {}).get("/Properties", {}).items()}
            except Exception:
                pass
            # the enclosing state goes into the XObject through the same classifier: whether text is
            # marked, whether it sits inside an /Artifact (any kind), and whether that Artifact is
            # /Type /Pagination — an /Artifact /Pagination header drawn in a Form XObject keeps its kind
            # (all-text-tagged passes it, pagination bag counts it), a bare /Artifact does not become
            # pagination just because it lives in a form.
            enc_artifact = next((f for f in reversed(frames) if f[1] is not None), None)
            _walk(sub, sub_res, page_no, out, stats, depth + 1, sub_props, pag, blocks, untagged, nesting,
                  {"marked": outer_marked or any(f[0] is not None for f in frames),
                   "artifact": outer_artifact or any(f[1] is not None for f in frames),
                   "pagination": outer_pagination or any(f[1] == pdfops.PAGINATION for f in frames),
                   "buffer": enc_artifact[2] if enc_artifact is not None
                   else (ctx.get("buffer") if ctx else None),
                   "actual": next((f[4] for f in reversed(frames) if f[4] is not None), outer_actual)},
                  read, act)
    # an /ActualText scope still open when the content ends never got its replacement: its drawn text
    # would be dropped, so it covers only part of it — named defect, never a silent pass
    if act is not None:
        for f in frames:
            if f[4] is not None:
                act["unclosed"] += 1


def scan(pdf_path: str) -> dict:
    """{'text': {(page, mcid): str}, 'pagination': {page: str}, 'fonts': {key: row}, 'notdef',
    'missing_unicode', 'missing_in_word', 'pua', 'replacement', 'zero_value', 'bom', 'codes'} for one file.

    The per-font rows are the numbers the checker reports: a composite font that draws codes its ToUnicode
    does not name is the failure ISO 32000-1 §14.8.2.4.2 forbids, and it is invisible in a merged total.

    `pagination` is the decoded text of every text show inside `/Artifact` with `/Type /Pagination` — the
    running header/footer TXT-7 lets a comparison exclude (and only that). The kind comes from the one
    classifier in `conformance.pdfops`; a block with no `/MCID` still lands in `text` under key `-1`
    exactly as before, so every existing count reads the same file the same way.

    More readings the checks consume, all accumulated in the same walk:
      · `artifact_blocks` = {page: [{'kind': 'pagination'|'artifact', 'text': str}]} — one entry per
        non-empty `/Artifact` marked-content sequence (typed or bare); `pagination-content` reads ALL of
        them (a real paragraph in a bare `/Artifact` is caught there);
      · `untagged_text` = {page: str} — text shows that carry no `/MCID` and are NOT `/Artifact /Pagination`.
        `all-text-tagged` reads this instead of `text[(page, -1)]`, which also holds the pagination text;
      · `nesting` = {page: [{'kind': 'mcid-in-artifact'|'artifact-in-marked', 'text': str}]} — marked content
        and `/Artifact` nested either way, read from EVERY frame of the stack (not the nearest one);
        `artifact-nesting` fails on it by name.
      · `text_read` = {(page, mcid): str} — THE TEXT AS READ: the same walk, but a closed marked-content
        sequence carrying `/ActualText` contributes its value and its drawn glyph text is replaced (PDF
        32000-1 §14.9.4). `invisible-format` counts hidden characters on this reading, so an /ActualText
        scope (the hoisted-marks span the text-layer repair writes) is judged the way a reader copies it;
      · `actualtext` = {'scopes', 'hidden_replaced', 'hidden_in_values', 'unclosed'} — the /ActualText
        accounting behind that reading: hidden characters the scopes replaced, hidden characters inside the
        values themselves (still fail), and scopes never closed in the content (they cover only part of the
        drawn text — still fail).
    """
    out: dict = {}
    pag: dict = {}
    blocks: dict = {}
    untagged: dict = {}
    nest: dict = {}
    read: dict = {}
    act = {"scopes": 0, "hidden_replaced": 0, "hidden_in_values": 0, "unclosed": 0}
    stats = {"notdef": 0, "missing_unicode": 0, "missing_in_word": 0, "codes": 0, "pua": 0,
             "replacement": 0, "zero_value": 0, "bom": 0, "fonts": {}}
    with pikepdf.open(pdf_path) as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            try:
                instructions = list(pikepdf.parse_content_stream(page))
            except Exception:
                continue
            # `/Resources` is INHERITABLE (PDF 32000-1 §7.7.3.4): a page may leave it to the /Pages node, and
            # most producers do. Reading only the page's own key found no fonts at all on Typst and WeasyPrint
            # output — every tag-text check then accused the file of carrying nothing, which was our bug, not
            # their defect (measured in E3: fonts {} and codes 0 while the page had 6 BDC /MCID).
            res = page.obj.get("/Resources")
            node = page.obj
            depth = 0
            while res is None and depth < 32:
                parent = node.get("/Parent")
                if parent is None:
                    break
                res = parent.get("/Resources")
                node = parent
                depth += 1
            props = {}
            try:
                props = {str(k): v for k, v in (res or {}).get("/Properties", {}).items()}
            except Exception:
                pass
            _walk(instructions, res, page_no, out, stats, 0, props, pag, blocks, untagged, nest, read=read, act=act)
    return {"text": {k: "".join(v) for k, v in out.items()},
            "text_read": {k: "".join(v) for k, v in read.items()},
            "actualtext": dict(act),
            "pagination": {k: "".join(v) for k, v in pag.items()},
            "artifact_blocks": {k: list(v) for k, v in blocks.items()},
            "untagged_text": {k: "".join(v) for k, v in untagged.items()},
            "nesting": {k: list(v) for k, v in nest.items()},
            **stats}


def mcid_text(pdf_path: str) -> dict:
    return scan(pdf_path)["text"]
