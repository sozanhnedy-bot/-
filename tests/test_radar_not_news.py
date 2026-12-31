"""فلتر «مش خبر»: الترند لازم يكون فيه حدث (قرار ٣١ ديسمبر).

الحادثة: الطابور اتلوث بترندات «كلام جميل عن بداية سنة جديدة 2027» و«عد تنازلي 2027»
و«فيلم حدوته» — كلها عدّت بوابة الكلمتين المميزتين لأنها كلام مش حدث.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class NotNewsTests(unittest.TestCase):
    def test_year_end_talk_is_not_news(self):
        self.assertTrue(radar.is_entertainment("كلام جميل عن بداية سنة جديدة 2027"))
        self.assertTrue(radar.is_entertainment("عد تنازلي 2027"))
        self.assertTrue(radar.is_entertainment("رسائل تهنئة بالعام الجديد"))

    def test_entertainment_trends_are_not_news(self):
        self.assertTrue(radar.is_entertainment("فيلم حدوته"))
        self.assertTrue(radar.is_entertainment("مسلسل جديد"))
        self.assertTrue(radar.is_entertainment("حفل مهرجان الأغنية"))

    def test_a_real_news_headline_is_not_entertainment(self):
        self.assertFalse(radar.is_entertainment("قرار بغلق طريق"))
        self.assertFalse(radar.is_entertainment("حريق في مصنع"))

    def test_an_event_is_required(self):
        self.assertTrue(radar.has_event("تركيا تعلن إخراج منظومة إس-400"))
        self.assertTrue(radar.has_event("غرامة 5 ملايين جنيه على شركة"))
        self.assertFalse(radar.has_event("رجوة الحسين"))

    def test_an_event_in_the_related_headlines_counts(self):
        """اسم علم لوحده مش حدث، لكن خبره بيقول الحدث — الرادار بيقرا الاتنين."""
        self.assertFalse(radar.has_event("نادي النجمة"))
        self.assertTrue(radar.has_event("نادي النجمة إعلان رحيل المدرب بالتراضي"))


if __name__ == "__main__":
    unittest.main()
