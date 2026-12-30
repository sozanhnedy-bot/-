"""ترند بكلمة قصيرة بس هي الموضوع: «سد النهضة» خبر، مش ترند فاضي.

الحادثة (٣٠ ديسمبر): فلتر no_subject كان بيطلب كلمتين ≥٤ حروف، فـ«سد النهضة» اترمى
كأنه مش خبر — وهو أكبر موضوع مصري النهاردة. الشرط بقى ≥٣ حروف، أو كلمة من قايمة
قصيرة مقصورة على أسماء حدث/مكان/مورد (سد، حرب، نفق، غاز…). الحماية من الترندات
الفاضية فضلت من شرط الكلمتين (MIN_DISTINCTIVE_TOKENS).
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class ShortTopicTests(unittest.TestCase):
    def test_a_two_letter_topic_word_still_counts(self):
        tokens = radar.distinctive_tokens("سد النهضة")
        self.assertIn("سد", tokens)
        self.assertGreaterEqual(len(tokens), radar.MIN_DISTINCTIVE_TOKENS)

    def test_a_three_letter_place_counts(self):
        tokens = radar.distinctive_tokens("حرب غزة")
        self.assertIn("حرب", tokens)
        self.assertGreaterEqual(len(tokens), radar.MIN_DISTINCTIVE_TOKENS)

    def test_an_empty_trend_is_still_empty(self):
        # كلمة واحدة مش موضوع — الشرط ده هو اللي بيمنع الترندات الفاضية، مش الطول.
        self.assertLess(len(radar.distinctive_tokens("فيروس")), radar.MIN_DISTINCTIVE_TOKENS)
        self.assertLess(len(radar.distinctive_tokens("إعلام")), radar.MIN_DISTINCTIVE_TOKENS)
        self.assertEqual(radar.distinctive_tokens("7 يناير"), set())

    def test_the_short_word_list_is_topic_words_not_filler(self):
        self.assertIn("سد", radar.SHORT_TOPIC_NORMALIZED)
        self.assertIn("حرب", radar.SHORT_TOPIC_NORMALIZED)
        self.assertNotIn("في", radar.SHORT_TOPIC_NORMALIZED)


if __name__ == "__main__":
    unittest.main()
