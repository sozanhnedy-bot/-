"""فقرات الأقسام: النص الخام من الموديل لازم يتحول فقرات قبل الفحص."""
import unittest

from newsroom import writer


class EnsureParagraphsTests(unittest.TestCase):
    def test_raw_text_becomes_paragraphs(self):
        raw = "الجملة الأولى هنا.\n\nالجملة التانية هنا.\n\nالجملة التالتة هنا.\n\nالجملة الرابعة هنا."
        out = writer.ensure_paragraphs(raw)
        self.assertEqual(out.count("<p"), 4)
        self.assertIn('<p dir="rtl">الجملة الأولى هنا.</p>', out)

    def test_line_separated_text_becomes_paragraphs(self):
        raw = "سطر أول\nسطر تاني\nسطر تالت\nسطر رابع"
        self.assertEqual(writer.ensure_paragraphs(raw).count("<p"), 4)

    def test_existing_paragraphs_are_left_alone(self):
        raw = '<p dir="rtl">واحد</p>\n<p dir="rtl">اتنين</p>'
        self.assertEqual(writer.ensure_paragraphs(raw), raw)

    def test_empty_input_stays_empty(self):
        self.assertEqual(writer.ensure_paragraphs("   "), "   ")


if __name__ == "__main__":
    unittest.main()
