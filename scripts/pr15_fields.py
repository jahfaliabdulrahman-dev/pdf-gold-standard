#!/usr/bin/env python3
"""PR-15 stage A — what an AcroForm text field's SAVED appearance draws.

This is a MEASUREMENT tool, not the checker. It reads `/AcroForm /Fields`, the
inherited `/FT` and `/V`, and each widget's `/AP /N` stream, and reports what
the saved appearance draws. It does not decide whether a file is good.

The declared rule (owner's assignment) is:

    has_arabic  AND  ap_font_kind == "simple"
    AND join_pairs >= 3  AND  ap_forms["declared"]["presentation"] == 0

The literal rule is NOT what `would_fire` implements. `would_fire(guarded=False)`
is the raw measurement rule: the same four clauses with `ap_font_kind_arabic`
(the font that actually draws Arabic) instead of the declared `ap_font_kind`.
The difference is measured and is the point of the stage-A report: the literal
rule fires on a Helvetica AP that draws `?`, the raw rule does not.
`would_fire_guarded` additionally refuses cases the rule cannot judge (Type3,
symbolic TrueType (the /Symbolic flag; names may be present), no AP, an AP whose resources do not carry the
font, a stale AP, comb/password/hidden fields, `code_verdict == shaped`).

Three views of `ap_forms`, because a character is not a glyph (ISO 32000-1
§9.10.1):
  · declared   — the decoded text, `ToUnicode` first, then `/Differences`/AGL.
                 This is the view the declared rule names.
  · by_name    — the FULL glyph name before AGL strips a suffix: `.init`,
                 `.medi`, `.fina`, `.isol`, `uniFExx`. AGL's `uni0628.init`
                 -> U+0628 (measured), so this view is the one that sees a
                 shaped simple font.
  · positional — `unicodedata.decomposition`: `<initial|medial|final>` is a
                 joining form; `<isolated>` with one base character is not; a
                 ligature (`<isolated>` with two or more) is.

Privacy: `--summary` stores lengths only, never the value or the drawn text.
The built fixtures use dummy values and may be read with `--allow-text`.

Sources (all cited in the measurement README):
  · ISO 32000-1 §12.7.3.3 (variable text), §12.5.5/Table 168 (appearance
    streams), §12.7.2/Table 218 (`NeedAppearances`), §9.10.2 (ToUnicode first),
    §9.10.1 (Unicode identifies characters, not glyphs), §8.10.2/Table 95
    (a Form XObject's resources).
  · Unicode DerivedJoiningType.txt 18.0.0 (vendored, sha256 pinned) and
    `unicodedata.decomposition` for the presentation-form tags.
  · fontTools.agl for the Adobe Glyph List names (`afii57xxx`, `uniXXXX`).
"""
import argparse
import hashlib
import json
import numbers
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict

import pikepdf
from fontTools import agl
from fontTools.encodings.StandardEncoding import StandardEncoding

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, REPO)

from conformance.cmap import parse_tu_report  # noqa: E402

DATA = os.path.join(REPO, "conformance", "data", "DerivedJoiningType-18.0.0.txt")
DATA_SHA256 = "e2408ff2c92b175b0f7bf62c989bbb54c7b077528fe31f8d69b96fa09e7d61ed"
ARABIC_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F))
ARABIC_EXT_RANGES = ((0x0870, 0x08FF),)          # Extended-B + Extended-A, diagnostic only
PRES_RANGES = ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF))
POSITIONAL_SUFFIXES = {"init", "medi", "fina", "isol"}


def in_ranges(ch: str, ranges) -> bool:
    cp = ord(ch)
    return any(a <= cp <= b for a, b in ranges)


def in_arabic(ch: str) -> bool:
    """The assignment's declared `has_arabic` range, exactly."""
    return in_ranges(ch, ARABIC_RANGES)


def in_arabic_ext(ch: str) -> bool:
    return in_ranges(ch, ARABIC_EXT_RANGES)


def in_presentation(ch: str) -> bool:
    return in_ranges(ch, PRES_RANGES)


def is_arabic_letter(ch: str) -> bool:
    """A letter for the joining-pairs count: GC=Lo and in the declared range.

    Tatweel is Lm and ZWJ/ZWNJ are Cf; they are not letters here. A tatweel
    therefore breaks a pair (a conservative lower bound, never an accusation);
    T (marks) is skipped before this test.
    """
    return in_arabic(ch) and unicodedata.category(ch) == "Lo"


def load_joining(path: str = DATA) -> dict[int, str]:
    table: dict[int, str] = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            code, jt = (x.strip() for x in line.split(";")[:2])
            if ".." in code:
                a, b = code.split("..")
                for cp in range(int(a, 16), int(b, 16) + 1):
                    table[cp] = jt
            else:
                table[int(code, 16)] = jt
    return table


JT = load_joining()


def joining_type(ch: str) -> str:
    cp = ord(ch)
    if cp in JT:
        return JT[cp]
    # DerivedJoiningType.txt says: unlisted Mn/Me/Cf are T, all others U.
    return "T" if unicodedata.category(ch) in ("Mn", "Me", "Cf") else "U"


def join_pairs(value: str) -> tuple[int, list[tuple[str, str]]]:
    """Adjacent Arabic letters that MUST join, in logical order.

    `T` (marks) is skipped. The first must join forward (`D`, `L`, `C`) and the
    second backward (`D`, `R`, `C`). Spaces, punctuation and a tatweel/ZWJ are
    not letters and break the pair (conservative; declared in the README).
    """
    seq = [c for c in value if joining_type(c) != "T"]
    pairs = []
    for a, b in zip(seq, seq[1:]):
        if is_arabic_letter(a) and is_arabic_letter(b) \
                and joining_type(a) in "DLC" and joining_type(b) in "DRC":
            pairs.append((a, b))
    return len(pairs), pairs


def value_contexts(value: str) -> list[tuple[str, str]]:
    """(letter, context) for every Arabic letter in /V, in logical order.

    A joiner is the nearest NON-TRANSPARENT character, not the nearest letter:
    a space, a comma or a tatweel breaks the join. Skipping them and looking at
    the previous letter would make the ب of «بن» medial across the space.
    """
    out = []
    for i, ch in enumerate(value):
        if not is_arabic_letter(ch):
            continue
        prev = nxt = None
        j = i - 1
        while j >= 0:
            if joining_type(value[j]) != "T":
                prev = value[j]
                break
            j -= 1
        j = i + 1
        while j < len(value):
            if joining_type(value[j]) != "T":
                nxt = value[j]
                break
            j += 1
        joins_prev = (prev is not None and is_arabic_letter(prev)
                      and joining_type(ch) in "DRC" and joining_type(prev) in "DLC")
        joins_next = (nxt is not None and is_arabic_letter(nxt)
                      and joining_type(ch) in "DLC" and joining_type(nxt) in "DRC")
        if joins_prev and joins_next:
            ctx = "medial"
        elif joins_prev:
            ctx = "final"
        elif joins_next:
            ctx = "initial"
        else:
            ctx = "isolated"
        out.append((ch, ctx))
    return out


def value_order(value: str) -> str:
    """A cheap independent direction hint: «ال» at a word start means logical.

    It is a HEURISTIC, not UAX #9: the report prints it beside `join_pairs`
    only to flag a `/V` that may be stored in visual order.
    """
    words = re.findall(r"[\u0600-\u06FF\u0750-\u077F]+", value)
    if not words:
        return "undecidable"
    starts = sum(1 for w in words if w.startswith("ال"))
    ends = sum(1 for w in words if w.endswith("ال"))
    if starts > ends:
        return "logical"
    if ends > starts:
        return "visual"
    return "undecidable"


def parse_value(v) -> tuple[str, str]:
    """(text, kind) for a `/V` text string or a rich-text stream."""
    if v is None:
        return "", "absent"
    try:
        if isinstance(v, pikepdf.Stream):
            raw = v.read_bytes()
            if raw.startswith(b"\xfe\xff"):
                return raw[2:].decode("utf-16-be", "replace"), "stream"
            if raw.startswith(b"\xff\xfe"):
                return raw[2:].decode("utf-16-le", "replace"), "stream"
            try:
                return raw.decode("utf-8"), "stream"
            except UnicodeDecodeError:
                return raw.decode("latin-1"), "stream"
        return str(v), "string"
    except Exception:
        return "", "error"


def base_encoding_map(name: str) -> dict[int, tuple[str, str]]:
    """code -> (display text, glyph name) for a named base encoding."""
    out: dict[int, tuple[str, str]] = {}
    if name == "/WinAnsiEncoding":
        for i in range(256):
            try:
                out[i] = (bytes([i]).decode("cp1252"), "")
            except UnicodeDecodeError:
                pass
    elif name == "/MacRomanEncoding":
        for i in range(256):
            out[i] = (bytes([i]).decode("mac_roman"), "")
    elif name == "/StandardEncoding":
        for i, glyph in enumerate(StandardEncoding):
            out[i] = (glyph, glyph)
    return out


def name_unicode(name: str) -> tuple[str, str]:
    """(unicode text, positional suffix) for a full glyph name.

    AGL is tried on the BASE name; the suffix is returned separately so a
    shaped simple font is visible in `by_name` even though AGL hides it.
    """
    name = str(name).lstrip("/")
    suffix = ""
    base = name
    if "." in name:
        base, suffix = name.split(".", 1)
        suffix = suffix.lower()
    if base.startswith("uni") and len(base) >= 7:
        try:
            return "".join(chr(int(base[i:i + 4], 16)) for i in range(3, len(base), 4)), suffix
        except ValueError:
            pass
    if base.startswith("u") and 5 <= len(base) <= 7:
        try:
            return chr(int(base[1:], 16)), suffix
        except ValueError:
            pass
    try:
        return agl.toUnicode(base), suffix
    except Exception:
        return "", suffix


def classify_glyph(text: str) -> str:
    """One drawn glyph: presentation | base | other | unknown."""
    if not text:
        return "unknown"
    if any(in_presentation(c) for c in text):
        return "presentation"
    if any(in_arabic(c) for c in text):
        return "base"
    return "other"


def classify_positional(text: str, suffix: str = "") -> str:
    """One drawn glyph: joining | isolated | ligature | base | other | unknown."""
    if suffix in POSITIONAL_SUFFIXES:
        return "isolated" if suffix == "isol" else "joining"
    for ch in text or "":
        if not in_presentation(ch):
            continue
        decomposition = unicodedata.decomposition(ch)
        if not decomposition:
            continue
        tag, *parts = decomposition.split()
        tag = tag.strip("<>")
        if tag in ("initial", "medial", "final"):
            return "joining"
        if tag == "isolated":
            return "ligature" if len(parts) > 1 else "isolated"
    return classify_glyph(text)


def long_name_class(text: str, name: str) -> str:
    """by_name view: a positional suffix or a presentation code is a form."""
    name = str(name or "").lstrip("/")
    suffix = name.split(".", 1)[1].lower() if "." in name else ""
    if suffix in POSITIONAL_SUFFIXES:
        return "isolated" if suffix == "isol" else "joining"
    if any(in_presentation(c) for c in (text or "")):
        return classify_positional(text)
    return classify_glyph(text)


class FontInfo:
    def __init__(self, name: str, font):
        self.name = name
        self.subtype = str(font.get("/Subtype", "")).lstrip("/")
        self.two_byte = self.subtype == "Type0"
        self.type3 = self.subtype == "Type3"
        self.base_font = str(font.get("/BaseFont", "")).lstrip("/")
        desc = font.get("/FontDescriptor")
        if desc is None and self.two_byte:
            try:
                desc = font["/DescendantFonts"][0].get("/FontDescriptor")
            except Exception:
                desc = None
        self.embedded = bool(desc and any(desc.get(k) is not None
                                          for k in ("/FontFile", "/FontFile2", "/FontFile3")))
        flags = int(desc.get("/Flags", 0)) if desc is not None else 0
        self.symbolic = bool(flags & 4) and not bool(flags & 32)
        self.tu: dict[int, str] = {}
        self.tu_status = "none"
        tu = font.get("/ToUnicode")
        if tu is not None:
            try:
                raw = tu.read_bytes() if isinstance(tu, pikepdf.Stream) else str(tu).encode("latin-1")
                report = parse_tu_report(raw.decode("latin-1"))
                self.tu = {int(k): str(v) for k, v in (report.get("map") or {}).items()}
                self.tu_status = "ok" if not report.get("unparsable") else "unparsable"
            except Exception:
                self.tu_status = "unreadable"
        self.base_map: dict[int, tuple[str, str]] = {}
        self.diffs: dict[int, str] = {}
        enc = font.get("/Encoding")
        if enc is not None:
            if hasattr(enc, "get"):
                base = str(enc.get("/BaseEncoding", "") or "")
                self.base_map = base_encoding_map(base)
                d = enc.get("/Differences")
                if d is not None:
                    code = 0
                    for item in d:
                        if isinstance(item, (int, float)):
                            code = int(item)
                        else:
                            self.diffs[code] = str(item)
                            code += 1
            else:
                self.base_map = base_encoding_map(str(enc))
        if not self.base_map and not self.type3:
            # No /Encoding: the font's built-in encoding. StandardEncoding is
            # the Type 1 default; it at least names code 32 (space) and the
            # Latin set, which is all the measurement needs for a space glyph.
            self.base_map = base_encoding_map("/StandardEncoding")
        self.first = int(font.get("/FirstChar", 0) or 0)
        self.widths = font.get("/Widths")
        self.missing_width = 500.0
        if desc is not None and desc.get("/MissingWidth") is not None:
            try:
                self.missing_width = float(desc.MissingWidth)
            except Exception:
                pass
        self.dw = 1000.0
        self.w_array = None
        if self.two_byte:
            try:
                desc_font = font["/DescendantFonts"][0]
                self.dw = float(desc_font.get("/DW", 1000) or 1000)
                self.w_array = desc_font.get("/W")
            except Exception:
                pass

    def code_name(self, code: int) -> str:
        if code in self.diffs:
            return self.diffs[code]
        if code in self.base_map:
            return self.base_map[code][1] or self.base_map[code][0]
        return ""

    def decode_simple(self, code: int) -> dict:
        u_tu = self.tu.get(code, "")
        name = self.code_name(code)
        u_name, suffix = name_unicode(name) if name else ("", "")
        base_map = self.base_map.get(code)
        u_builtin = base_map[0] if base_map else ""
        u = u_tu or u_name or u_builtin
        path = ("ToUnicode" if u_tu else
                "Differences+AGL" if (name and u_name) else
                "builtin" if u_builtin else "none")
        return {"code": code, "u": u, "name": name, "u_name": u_name,
                "suffix": suffix, "path": path}

    def decode_two_byte(self, raw: bytes) -> list[dict]:
        out = []
        for i in range(0, len(raw) - 1, 2):
            code = int.from_bytes(raw[i:i + 2], "big")
            out.append({"code": code, "u": self.tu.get(code, ""), "name": "",
                        "u_name": "", "suffix": "", "path": "ToUnicode" if self.tu else "none"})
        return out

    def width(self, code: int) -> float:
        if not self.two_byte:
            try:
                if self.widths is not None and self.first <= code < self.first + len(self.widths):
                    return float(self.widths[code - self.first])
            except Exception:
                pass
            return self.missing_width
        try:
            w = self.w_array
            if w is not None:
                i = 0
                while i < len(w):
                    first = int(w[i])
                    if i + 1 < len(w) and isinstance(w[i + 1], pikepdf.Array):
                        vec = [float(x) for x in w[i + 1]]
                        if first <= code < first + len(vec):
                            return vec[code - first]
                        i += 2
                    elif i + 2 < len(w):
                        if first <= code <= int(w[i + 1]):
                            return float(w[i + 2])
                        i += 3
                    else:
                        break
        except Exception:
            pass
        return self.dw


def mat_mul(a, b):
    """2x3 matrix product a * b, PDF row-vector convention."""
    return [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]]


IDENTITY = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]


class Appearance:
    """Decode one `/AP /N` stream: glyphs in drawing order, with x/y."""

    def __init__(self):
        self.glyphs: list[dict] = []
        self.fonts: dict[str, FontInfo] = {}
        self.notes: list[str] = []
        self.resource_source = "ap"
        self.resource_missing = False

    def parse(self, stream, resources, fallback_resources=None, depth=0, ctm=None):
        if depth > 3:
            self.notes.append("xobject-depth")
            return
        ctm_value = list(ctm or IDENTITY)
        fonts = {}
        try:
            for name, font in ((resources or {}).get("/Font", {}) or {}).items():
                fonts[str(name)] = FontInfo(str(name), font)
        except Exception:
            self.notes.append("font-resources-unreadable")
        if not fonts and fallback_resources is not None and depth == 0:
            try:
                for name, font in ((fallback_resources or {}).get("/Font", {}) or {}).items():
                    fonts[str(name)] = FontInfo(str(name), font)
                if fonts:
                    self.resource_source = "page"
                    self.notes.append("resource-fallback-page")
            except Exception:
                pass
        if not fonts:
            self.resource_missing = True
            self.notes.append("resource-missing")
        if not self.fonts:
            self.fonts = fonts
        font = None
        size = 12.0
        tm = list(IDENTITY)
        lm = list(IDENTITY)
        hscale = 1.0
        charspace = 0.0
        wordspace = 0.0
        leading = 0.0
        stack = []
        try:
            instructions = list(pikepdf.parse_content_stream(stream))
        except Exception:
            self.notes.append("content-unparsable")
            return
        tx = 0.0
        ty = 0.0

        def set_line(nx, ny):
            nonlocal lm, tm, tx, ty
            lm = [lm[0], lm[1], lm[2], lm[3],
                  lm[4] + nx * lm[0] + ny * lm[2], lm[5] + nx * lm[1] + ny * lm[3]]
            tm = list(lm)
            tx = ty = 0.0

        def show(raw):
            nonlocal tx
            nonlocal font, size, hscale, charspace, wordspace, tm
            if font is None or font not in fonts:
                self.notes.append("show-without-font")
                return
            info = fonts[font]
            codes = info.decode_two_byte(raw) if info.two_byte else \
                [info.decode_simple(b) for b in raw]
            for d in codes:
                lx = tm[0] * tx + tm[2] * ty + tm[4]
                ly = tm[1] * tx + tm[3] * ty + tm[5]
                x = ctm_value[0] * lx + ctm_value[2] * ly + ctm_value[4]
                y = ctm_value[1] * lx + ctm_value[3] * ly + ctm_value[5]
                self.glyphs.append({**d, "font": info, "x": x, "y": y,
                                    "two_byte": info.two_byte})
                tx += info.width(d["code"]) / 1000.0 * size * hscale + charspace
                if d["code"] == 32:
                    tx += wordspace

        for ins in instructions:
            op = str(ins.operator)
            o = ins.operands
            try:
                if op == "q":
                    stack.append((font, size, list(tm), list(lm), hscale, charspace,
                                  wordspace, leading, tx, ty, list(ctm_value)))
                elif op == "Q":
                    if stack:
                        (font, size, tm, lm, hscale, charspace, wordspace, leading,
                         tx, ty, ctm_value) = stack.pop()
                elif op == "cm":
                    ctm_value = mat_mul([float(x) for x in o[:6]], ctm_value)
                elif op == "BT":
                    tm, lm, tx, ty = list(IDENTITY), list(IDENTITY), 0.0, 0.0
                elif op == "Tf":
                    font = str(o[0])
                    size = float(o[1])
                elif op == "Tm":
                    tm = [float(x) for x in o[:6]]
                    lm = list(tm)
                    tx = ty = 0.0
                elif op in ("Td", "TD"):
                    set_line(float(o[0]), float(o[1]))
                    if op == "TD":
                        leading = -float(o[1])
                elif op == "T*":
                    set_line(0.0, -leading)
                elif op == "TL":
                    leading = float(o[0])
                elif op == "Tc":
                    charspace = float(o[0])
                elif op == "Tw":
                    wordspace = float(o[0])
                elif op == "Tz":
                    hscale = float(o[0]) / 100.0
                elif op == "Tj":
                    if o and not isinstance(o[0], (int, float)):
                        show(bytes(o[0]))
                elif op == "'":
                    set_line(0.0, -leading)
                    if o and not isinstance(o[0], (int, float)):
                        show(bytes(o[0]))
                elif op == '"':
                    wordspace, charspace = float(o[0]), float(o[1])
                    set_line(0.0, -leading)
                    if len(o) > 2 and not isinstance(o[2], (int, float)):
                        show(bytes(o[2]))
                elif op == "TJ":
                    for item in o[0]:
                        if isinstance(item, numbers.Number):
                            tx -= float(item) / 1000.0 * size * hscale
                        else:
                            show(bytes(item))
                elif op == "Do":
                    xobjects = (resources or {}).get("/XObject", {}) or {}
                    target = xobjects.get(str(o[0])) if hasattr(xobjects, "get") else None
                    if target is not None and str(target.get("/Subtype")) == "/Form":
                        form_matrix = [float(x) for x in target.get("/Matrix", IDENTITY)]
                        self.parse(target, target.get("/Resources") or resources,
                                   fallback_resources, depth + 1,
                                   mat_mul(form_matrix, ctm_value))
            except Exception:
                self.notes.append(f"operator-{op}-skipped")


def field_tree(pdf):
    """Yield (terminal_field, widgets, parents) for /FT /Tx, inherited."""
    af = pdf.Root.get("/AcroForm")
    if af is None:
        return
    roots = list(af.get("/Fields", []) or [])

    def walk(node, parents):
        chain = parents + [node]
        ft = None
        for p in reversed(chain):
            if p.get("/FT") is not None:
                ft = str(p.get("/FT"))
                break
        if ft == "/Tx":
            widgets = []
            kids = list(node.get("/Kids", []) or [])
            for kid in kids:
                if str(kid.get("/Subtype")) == "/Widget" or ("/Rect" in kid and "/T" not in kid):
                    widgets.append(kid)
            if not widgets and (str(node.get("/Subtype")) == "/Widget" or "/Rect" in node):
                widgets = [node]
            if widgets:
                yield node, widgets, chain
        for kid in node.get("/Kids", []) or []:
            if "/T" in kid or "/FT" in kid or str(kid.get("/Subtype")) != "/Widget":
                yield from walk(kid, chain)

    for root in roots:
        yield from walk(root, [])


def page_map(pdf):
    out = {}
    for number, page in enumerate(pdf.pages, 1):
        for annot in page.get("/Annots", []) or []:
            out[annot.objgen] = (number, page)
    return out


def inherited(chain, key):
    for node in reversed(chain):
        if node.get(key) is not None:
            return node.get(key)
    return None


def literal_fire(field: dict) -> bool:
    """The owner's declared rule, exactly (`ap_font_kind`, not the Arabic-only kind)."""
    return bool(field["has_arabic"] and field["ap_font_kind"] == "simple"
                and field["join_pairs"] >= 3
                and field["forms"].get("declared", {}).get("presentation", 0) == 0)


def raw_fire(field: dict) -> bool:
    """The same four clauses with the font that actually draws Arabic."""
    return bool(field["has_arabic"] and field["ap_font_kind_arabic"] == "simple"
                and field["join_pairs"] >= 3
                and field["forms"].get("declared", {}).get("presentation", 0) == 0)


def would_fire(field: dict, guarded: bool = True) -> bool:
    if not raw_fire(field):
        return False
    if not guarded:
        return True
    if (field["ap_type3"] or field["ap_symbolic"] or field["comb"] or field["hidden"]
            or field["password"] or not field["ap_present"] or field["ap_empty"]
            or field["resource_missing"] or field["decode_path"] == "none"
            or field["ap_matches_value"] is False
            or field.get("glyph_order") == "reversed"
            or field.get("code_verdict") == "shaped"):
        return False
    return True


def finalize_rule(record: dict) -> None:
    """Attach the declared/raw/guarded inputs to every field, including no-AP."""
    if "ap_forms" not in record:
        record["ap_forms"] = {
            view: {key: 0 for key in ("presentation", "base", "other",
                                      "joining", "isolated", "ligature")}
            for view in ("declared", "by_name", "positional")
        }
    record["rule_inputs"] = {
        "has_arabic": record["has_arabic"],
        "ap_font_kind": record["ap_font_kind"],
        "ap_font_kind_arabic": record["ap_font_kind_arabic"],
        "ap_present": record["ap_present"],
        "ap_empty": record["ap_empty"],
        "join_pairs": record["join_pairs"],
        "presentation_declared": record["ap_forms"]["declared"]["presentation"],
        "glyph_order": record["glyph_order"],
        "code_verdict": record["code_verdict"],
        "ap_matches_value": record["ap_matches_value"],
        "would_fire_literal": literal_fire(record),
        "would_fire_raw": raw_fire(record),
        "would_fire_guarded": would_fire(record, guarded=True),
    }


def analyze_field(field, widgets, chain, pages, need):
    value, value_kind = parse_value(inherited(chain, "/V"))
    flags = int(inherited(chain, "/Ff") or 0)
    password = bool(flags & 0x2000)
    comb = bool(flags & 0x1000000)
    multiline = bool(flags & 0x1000)
    out_fields = []
    for index, widget in enumerate(widgets, 1):
        number, page = pages.get(widget.objgen, (None, None))
        annot_flags = int(widget.get("/F", 0) or 0)
        hidden = bool(annot_flags & (2 | 32))
        rect = [float(x) for x in widget.get("/Rect", [0, 0, 0, 0])]
        zero_rect = rect[2] <= rect[0] or rect[3] <= rect[1]
        ap = widget.get("/AP")
        normal = ap.get("/N") if ap is not None else None
        record = {
            "index": index, "page": number, "rect": rect, "value_kind": value_kind,
            "value": value, "ap_text": "",
            "value_len": len(value), "has_arabic": any(in_arabic(c) for c in value),
            "has_arabic_extended": any(in_arabic_ext(c) for c in value),
            "join_pairs": join_pairs(value)[0], "join_pairs_reversed": join_pairs(value[::-1])[0],
            "value_order": value_order(value), "need_appearances": need,
            "hidden": hidden, "zero_rect": zero_rect, "password": password,
            "comb": comb, "multiline": multiline,
            "ap_present": normal is not None, "ap_kind": "none", "ap_empty": None,
            "ap_font_kind": "none", "ap_font_kind_arabic": "none",
            "ap_font_subtypes": [], "ap_font_embedded": False,
            "ap_type3": False, "ap_symbolic": False, "ap_mixed_fonts": False,
            "ap_text_len": 0, "ap_matches_value": None, "glyph_order": "none",
            "code_by_letter": {}, "positions_covered": 0, "code_verdict": None,
            "decode_path": "none", "resource_source": "none", "resource_missing": False,
            "forms": {"declared": Counter(), "by_name": Counter(),
                      "positional": Counter()},
            "notes": [],
        }
        if isinstance(normal, pikepdf.Dictionary):
            record["ap_kind"] = "states"
            record["notes"].append("ap-states-unjudged")
            finalize_rule(record)
            out_fields.append(record)
            continue
        if not isinstance(normal, pikepdf.Stream):
            record["ap_kind"] = "none"
            record["notes"].append("no-ap" if normal is None else "ap-not-a-stream")
            finalize_rule(record)
            out_fields.append(record)
            continue
        record["ap_kind"] = "stream"
        appearance = Appearance()
        appearance.parse(normal, normal.get("/Resources"),
                         page.get("/Resources") if page is not None else None,
                         ctm=normal.get("/Matrix"))
        record["notes"].extend(appearance.notes)
        record["resource_source"] = appearance.resource_source
        record["resource_missing"] = appearance.resource_missing
        if not appearance.glyphs:
            record["ap_empty"] = True
            record["notes"].append("empty-ap")
            finalize_rule(record)
            out_fields.append(record)
            continue
        record["ap_empty"] = False
        kinds = set()
        kinds_all = set()
        subtypes = set()
        embedded = False
        type3 = False
        symbolic = False
        text = []
        forms = {"declared": Counter(), "by_name": Counter(), "positional": Counter()}
        arabic_glyphs = []
        for g in appearance.glyphs:
            info: FontInfo = g["font"]
            subtypes.add(info.subtype)
            kinds_all.add("type0" if info.two_byte else "simple")
            embedded = embedded or info.embedded
            type3 = type3 or info.type3
            symbolic = symbolic or info.symbolic
            u = g.get("u") or ""
            u_name = g.get("u_name") or ""
            text.append(u or u_name)
            forms["declared"][classify_glyph(u)] += 1
            forms["by_name"][long_name_class(u_name or u, g.get("name", ""))] += 1
            pos_u = u_name if (u_name and (in_presentation(u_name) or
                                           g.get("suffix") in POSITIONAL_SUFFIXES)) else u
            forms["positional"][classify_positional(pos_u, g.get("suffix", ""))] += 1
            folded = "".join(unicodedata.normalize("NFKC", u or u_name))
            letters = [c for c in folded if is_arabic_letter(c)]
            if letters:
                kinds.add("type0" if info.two_byte else "simple")
                arabic_glyphs.append({"letters": letters, "code": g["code"], "x": g["x"]})
        record["forms"] = {k: dict(v) for k, v in forms.items()}
        record["ap_forms"] = {
            view: {key: int(counter.get(key, 0))
                   for key in ("presentation", "base", "other", "joining",
                               "isolated", "ligature")}
            for view, counter in forms.items()
        }
        record["ap_text"] = "".join(text)
        record["ap_text_len"] = len(record["ap_text"])
        record["ap_font_subtypes"] = sorted(subtypes)
        record["ap_font_embedded"] = embedded
        record["ap_type3"] = type3
        record["ap_symbolic"] = symbolic
        record["ap_font_kind_arabic"] = ("type0" if "type0" in kinds else
                                         "simple" if "simple" in kinds else "none")
        record["ap_font_kind"] = ("type0" if "type0" in kinds_all else
                                  "simple" if "simple" in kinds_all else "none")
        record["ap_mixed_fonts"] = len(kinds_all) > 1
        record["decode_path"] = next((g["path"] for g in appearance.glyphs
                                      if g.get("path") and g["path"] != "none"), "none")
        ap_full = []
        for g in sorted(appearance.glyphs, key=lambda g: -g["x"]):
            u = g.get("u") or g.get("u_name") or ""
            ap_full.extend(c for c in unicodedata.normalize("NFKC", u)
                           if not c.isspace())
        value_full = [c for c in unicodedata.normalize("NFKC", value)
                      if not c.isspace()]
        if ap_full or value_full:
            record["ap_matches_value"] = ap_full == value_full
        value_letters = [c for c in unicodedata.normalize("NFKC", value)
                         if is_arabic_letter(c)]
        record["glyph_order"] = compare_glyph_order(arabic_glyphs, value_letters)
        record["code_by_letter"] = code_verdicts(arabic_glyphs, value)
        verdicts = {v["verdict"] for v in record["code_by_letter"].values()}
        record["code_verdict"] = ("unshaped" if "unshaped" in verdicts and "shaped" not in verdicts else
                                  "shaped" if "shaped" in verdicts and "unshaped" not in verdicts else
                                  "mixed" if {"shaped", "unshaped"} <= verdicts else "insufficient")
        record["positions_covered"] = sum(len(v.get("contexts", {})) for v in
                                          record["code_by_letter"].values())
        finalize_rule(record)
        out_fields.append(record)
    return out_fields, value


def compare_glyph_order(glyphs, value_letters):
    if not glyphs or not value_letters:
        return "undecidable"
    seq = []
    for g in sorted(glyphs, key=lambda g: -g["x"]):
        seq.extend(g["letters"])
    if seq == value_letters:
        return "matches"
    if seq == list(reversed(value_letters)):
        return "reversed"
    return "undecidable"


def code_verdicts(glyphs, value):
    contexts = value_contexts(value)
    order = []
    for g in sorted(glyphs, key=lambda g: -g["x"]):
        for letter in g["letters"]:
            order.append((letter, g["code"]))
    if len(order) != len(contexts) or any(a[0] != b[0] for a, b in zip(order, contexts)):
        return {}
    by_letter = defaultdict(lambda: defaultdict(set))
    for (letter, code), (_, context) in zip(order, contexts):
        by_letter[letter][context].add(code)
    out = {}
    for letter, ctxs in by_letter.items():
        seen = {ctx: sorted(codes) for ctx, codes in ctxs.items()}
        if len(seen) < 2:
            verdict = "insufficient"
        else:
            codes = {c for values in seen.values() for c in values}
            verdict = "unshaped" if len(codes) == 1 else "shaped"
        out[letter] = {"contexts": seen, "verdict": verdict}
    return out


def probe(path: str, allow_text: bool = False) -> dict:
    path = os.path.abspath(path)
    record = {"path": path, "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
              "bytes": os.path.getsize(path), "fields": [], "notes": []}
    try:
        pdf = pikepdf.open(path)
    except Exception as exc:
        record["notes"].append(f"refused:{type(exc).__name__}")
        return record
    try:
        record["pages"] = len(pdf.pages)
        try:
            header = open(path, "rb").read(9)
            record["pdf_version"] = header[1:8].decode("ascii", "replace") if header.startswith(b"%PDF-") else "unknown"
        except Exception:
            record["pdf_version"] = "unknown"
        af = pdf.Root.get("/AcroForm")
        record["acroform"] = af is not None
        need = bool(af.get("/NeedAppearances", False)) if af is not None else False
        record["need_appearances"] = need
        record["xfa"] = bool(af is not None and af.get("/XFA") is not None)
        pages = page_map(pdf)
        count = 0
        for field, widgets, chain in field_tree(pdf):
            fields, _value = analyze_field(field, widgets, chain, pages, need)
            for item in fields:
                count += 1
                item["field"] = count
                record["fields"].append(item)
        if not allow_text:
            for item in record["fields"]:
                item.pop("value", None)
                item.pop("ap_text", None)
        record["summary"] = summarize(record["fields"], need)
    finally:
        pdf.close()
    return record


def summarize(fields, need):
    return {
        "fields_text": len(fields),
        "fields_arabic": sum(1 for f in fields if f["has_arabic"]),
        "fields_broken_literal": sum(1 for f in fields if literal_fire(f)),
        "fields_broken": sum(1 for f in fields if would_fire(f, guarded=False)),
        "fields_broken_guarded": sum(1 for f in fields if would_fire(f, guarded=True)),
        "fields_unjudged_type0": sum(1 for f in fields
                                     if f["has_arabic"] and f["ap_font_kind_arabic"] == "type0"),
        "fields_no_ap": sum(1 for f in fields if not f["ap_present"]),
        "fields_empty_ap": sum(1 for f in fields if f["ap_empty"]),
        "need_appearances": need,
    }


def table(record: dict) -> str:
    lines = [f"{record['path']}  need_appearances={record.get('need_appearances')}  "
             f"fields={record.get('summary', {}).get('fields_text')}  "
             f"arabic={record.get('summary', {}).get('fields_arabic')}  "
             f"broken={record.get('summary', {}).get('fields_broken')}"]
    for f in record.get("fields", []):
        forms = f.get("forms", {}).get("declared", {})
        lines.append(
            f"  #{f['field']} p{f['page']} arabic={int(f['has_arabic'])} "
            f"pairs={f['join_pairs']} kind={f['ap_font_kind']} "
            f"forms={forms.get('presentation', 0)}/{forms.get('base', 0)} "
            f"order={f['glyph_order']} literal={int(literal_fire(f))} "
            f"fire={int(would_fire(f, guarded=False))} "
            f"guarded={int(would_fire(f, guarded=True))} "
            f"ap={f['ap_kind']} empty={f['ap_empty']} notes={','.join(f['notes'])}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", nargs="+")
    parser.add_argument("--json", default="")
    parser.add_argument("--summary", action="store_true",
                        help="store lengths only (the default when --allow-text is absent)")
    parser.add_argument("--allow-text", action="store_true",
                        help="include /V and the drawn text; dummy fixtures only")
    a = parser.parse_args()
    allow = a.allow_text and not a.summary
    records = [probe(p, allow_text=allow) for p in a.pdf]
    for r in records:
        print(table(r))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"schema": "pr15-fields/1", "data_sha256": DATA_SHA256,
                       "files": records}, fh, ensure_ascii=False, indent=1, sort_keys=True)
            fh.write("\n")
        print(f"\nwritten: {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
