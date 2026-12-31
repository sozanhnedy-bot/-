"""بوابة الأهمية (قرار ١ يناير): «الأخبار المهمة بس».

علاء: «هتشتغل الأخبار المهمة بس… مش أي خبر ملوش لازمة وتحطه وخلاص». المعيار:
قرار رسمي أو أمن أو حرب أو اقتصاد كلي أو كارثة أو صحة عامة. الرياضة العادية
والروتين المحلي والترفيه مايدخلوش. ولو مش متأكد، يبقى مش مهم.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import radar  # noqa: E402


class ImportanceTests(unittest.TestCase):
    def test_an_official_decision_is_important(self):
        self.assertTrue(radar.importance("قرار جمهوري بزيادة الحد الأدنى للأجور")[0])

    def test_a_security_or_war_story_is_important(self):
        self.assertTrue(radar.importance("غارة إسرائيلية على مواقع في جنوب لبنان")[0])
        self.assertTrue(radar.importance("اشتباكات على الحدود السودانية")[0])

    def test_a_macro_economy_story_is_important(self):
        self.assertTrue(radar.importance("البنك المركزي يرفع أسعار الفائدة")[0])
        self.assertTrue(radar.importance("تضخم مصر يتراجع للشهر الثالث")[0])

    def test_a_disaster_is_important(self):
        self.assertTrue(radar.importance("زلزال بقوة 6 درجات يضرب شمال تركيا")[0])

    def test_ordinary_sports_is_not_important(self):
        self.assertFalse(radar.importance("ريال مدريد يفوز على إشبيلية بهدفين")[0])

    def test_a_major_sports_event_is_important(self):
        self.assertTrue(radar.importance("منتخب مصر يتأهل لكأس العالم")[0])

    def test_entertainment_and_routine_local_news_are_not_important(self):
        self.assertFalse(radar.importance("أحمد حلمي يستعد لفيلم جديد")[0])
        self.assertFalse(radar.importance("افتتاح فرع جديد لمطعم في المعادي")[0])

    def test_the_reason_is_recorded(self):
        ok, why = radar.importance("قرار وزاري بغلق المصانع المخالفة")
        self.assertTrue(ok)
        self.assertIn("أثر", why)


if __name__ == "__main__":
    unittest.main()
