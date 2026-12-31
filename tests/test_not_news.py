"""مواضيع مش أخبار: تتشال قبل الترتيب (قرار ٣١ ديسمبر).

الحادثة: «توقعات الأبراج لعام 2027» نزل منشور لأن مادة الخلاصة طويلة والرادار بقى
يرتّب بحجم المادة. القاعدة: الأبراج/الفيديو/البث المباشر/نتائج المباريات اللحظية/
أسعار العملات اليومية تتشال قبل الترتيب، فترتيب المادة يرجع للأخبار الحقيقية.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class NotNewsTests(unittest.TestCase):
    def test_horoscopes_are_not_news(self):
        self.assertIsNotNone(radar.not_news("توقعات الأبراج لعام 2027"))
        self.assertIsNotNone(radar.not_news("حظك اليوم مع برج الثور"))

    def test_daily_repeats_are_not_news(self):
        for title in ("فيديو: لحظة سقوط المبنى",
                      "مشاهدة مباراة الأهلي والزمالك",
                      "بث مباشر لمؤتمر الصحف",
                      "نتائج مباريات الدوري الإنجليزي لحظة بلحظة",
                      "أسعار العملات اليوم في مصر"):
            self.assertIsNotNone(radar.not_news(title), title)

    def test_real_news_passes(self):
        for title in ("استنفار أمني مصري لاحتفالات رأس السنة",
                      "ليفربول يقلب الطاولة على أستون فيلا بخماسية",
                      "الحكومة تعلن تفاصيل البرنامج الوطني للتحول الاقتصادي"):
            self.assertIsNone(radar.not_news(title), title)


if __name__ == "__main__":
    unittest.main()
