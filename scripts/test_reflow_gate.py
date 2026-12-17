#!/usr/bin/env python3
"""Planted defects for the reflow-reader gate (scripts/reflow_gate.py).

No built PDF and no Node needed: the two engines are represented by the exact line records they return
(processed lines for PDFium, baseline-grouped items for pdf.js), and the gate's own rules must reject the
planted shape and accept the fixed shape.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import reflow_gate as gate  # noqa: E402


def fake_engines(pdfium_lines, pdfjs_lines, images=True):
    return {
        "pdfium": {"lines": [pdfium_lines], "images": [[{"x0": 0}] if images else []]},
        "pdfjs": {"lines": [pdfjs_lines], "images": [[{"count": 1}]] if images else [[]]},
    }


def line(text, size, y, order, x0=100.0):
    return {"text": text, "size": size, "y": y, "order": order, "x0": x0, "x1": x0 + 80,
            "bottom": y - 5, "top": y + size}


class ReflowGateRules(unittest.TestCase):
    DOC = {
        "panels": [{"page": 1, "caption": "لوحة مستوحاة من خط نجد", "word": "نجد"}],
        "display_numbers": [{"page": 1, "text": "١٦٥٬٩٠٧", "min_size": 40}],
        "back_cover": [{"page": 1, "title": "نجد", "min_size": 80}],
        "headings": [{"page": 1, "text": "مدقق الملفات", "min_size": 20, "body": "كل ملفات الخط"},
                     {"page": 1, "text": "OpenType Sanitizer", "min_size": 17}],
    }

    def test_new_draw_order_passes_and_old_order_fails(self):
        fixed = [line("لوحة نجد الأولى", 21, 700, 0), line("نجد", 150, 560, 1),
                 line("لوحة مستوحاة من خط نجد", 9.5, 68, 2)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(fixed, fixed))
        rules = {(f["rule"], f["engine"]) for f in findings}
        self.assertNotIn(("figure-caption-order", "pdfium"), rules)
        self.assertNotIn(("figure-caption-order", "pdfjs"), rules)
        old = [line("لوحة نجد الأولى", 21, 700, 0), line("لوحة مستوحاة من خط نجد", 9.5, 68, 1),
               line("نجد", 150, 560, 2)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(old, old))
        rules = {f["rule"] for f in findings}
        self.assertIn("figure-caption-order", rules)
        self.assertTrue(any("drawn before the overlay word" in f["message"] for f in findings))

    def test_caption_text_must_match(self):
        bad = [line("لوحة مستوحاة من خط نجد زائد", 9.5, 68, 2), line("نجد", 150, 560, 1)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(bad, bad))
        self.assertTrue(any(f["rule"] == "caption-text" for f in findings))

    def test_display_number_separation_bites(self):
        close = [line("١٦٥٬٩٠٧", 44, 634, 0), line("تركيبة زوجية", 10.5, 602.7, 1)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(close, close))
        self.assertTrue(any(f["rule"] == "display-number-separation" for f in findings))
        far = [line("١٦٥٬٩٠٧", 44, 634, 0), line("تركيبة زوجية", 10.5, 590, 1)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(far, far))
        self.assertFalse(any(f["rule"] == "display-number-separation" for f in findings))

    def test_verse_and_back_cover_rules_bite(self):
        doc = {"verse_pages": [1], "back_cover": self.DOC["back_cover"]}
        close = [line("ألا يا حبذا يا ريا الروض", 22, 592, 0, x0=270), line("فما بعد العشية من عرار", 22, 552, 1, x0=121),
                 line("نجد", 96, 531, 2), line("حرف من طين", 15, 475, 3, x0=240)]
        findings = gate.check_page(1, None, doc, fake_engines(close, close))
        rules = {f["rule"] for f in findings}
        self.assertIn("verse-line-separation", rules)
        self.assertIn("back-cover-title-separation", rules)

    def test_heading_floor_and_separation(self):
        old = [line("مدقق الملفات", 12, 512, 0), line("OpenType Sanitizer", 11, 489, 1),
               line("كل ملفات الخط", 10.5, 466, 2)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(old, old))
        self.assertEqual(4, sum(1 for f in findings if f["rule"] == "heading-size-floor"))
        new = [line("مدقق الملفات", 20, 507, 0), line("OpenType Sanitizer", 18, 478, 1),
               line("كل ملفات الخط", 10.5, 452, 2)]
        findings = gate.check_page(1, None, self.DOC, fake_engines(new, new))
        self.assertFalse(any(f["rule"] == "heading-size-floor" for f in findings))

    def test_waiver_only_hides_the_declared_rule(self):
        findings = [{"rule": "display-number-separation", "engine": "pdfium", "page": 10, "message": "m", "text": ""},
                    {"rule": "figure-caption-order", "engine": "pdfium", "page": 11, "message": "m", "text": ""}]
        kept, waived = gate.waive(findings, [{"rule": "display-number-separation", "page": 10, "reason": "why"}])
        self.assertEqual(1, len(waived))
        self.assertEqual(["figure-caption-order"], [f["rule"] for f in kept])

    def test_norm_strips_bidi_marks(self):
        self.assertEqual("لوحة نجد", gate.norm("\u200fلوحة\u200e  نجد\u061c"))

    def test_auto_shape_rules_fire_without_declaration(self):
        old = [line("نجد", 96, 531, 0), line("حرف من طين", 15, 475, 1),
               line("لوحة", 9.5, 300, 2)]
        findings = gate.check_page(1, None, {}, fake_engines(old, old))
        rules = {f["rule"] for f in findings}
        self.assertIn("figure-caption-order", rules)
        self.assertIn("back-cover-title-separation", rules)


if __name__ == "__main__":
    unittest.main()
