#!/usr/bin/env python3
"""Source-level guard for the Pure-Line Authoring Standard on najd-gift.html.

The headline claim «prose diacritised words = 0, vocalisation confined to page 8» must be a check that can
fail, not a printed fact sheet line: this test calls the facts producer, verifies the current source, and
plants a combining mark outside the declared showcase page / removes a page marker to prove the guard bites.
No PDF or font is needed — it runs in CI on the source alone.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, ".."))
for path in (PROJ, HERE):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault("PDF_SPEC", "najd_gift_spec")
import spec_loader  # noqa: E402
import najd_gift_facts as facts  # noqa: E402


class PureLineSourceGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = spec_loader.load("najd_gift_spec")
        cls.html_path = os.path.join(PROJ, cls.spec.SOURCE_HTML)
        with open(cls.html_path, encoding="utf-8") as fh:
            cls.raw = fh.read()
        cls.base = facts.source_diacritics(cls.raw)

    def test_current_source_is_pure(self):
        self.assertEqual([], facts.pure_line_problems(self.base, self.spec.PAGES,
                                                      self.spec.PURE_LINE_VOCALISED_PAGES))
        exempt = set(self.spec.PURE_LINE_VOCALISED_PAGES)
        self.assertEqual(0, sum(v for k, v in self.base.items() if k not in exempt))
        self.assertGreater(sum(self.base.get(k, 0) for k in exempt), 0)

    def test_planted_mark_outside_showcase_is_refused(self):
        marker = "القسم السابع"  # p9 eyebrow, outside the declared showcase page
        self.assertIn(marker, self.raw)
        mutated = self.raw.replace(marker, "القسمَ السابع", 1)
        counts = facts.source_diacritics(mutated)
        self.assertEqual(self.base[9] + 1, counts[9], "the planted mark should land on p9")
        self.assertEqual(self.base[8], counts[8], "p8 is untouched")
        problems = facts.pure_line_problems(counts, self.spec.PAGES, self.spec.PURE_LINE_VOCALISED_PAGES)
        self.assertTrue(any("prose" in p for p in problems), problems)

    def test_missing_page_marker_is_refused(self):
        self.assertIn("<!-- ٩ ·", self.raw)
        mutated = self.raw.replace("<!-- ٩ ·", "<!-- 9 ·", 1)  # ASCII 9 is not a page anchor -> p9 merges into p8
        counts = facts.source_diacritics(mutated)
        problems = facts.pure_line_problems(counts, self.spec.PAGES, self.spec.PURE_LINE_VOCALISED_PAGES)
        self.assertTrue(any("missing page marker" in p for p in problems), problems)


class PanelFactGuard(unittest.TestCase):
    """The panel/p9 facts must fail closed when a required invariant is missing or false."""

    @staticmethod
    def good():
        panel = {"p11_alt_present": True, "p12_alt_present": True, "caption_tags": 2,
                 "figure_tags": 5, "struct_error": ""}
        geometry = {
            "p11_panel": {"title": True, "word": True, "caption": True, "latin_absent": True},
            "p12_panel": {"title": True, "word": True, "caption": True, "latin_absent": True},
            "p9_source_attribution_removed": {"no_alreq": True, "no_unicode_naming_source": True},
            "p9_unicode_label": {"mupdf_exact": True},
            "p10_latin_absent": True,
        }
        return panel, geometry

    def test_good_facts_have_no_problem(self):
        panel, geometry = self.good()
        self.assertEqual([], facts.panel_fact_problems(panel, geometry))

    def test_missing_caption_is_refused(self):
        panel, geometry = self.good()
        panel["caption_tags"] = 0
        self.assertTrue(any("caption_tags" in p for p in facts.panel_fact_problems(panel, geometry)))

    def test_missing_word_is_refused(self):
        panel, geometry = self.good()
        geometry["p11_panel"]["word"] = False
        self.assertTrue(any("p11_panel.word" in p for p in facts.panel_fact_problems(panel, geometry)))

    def test_restored_attribution_is_refused(self):
        panel, geometry = self.good()
        geometry["p9_source_attribution_removed"]["no_alreq"] = False
        self.assertTrue(any("p9_source_attribution_removed.no_alreq" in p
                            for p in facts.panel_fact_problems(panel, geometry)))

    def test_struct_error_is_refused(self):
        panel, geometry = self.good()
        panel["struct_error"] = "no /StructTreeRoot"
        self.assertTrue(any("structure tree" in p for p in facts.panel_fact_problems(panel, geometry)))


if __name__ == "__main__":
    unittest.main()
