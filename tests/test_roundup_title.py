"""عناوين اللف والدوران (تجميع أخبار في عنوان واحد) تترفض.

الملف ده كان مكتوب pytest (دوال test_ في مستوى الموديول)، والـCI بيشغّل
`python -m unittest discover -s tests`، فكان بيتجمّع صفر تست — يعني الحارس
ده ماكانش بيتنفذ في الـCI خالص. اتحوّل لـunittest.TestCase بنفس التغطية.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import publisher  # noqa: E402


class RoundupTitleTest(unittest.TestCase):
    def test_roundup_title_is_rejected(self):
        title = "تصريحات لكاسترو بعد هجوم هافانا وسباحة احتجاجية بمضيق هرمز وتطورات واشنطن وطهران"
        self.assertTrue(publisher.title_is_roundup(title))

    def test_comma_roundup_is_rejected(self):
        title = "قتلى في غزة، تطورات في السودان، واتفاق اقتصادي في آسيا"
        self.assertTrue(publisher.title_is_roundup(title))

    def test_single_story_with_and_passes(self):
        title = "الصين تتوعّد بإجراءات مضادة بعد حظر واشنطن سياراتها حتى 2042"
        self.assertFalse(publisher.title_is_roundup(title))

    def test_two_part_title_passes(self):
        title = "مقتل 13 فلسطينياً في غزة، وليبرمان يمهّل «مجلس السلام» حتى أبريل"
        self.assertFalse(publisher.title_is_roundup(title))

    def test_attribution_segment_is_not_a_story(self):
        title = "مقتل 13 في غزة، وإصابة 20 آخرين، حسب وزارة الصحة"
        self.assertFalse(publisher.title_is_roundup(title))

    def test_empty_title_passes(self):
        self.assertFalse(publisher.title_is_roundup(""))


if __name__ == "__main__":
    unittest.main()
