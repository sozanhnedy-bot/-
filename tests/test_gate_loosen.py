"""البوابات تمنع الكارثة مش النشر (قرار ٣١ ديسمبر).

الحادثة: جولة واحدة قفلت ٥ من ٦ بنود — ٢ تكرار و٢ طول و١ عناوين — والموقع محتاج
كمية. القاعدة الجديدة: أرضية الطول بتنزل للخبر الرفيع، والعنوان الناقص بيتولّد،
والتكرار الحرفي بس هو اللي بيمسك البند.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402


class LengthFloorTests(unittest.TestCase):
    def test_the_floor_is_one_number_for_every_item(self):
        """قرار ٢ يناير ٢٠٢٧: أرضية واحدة ٤٥٠، مفيش أرضية تانية للمادة الرفيعة."""
        for topic in ({}, {"source_words": 600}, {"source_words": 1200}):
            self.assertEqual(writer.min_article_words(topic), writer.MIN_WORDS)
        self.assertEqual(writer.MIN_WORDS, common.ARTICLE_MIN_WORDS)
        self.assertEqual(common.ARTICLE_MIN_WORDS, 330)

    def test_a_226_word_article_is_below_the_floor(self):
        floor = writer.min_article_words({"source_words": 700})
        self.assertGreater(floor, 226)


class HeadingTests(unittest.TestCase):
    def test_a_missing_heading_is_generated_from_the_section(self):
        html = "<p dir=\"rtl\">نص القسم الأول فيه تفاصيل الخبر.</p>"
        fixed = writer.ensure_section_headings(html)
        self.assertIn("<h2", fixed)
        self.assertIn(writer.REQUIRED_HEADINGS[0], fixed)

    def test_a_complete_article_is_left_alone(self):
        html = "".join(f'<h2 dir="rtl">{heading}</h2><p>نص</p>'
                       for heading in writer.REQUIRED_HEADINGS)
        self.assertEqual(writer.ensure_section_headings(html), html)


class LiteralRepetitionTests(unittest.TestCase):
    def test_six_identical_words_are_repetition(self):
        first = "قال رئيس الوزراء إن البرنامج الوطني للتحول الاقتصادي يبدأ الشهر القادم"
        second = "وأضاف أن البرنامج الوطني للتحول الاقتصادي يبدأ الشهر القادم بكل المحافظات"
        self.assertTrue(writer.shares_six_words(first, second))

    def test_same_topic_without_identical_words_is_not_repetition(self):
        first = "حقق ليفربول الفوز على أستون فيلا بخمسة أهداف مقابل هدفين في فيلا بارك"
        second = "المباراة شهدت طرد المدافع تايرون مينغز بعد مراجعة تقنية الفيديو"
        self.assertFalse(writer.shares_six_words(first, second))


if __name__ == "__main__":
    unittest.main()
