"""سقف الرياضة للتنويع مش للفرملة: ٦ في اليوم بدل ٢، والتنويع بقاعدة الفريق.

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
    def test_the_cap_is_six(self):
        self.assertEqual(radar.SPORTS_DAILY_CAP, 6)

    def test_the_same_club_twice_in_a_day_is_blocked(self):
        """قرار ٣١ ديسمبر: رفع السقف لـ٦ مع منع موضوعين عن نفس الفريق/المباراة."""
        queue = {"items": [{"created_at": radar.common.iso()[:10] + "T00:00:00Z",
                            "topic": {"title": "الأهلي يهزم الزمالك في الدوري"}}]}
        same = radar.sports_signature({"title": "الأهلي يتعاقد مع مدرب جديد"})
        self.assertTrue(same & radar.sports_signatures_today(queue))
        other = radar.sports_signature({"title": "ليفربول يهزم أرسنال"})
        self.assertFalse(other & radar.sports_signatures_today(queue))

    def test_the_cap_still_exists_for_variety(self):
        self.assertLessEqual(radar.SPORTS_DAILY_CAP, 6)

    def test_sports_titles_are_still_recognised(self):
        self.assertTrue(radar.sports_topic({"trend": {"title": "الأهلي والزمالك في الدوري"}}))
        self.assertFalse(radar.sports_topic({"trend": {"title": "أسعار البنزين في مصر"}}))


if __name__ == "__main__":
    unittest.main()
