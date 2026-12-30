"""سقف الرياضة للتنويع مش للفرملة: ٤ في اليوم بدل ٢.

القرار (٣٠ ديسمبر): السقف ٢ رمى ٣ مواضيع كورة حقيقية في ليلة واحدة، والسكة فضلت
فاضية ٦ ساعات. القاعدة: أي سقف بيمنع مادة حقيقية إنها تنشر يترفع.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class SportsCapTests(unittest.TestCase):
    def test_the_cap_is_four(self):
        self.assertEqual(radar.SPORTS_DAILY_CAP, 4)

    def test_the_cap_still_exists_for_variety(self):
        # مفيش سقف خالص معناه كورة طول اليوم؛ السقف فاضل، بس مشدود لفوق.
        self.assertLessEqual(radar.SPORTS_DAILY_CAP, 6)

    def test_sports_titles_are_still_recognised(self):
        self.assertTrue(radar.sports_topic({"trend": {"title": "الأهلي والزمالك في الدوري"}}))
        self.assertFalse(radar.sports_topic({"trend": {"title": "أسعار البنزين في مصر"}}))


if __name__ == "__main__":
    unittest.main()
