#!/usr/bin/env python3
"""The magazine's OpenType promises, checked against the glyphs actually painted in najd-gift.pdf.

HarfBuzz shapes the sample with the requested feature (the oracle); the PDF's drawn glyphs are then read
back from MuPDF's text trace and matched to the original face by outline signature (advance + contours).
The embedded subsets carry post-format 3 (no glyph names) and fix_text_layer appends duplicate glyphs, so
the GID is not the identity — the outline is. Alias glyphs in Najd (ک/ك twins such as `kaf.*`/`keheh.*`,
or `tatweel.flag` and `tatweel.flag2`) share one outline; a drawn glyph is accepted when its whole
signature class equals the expected glyph's class, and rejected when it is the default form.

Covered rows:
  page 6 · ss01 «كتاب» → *.ss01       · ss02 → kaf.init.long     · ss03 → *.ss03
  page 6 · ss04 «سماء» → hamza.h2     · ss05 → hamza.h3
  page 5 · «كـــتاب» and the 1/2/3 kashida cells → kaf.init.join + tatweel.flagend + tatweel.flag*(
  Negative proof: the default kaf.init GID is injected into the ss01 row of a copy; feature_problems
  must fail and name ss01.

The licensed font and the built PDF are local only (the face is «All rights reserved» and is not shipped),
so the unit test is skipped BY NAME where they are absent; the owner's measurement lives in REPORT.md.
`--matrix` prints the six-reader text matrix for the feature and vocalised pages, for that report.
"""
import io
import json
import os
import re
import sys
import tempfile
import unicodedata
import unittest
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
PDF = os.path.join(PROJ, "najd-gift.pdf")
NAJD_MEDIUM = os.path.join(PROJ, "najd", "Najd-Medium.ttf")
LOCAL_ONLY = os.path.exists(PDF) and os.path.exists(NAJD_MEDIUM)
SKIP_REASON = ("najd-gift.pdf / najd/Najd-Medium.ttf are local only (licensed font, not shipped) — "
               "measured on the owner's Mac and recorded in REPORT.md")

# The shaping oracles. Visual order is HarfBuzz's glyph order (right-to-left Arabic is reversed).
FEATURE_SAMPLES = [
    ("ss01", "كتاب", {"ss01": 1}),
    ("ss02", "كتاب", {"ss02": 1}),
    ("ss03", "كتاب", {"ss03": 1}),
    ("ss04", "سماء", {"ss04": 1}),
    ("ss05", "سماء", {"ss05": 1}),
]
KAF_BIG = ("كـــتاب", None)                    # three kashidas → tatweel.flagend + 2×tatweel.flag + kaf.init.join
KAF_CELLS = [("كـتاب", None), ("كــتاب", None), ("كـــتاب", None)]


def _q(v):
    if isinstance(v, (tuple, list)):
        return tuple(_q(x) for x in v)
    if isinstance(v, float):
        return round(v, 1)
    return v


def _glyph_sig(tt, glyph_name):
    """(advance, decomposed outline) — the shape identity two fonts share when they draw the same glyph."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    pen = DecomposingRecordingPen(tt.getGlyphSet())
    tt.getGlyphSet()[glyph_name].draw(pen)
    return (tt["hmtx"][glyph_name][0], tuple((op, _q(args)) for op, args in pen.value))


class _Face:
    """The original Najd-Medium face: signature → alias names, so a GID can be named by its outline."""

    def __init__(self, path):
        import io
        from fontTools.ttLib import TTFont
        with open(path, "rb") as fh:
            data = fh.read()
        self.tt = TTFont(io.BytesIO(data), lazy=True)
        self.names = self.tt.getGlyphOrder()
        self.by_sig = defaultdict(list)
        for name in self.names:
            self.by_sig[_glyph_sig(self.tt, name)].append(name)
        self.by_sig = {k: tuple(sorted(v)) for k, v in self.by_sig.items()}
        self._class = {}

    def class_of_name(self, name):
        if name not in self._class:
            self._class[name] = self.by_sig[_glyph_sig(self.tt, name)]
        return self._class[name]

    def class_of_gid(self, subset, subset_names, gid):
        return self.by_sig.get(_glyph_sig(subset, subset_names[gid]), ("?",))


def _shape_names(face, text, features):
    """HarfBuzz's glyph names for `text` under `features` — the oracle the PDF must match."""
    import uharfbuzz as hb
    blob = hb.Blob.from_file_path(NAJD_MEDIUM)
    font = hb.Font(hb.Face(blob))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, features or {})
    return [face.names[info.codepoint] for info in buf.glyph_infos]


def _medium_subset(doc, page_index):
    from fontTools.ttLib import TTFont
    page = doc[page_index]
    hits = [f for f in page.get_fonts(full=True) if "Najd-Medium" in f[3]]
    if not hits:
        raise AssertionError(f"page {page_index + 1}: no Najd-Medium font on the page")
    xref = hits[0][0]
    subset = TTFont(io.BytesIO(doc.extract_font(xref)[3]), lazy=True)
    return subset, subset.getGlyphOrder()


def _page6_samples(doc, face):
    """{label: [(gid, candidate-class), ...]} — each ss0x code paired with the sample trace nearest to it."""
    from fontTools.ttLib import TTFont  # noqa: F401  (keeps the lazy import intent explicit)
    page = doc[5]
    subset, names = _medium_subset(doc, 5)
    codes, samples = [], []
    for trace in page.get_texttrace():
        text = "".join(chr(c[0]) for c in trace["chars"])
        gids = [c[1] for c in trace["chars"]]
        y_mid = (trace["bbox"][1] + trace["bbox"][3]) / 2
        if re.fullmatch(r"ss0[1-5]", text) and trace["size"] < 12:
            codes.append((text, y_mid))
        elif abs(trace["size"] - 40) < 1.0 and len(gids) == 4 and text in ("باتك", "ءامس"):
            samples.append((text, y_mid, gids))
    found = {}
    for label, y_code in codes:
        text, _y, gids = min(samples, key=lambda s: abs(s[1] - y_code))
        found[label] = (text, [(g, face.class_of_gid(subset, names, g)) for g in gids])
    return found


def _page5_kaf(doc, face):
    """(big, cells) — the 86pt «كـــتاب» and the three 34pt cells ordered right to left (1, 2, 3 kashidas)."""
    page = doc[4]
    subset, names = _medium_subset(doc, 4)
    big, cells = None, []
    for trace in page.get_texttrace():
        text = "".join(chr(c[0]) for c in trace["chars"])
        if "ـ" not in text or "ك" not in text:
            continue
        gids = [c[1] for c in trace["chars"]]
        row = [(g, face.class_of_gid(subset, names, g)) for g in gids]
        if abs(trace["size"] - 86) < 1.0:
            big = (text, row)
        elif abs(trace["size"] - 34) < 1.0:
            cells.append((trace["bbox"][0], text, row))
    cells = [row for _x, _t, row in sorted(cells, key=lambda c: -c[0])]
    return big, cells


def feature_problems(pdf_path, face=None, oracle_cache=None):
    """Every mismatch between the shaped oracle and the glyph painted in the PDF, named by its row."""
    import pymupdf as fitz
    face = face or _Face(NAJD_MEDIUM)
    problems = []
    with fitz.open(pdf_path) as doc:
        drawn = _page6_samples(doc, face)
        for label, text, feats in FEATURE_SAMPLES:
            expected = _shape_names(face, text, feats)
            if label not in drawn:
                problems.append(f"{label}: no sample trace paired with its ss0x code on page 6")
                continue
            got_text, row = drawn[label]
            if len(row) != len(expected):
                problems.append(f"{label}: {len(row)} glyph(s) drawn, expected {len(expected)}")
                continue
            for i, (gid, cands) in enumerate(row):
                want = face.class_of_name(expected[i])
                if tuple(cands) != tuple(want):
                    problems.append(f"{label}: glyph {i} (gid {gid}) is {list(cands)}, expected "
                                    f"{expected[i]} = {list(want)}")
        big, cells = _page5_kaf(doc, face)
        expected_big = _shape_names(face, *KAF_BIG[:1], None)
        if big is None:
            problems.append("smart-kaf: no 86pt «كـــتاب» trace on page 5")
        else:
            for i, (gid, cands) in enumerate(big[1]):
                if i >= len(expected_big) or tuple(cands) != tuple(face.class_of_name(expected_big[i])):
                    want = expected_big[i] if i < len(expected_big) else f"#{i} extra"
                    problems.append(f"smart-kaf: glyph {i} (gid {gid}) is {list(cands)}, expected {want}")
            if len(big[1]) != len(expected_big):
                problems.append(f"smart-kaf: {len(big[1])} glyph(s) drawn, expected {len(expected_big)}")
        if len(cells) != 3:
            problems.append(f"kaf cells: {len(cells)} of 3 cells found on page 5")
        else:
            for k, (text, _feats) in enumerate(KAF_CELLS, 1):
                expected = _shape_names(face, text, None)
                row = cells[k - 1]
                if len(row) != len(expected):
                    problems.append(f"kaf cell {k}: {len(row)} glyph(s) drawn, expected {len(expected)}")
                    continue
                for i, (gid, cands) in enumerate(row):
                    if tuple(cands) != tuple(face.class_of_name(expected[i])):
                        problems.append(f"kaf cell {k}: glyph {i} (gid {gid}) is {list(cands)}, "
                                        f"expected {expected[i]}")
    return problems


def inject_default_kaf(src_pdf, dst_pdf, label="ss01"):
    """A hostile copy: the ss01 row's kaf CID is swapped for the default kaf.init glyph of the same face.

    The proof the check discriminates: a file that prints the default kaf on the ss01 row must FAIL, and
    fail by name. Returns the (old_cid, default_cid) it swapped.
    """
    import pikepdf
    import pymupdf as fitz
    with fitz.open(src_pdf) as doc:
        face = _Face(NAJD_MEDIUM)
        subset, names = _medium_subset(doc, 5)
        text, row_cids_drawn = None, None
        # label → sample gids via the same pairing the checker uses
        page = doc[5]
        codes, samples = [], []
        for trace in page.get_texttrace():
            t = "".join(chr(c[0]) for c in trace["chars"])
            y_mid = (trace["bbox"][1] + trace["bbox"][3]) / 2
            if re.fullmatch(r"ss01", t) and trace["size"] < 12:
                codes.append(y_mid)
            elif abs(trace["size"] - 40) < 1.0 and len(trace["chars"]) == 4 and t in ("باتك", "ءامس"):
                samples.append((y_mid, [c[1] for c in trace["chars"]]))
        if not codes:
            raise AssertionError("no ss01 code trace on page 6")
        y_code = codes[0]
        _y, sample_gids = min(samples, key=lambda s: abs(s[0] - y_code))
        kaf_gid = sample_gids[-1]
        default_gid = next(g for g in range(len(names))
                           if "kaf.init" in face.class_of_gid(subset, names, g)
                           and "ss01" not in " ".join(face.class_of_gid(subset, names, g)))
    with pikepdf.open(src_pdf) as pdf:
        page = pdf.pages[5]
        fonts = page["/Resources"]["/Font"]
        key, font = next((k, f) for k, f in fonts.items() if "Najd-Medium" in str(f.get("/BaseFont")))
        desc = font["/DescendantFonts"][0]
        m = desc.get("/CIDToGIDMap")
        gidmap = m.read_bytes() if isinstance(m, pikepdf.Stream) else None

        def cid_of(gid):
            if gidmap is None:
                return gid
            for c in range(len(gidmap) // 2):
                if int.from_bytes(gidmap[2 * c:2 * c + 2], "big") == gid:
                    return c
            raise AssertionError(f"gid {gid} is not reachable in the CIDToGIDMap")

        cid_old, cid_new = cid_of(kaf_gid), cid_of(default_gid)
        contents = page.Contents
        streams = list(contents) if isinstance(contents, pikepdf.Array) else [contents]
        swapped = 0
        for stream in streams:
            data = stream.read_bytes()
            def swap(match):
                nonlocal swapped
                hexstr = match.group(1).decode("ascii")
                if len(hexstr) % 4:
                    return match.group(0)
                cids = [hexstr[i:i + 4] for i in range(0, len(hexstr), 4)]
                if int(cids[-1], 16) != cid_old or any(int(c, 16) not in (cid_old,) for c in cids[-1:]):
                    return match.group(0)
                upper = cids[-1].isupper() or not cids[-1].islower()
                cids[-1] = ("%04X" if upper else "%04x") % cid_new
                swapped += 1
                return b"<" + "".join(cids).encode("ascii") + b"> Tj"
            data2 = re.sub(rb"<([0-9A-Fa-f]+)>\s*Tj", swap, data)
            if swapped and data2 != data:
                stream.write(data2)
        if not swapped:
            raise AssertionError("no visible Tj run carrying the ss01 kaf CID was found in page 6")
        pdf.save(dst_pdf)
    return cid_old, cid_new, swapped


VERSE_TOKENS = ["تمتع", "شميم", "عرار", "نجد", "فما", "بعد", "العشية", "القطار",
                "ألا", "حبذا", "نفحات", "ريا", "روضه"]


def _plain(text: str) -> str:
    """Text with direction controls, tatweel and Arabic marks removed — comparison without mark order."""
    for ch in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\t\r\n":
        text = text.replace(ch, " ")
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch == "\u0640" or cat in ("Mn", "Cf"):
            continue
        out.append(ch)
    return " ".join("".join(out).split())


def _matrix(pdf_path):
    """The six-reader text matrix on the feature pages (5, 6) and the vocalised page (8), for REPORT.md."""
    sys.path.insert(0, PROJ)
    from conformance import readers
    ok, missing = readers.available()
    out = {"pdf": os.path.basename(pdf_path), "readers": {}, "unavailable": {k: str(v) for k, v in missing.items()}}
    pages = [4, 5, 7]
    for name in readers.MATRIX:
        if name not in ok:
            continue
        per = readers.pages_many(name, [pdf_path])
        if per is None:
            out["readers"][name] = {"version": readers.version_of(name), "error": "pages_many unavailable"}
            continue
        text_pages = per[0] if isinstance(per[0], list) else per
        rows = {}
        for p in pages:
            body = text_pages[p] if p < len(text_pages) else ""
            plain = _plain(body)
            i1, i2, i3 = plain.find("تمتع"), plain.find("العشية"), plain.find("القطار")
            rows[f"p{p + 1}"] = {
                "chars": len(body),
                "has_kitab": "كتاب" in plain,
                "has_samaa": "سماء" in plain,
                "has_kashida_word": any(w in body for w in ("كـــتاب", "كــتاب", "كـتاب")),
                "verse_tokens": [t for t in VERSE_TOKENS if t in plain],
                "verse_logical_order": -1 not in (i1, i2, i3) and i1 < i2 < i3,
                "excerpt": body[:400],
            }
        out["readers"][name] = {"version": readers.version_of(name), "pages": rows}
    return out


@unittest.skipUnless(LOCAL_ONLY, SKIP_REASON)
class NajdGiftGlyphFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.face = _Face(NAJD_MEDIUM)

    def test_stylistic_sets_paint_their_own_glyphs(self):
        problems = [p for p in feature_problems(PDF, face=self.face) if not p.startswith("smart-kaf")
                    and not p.startswith("kaf cell")]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_smart_kaf_paints_flag_and_join_glyphs(self):
        problems = [p for p in feature_problems(PDF, face=self.face)
                    if p.startswith("smart-kaf") or p.startswith("kaf cell")]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_expected_classes_are_the_named_features(self):
        """The oracle really targets .ss01, kaf.init.long, .ss03, hamza.h2, hamza.h3 and the calt join."""
        names = {label: _shape_names(self.face, text, feats) for label, text, feats in FEATURE_SAMPLES}
        self.assertTrue(any(n.endswith(".ss01") for n in names["ss01"]), names["ss01"])
        self.assertIn("kaf.init.long", names["ss02"])
        self.assertNotIn("kaf.init.long", names["ss01"])
        self.assertTrue(any(n.endswith(".ss03") for n in names["ss03"]), names["ss03"])
        self.assertIn("hamza.h2", names["ss04"])
        self.assertIn("hamza.h3", names["ss05"])
        calt = _shape_names(self.face, *KAF_BIG[:1], None)
        self.assertIn("tatweel.flag", calt)
        self.assertIn("kaf.init.join", calt)

    def test_negative_injected_default_gid_fails_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            hostile = os.path.join(tmp, "ss01-default-kaf.pdf")
            cid_old, cid_new, swapped = inject_default_kaf(PDF, hostile, "ss01")
            self.assertNotEqual(cid_old, cid_new, "default and ss01 kaf resolved to the same CID")
            self.assertGreaterEqual(swapped, 1)
            problems = feature_problems(hostile, face=self.face)
            self.assertTrue(any(p.startswith("ss01:") for p in problems),
                            f"injected default GID was not caught by name: {problems}")


if __name__ == "__main__":
    if "--matrix" in sys.argv:
        json_path = None
        if "--json" in sys.argv:
            json_path = sys.argv[sys.argv.index("--json") + 1]
        payload = _matrix(PDF)
        text = json.dumps(payload, ensure_ascii=False, indent=1)
        if json_path:
            with open(json_path, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        print(text)
        raise SystemExit(0)
    unittest.main(verbosity=2)
