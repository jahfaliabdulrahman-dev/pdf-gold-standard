#!/usr/bin/env python3
"""`form_font(pdf, spec=None)` — the default face is byte-identical, and a spec can bring its own.

Part 1 (always runs): with no spec the embedded form face is the house IBM Plex Sans Arabic and the
resource key is `/PlexForm` — the value the guide and the report already declare.
Part 2 (always runs): a spec that declares another name and key drives BOTH the returned key and the
embedded BaseFont, and the full `feature_acroform` path writes `/DA` naming that key with the font in /DR
— so the override is wired, not just stored.
Part 3 (only where the licensed font sits, i.e. the owner's Mac): the magazine's own `/NajdForm` +
`/Najd-Regular` embeds the complete Najd-Regular.ttf. The face is «All rights reserved» and is not
shipped, so this half prints a NAMED skip on CI instead of pretending to pass.
"""
import io
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
if PROJ not in sys.path:
    sys.path.insert(0, PROJ)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import pikepdf  # noqa: E402

import postprocess  # noqa: E402
import spec_loader  # noqa: E402

NAJD_TTF = os.path.join(PROJ, "najd", "Najd-Regular.ttf")


def blank_document() -> pikepdf.Pdf:
    """A one-page tagged document with an empty ParentTree — the minimum feature_acroform walks."""
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page(page_size=(595, 842))
    page.obj["/StructParents"] = 0
    page.obj["/Annots"] = pikepdf.Array()
    st = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.StructTreeRoot,
        K=pikepdf.Array([pikepdf.Dictionary(Type=pikepdf.Name("/StructElem"), S=pikepdf.Name.Document)]),
        ParentTree=pikepdf.Dictionary(Nums=pikepdf.Array()),
    ))
    pdf.Root["/StructTreeRoot"] = st
    return pdf


def embedded_face(font) -> tuple[str, int]:
    """(BaseFont without slash, embedded FontFile2 length) of a Type0 form font."""
    base = str(font["/BaseFont"]).lstrip("/")
    stream = font["/DescendantFonts"][0]["/FontDescriptor"]["/FontFile2"]
    return base, len(stream.read_bytes())


class FormFontDefaults(unittest.TestCase):
    def test_default_key_and_face_are_unchanged(self):
        with pikepdf.Pdf.new() as pdf:
            font, key = postprocess.form_font(pdf)
            self.assertEqual(key, "/PlexForm")
            base, size = embedded_face(font)
            self.assertEqual(base, "IBMPlexSansArabic-Regular")
            self.assertEqual(size, os.path.getsize(postprocess.FORM_FONT_PATH))
            self.assertIn("/ToUnicode", font)

    def test_documents_without_the_keys_keep_the_old_behaviour(self):
        # The guide and the report must not acquire a new form face by accident.
        for name in ("nav_spec", "report_spec", "report_print_spec"):
            spec = spec_loader.load(name)
            self.assertEqual(getattr(spec, "FORM_FONT_KEY", "/PlexForm"), "/PlexForm", name)
            self.assertEqual(getattr(spec, "FORM_FONT_NAME", "/IBMPlexSansArabic-Regular"),
                             "/IBMPlexSansArabic-Regular", name)


class FormFontOverride(unittest.TestCase):
    def _spec_module(self, **attrs) -> types.ModuleType:
        mod = types.ModuleType("_test_form_font_spec")
        for k, v in attrs.items():
            setattr(mod, k, v)
        return mod

    def test_spec_supplies_key_and_name(self):
        spec = self._spec_module(
            FORM_FONT_PATH=postprocess.FORM_FONT_PATH,
            FORM_FONT_NAME="/ProbeFormFace",
            FORM_FONT_KEY="/ProbeForm",
        )
        with pikepdf.Pdf.new() as pdf:
            font, key = postprocess.form_font(pdf, spec=spec)
            self.assertEqual(key, "/ProbeForm")
            base, size = embedded_face(font)
            self.assertEqual(base, "ProbeFormFace")
            self.assertEqual(size, os.path.getsize(postprocess.FORM_FONT_PATH))

    def test_acroform_feature_writes_da_and_dr_from_the_spec(self):
        """The call site passes the loaded spec: /DA names its key and /DR holds its font."""
        spec = self._spec_module(
            PAGES=1,
            ACROFORM_FIELDS=[{"name": "probe", "tu": "حقل اختبار", "page": 0, "rect": [60, 80, 360, 112]}],
            FORM_FONT_PATH=postprocess.FORM_FONT_PATH,
            FORM_FONT_NAME="/ProbeFormFace",
            FORM_FONT_KEY="/ProbeForm",
        )
        name = "_test_form_font_spec_across_feature"
        spec.__name__ = name
        sys.modules[name] = spec
        old = os.environ.get("PDF_SPEC")
        os.environ["PDF_SPEC"] = name
        try:
            pdf = blank_document()
            postprocess.feature_acroform(pdf, {})
            da = str(pdf.Root.AcroForm["/DA"])
            self.assertTrue(da.startswith("/ProbeForm "), da)
            dr_fonts = pdf.Root.AcroForm["/DR"]["/Font"]
            self.assertIn("/ProbeForm", dr_fonts)
            base, _size = embedded_face(dr_fonts["/ProbeForm"])
            self.assertEqual(base, "ProbeFormFace")
            self.assertEqual(str(pdf.pages[0].obj["/Annots"][0]["/DA"]), da)
        finally:
            sys.modules.pop(name, None)
            if old is None:
                os.environ.pop("PDF_SPEC", None)
            else:
                os.environ["PDF_SPEC"] = old

    @unittest.skipUnless(os.path.exists(NAJD_TTF),
                         "najd/Najd-Regular.ttf is not shipped (licence: All rights reserved) — local only")
    def test_najd_gift_spec_embeds_the_complete_najd_regular(self):
        spec = spec_loader.load("najd_gift_spec")
        self.assertEqual(spec.FORM_FONT_NAME, "/Najd-Regular")
        self.assertEqual(spec.FORM_FONT_KEY, "/NajdForm")
        with pikepdf.Pdf.new() as pdf:
            font, key = postprocess.form_font(pdf, spec=spec)
            self.assertEqual(key, "/NajdForm")
            base, size = embedded_face(font)
            self.assertEqual(base, "Najd-Regular")
            self.assertEqual(size, os.path.getsize(NAJD_TTF))


if __name__ == "__main__":
    unittest.main(verbosity=2)
