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


if __name__ == "__main__":
    unittest.main()
