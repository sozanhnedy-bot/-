"""الرادار يقبل ترند بس لو عنوانه جملة خبرية (٢ يناير ٢٠٢٧).

الحادثة: ترند اسمه «الإمارات العربية المتحدة» عدّى كبند NR-20270102-0014، والحدث
الحقيقي (رصد تهديد صاروخي) كان في ملخص المصادر مش في العنوان. القرار: اسم دولة أو
موضوع عام مايتحولش لبند أصلًا — العنوان جملة خبرية من البداية، مش اسم يتصلّح بعدين.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class BareEntityTest(unittest.TestCase):
    def test_a_country_name_is_not_a_headline(self):
        self.assertIsNotNone(radar.not_a_headline("الإمارات العربية المتحدة"))
        self.assertIsNotNone(radar.not_a_headline("السعودية"))
        self.assertIsNotNone(radar.not_a_headline("قطر"))
        self.assertIsNotNone(radar.not_a_headline("غزة"))

    def test_a_topic_without_an_event_is_not_a_headline(self):
        self.assertIsNotNone(radar.not_a_headline("دولة الإمارات"))

    def test_a_place_with_a_real_object_is_left_to_the_event_gate(self):
        """«مصفاة جازان السعودية» عنوان حقيقي قصير — الخبر في الكلمة التانية."""
        self.assertIsNone(radar.not_a_headline("مصفاة جازان السعودية"))

    def test_a_channel_or_newspaper_name_is_not_a_headline(self):
        """0019: الرادار طلب بند عنوانه «سكاي نيوز عربية»."""
        self.assertIsNotNone(radar.not_a_headline("سكاي نيوز عربية"))
        self.assertIsNotNone(radar.not_a_headline("الجزيرة مباشر"))

    def test_a_person_name_is_not_a_headline(self):
        self.assertIsNotNone(radar.not_a_headline("محمد سامي"))
        self.assertIsNotNone(radar.not_a_headline("شاروخان"))


class RealHeadlineTest(unittest.TestCase):
    def test_real_news_titles_still_pass(self):
        titles = [
            "إيران تعلن تعرض منشأة فوردو النووية لهجوم أمريكي إسرائيلي",
            "قطر تعلن التصدي لهجمات جوية معادية",
            "الجيش الكويتي يعلن التصدي لهجمات إيرانية",
            "ترامب بعد استهداف خامنئي: سنعرف مصيره خلال يوم أو اثنين",
            "السعودية تدين الاعتداءات الإيرانية على محافظة الخرج وتؤكد حقها في الدفاع عن أراضيها",
            "حادث تصادم قطارين",
        ]
        for title in titles:
            self.assertIsNone(radar.not_a_headline(title), title)


if __name__ == "__main__":
    unittest.main()
