"""اتجاه النص: dir لازم تكون rtl/ltr/auto، والتحريف بحروف عربية يتصلّح.

الحادثة: الموديل كتب dir="رتل" وdir="رمل" (rtl/ltr على كيبورد عربي)، والقيمة دي مش
صالحة فالمتصفح بيتجاهلها — يعني كل البوستات الآلية كانت من غير اتجاه صريح.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, publisher, writer  # noqa: E402


class NormalizeDirectionTests(unittest.TestCase):
    def test_arabic_keyboard_values_become_rtl(self):
        self.assertEqual(common.normalize_direction('<p dir="رتل">نص</p>'), '<p dir="rtl">نص</p>')
        self.assertEqual(common.normalize_direction('<p dir="رمل">نص</p>'), '<p dir="rtl">نص</p>')

    def test_valid_values_are_kept(self):
        for value in ("rtl", "ltr", "auto"):
            html = '<p dir="%s">نص</p>' % value
            self.assertEqual(common.normalize_direction(html), html)

    def test_uppercase_is_lowered(self):
        self.assertEqual(common.normalize_direction('<p dir="RTL">نص</p>'), '<p dir="rtl">نص</p>')

    def test_unknown_value_falls_back_to_rtl(self):
        self.assertEqual(common.normalize_direction('<p dir="ar">نص</p>'), '<p dir="rtl">نص</p>')

    def test_unquoted_value_is_fixed(self):
        self.assertEqual(common.normalize_direction('<p dir=رتل>نص</p>'), '<p dir=rtl>نص</p>')

    def test_other_attributes_are_untouched(self):
        html = '<p dir="رتل" class="x" title="عنوان">نص</p>'
        self.assertEqual(common.normalize_direction(html),
                         '<p dir="rtl" class="x" title="عنوان">نص</p>')

    def test_style_direction_is_untouched(self):
        html = '<p style="direction:rtl">نص</p>'
        self.assertEqual(common.normalize_direction(html), html)

    def test_writer_clean_html_normalizes(self):
        html = writer.clean_html('<p dir="رتل">أ</p><p dir="رمل">ب</p><p dir="رتل">ج</p><p dir="رتل">د</p>')
        self.assertNotIn("رتل", html)
        self.assertNotIn("رمل", html)
        self.assertEqual(html.count('dir="rtl"'), 4)

    def test_publisher_content_normalizes_existing_item(self):
        content = publisher.build_content({"title": "عنوان", "html": '<p dir="رتل">نص</p>'},
                                          {"url": "https://sozanhnedy-bot.github.io/-/a.jpg",
                                           "caption": "صورة", "credit": ""})
        self.assertIn('<p dir="rtl">نص</p>', content)
        self.assertNotIn("رتل", content)


if __name__ == "__main__":
    unittest.main()
