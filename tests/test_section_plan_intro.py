"""بريف المقدمة: زاوية تفتح الخبر، مش ملخص للأقسام اللي بعده.

الحادثة (٣٠ ديسمبر، NR-20261230-0015 «عمرو قلاوة»): البريف القديم كان بيطلب «٣ إلى ٤
جمل تقول إيه اللي حصل، مين، ومتى» — نفس محتوى «الحقائق» و«الخلفية». فالمقال بيطلع
بمقدمة بتلخّص اللي بعدها، وفحص تكرار الأقسام رفضه مرتين: (المقدمة×الخلفية) ثم
(المقدمة×الحقائق + المقدمة×الخلفية). الإصلاح في البريف، والفحص ما اتلمسش.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402


class IntroBriefTests(unittest.TestCase):
    def test_the_intro_asks_for_an_angle_not_a_summary(self):
        brief = writer.SECTION_PLAN[0][1]
        self.assertIn("جملة أو جملتين تفتح الخبر من الزاوية اللي تهم القارئ", brief)
        self.assertIn("من غير رقم أو اسم أو تفصيل موجود في الأقسام التانية", brief)

    def test_the_old_summary_instruction_is_gone(self):
        brief = writer.SECTION_PLAN[0][1]
        self.assertNotIn("إيه اللي حصل", brief)
        self.assertNotIn("مين، ومتى", brief)

    def test_the_plan_still_has_five_sections_with_the_required_headings(self):
        headings = [heading for heading, _ in writer.SECTION_PLAN]
        self.assertEqual(len(writer.SECTION_PLAN), 5)
        for required in writer.REQUIRED_HEADINGS:
            self.assertIn(required, headings)

    def test_the_other_briefs_still_carry_their_own_job(self):
        briefs = {heading: brief for heading, brief in writer.SECTION_PLAN}
        self.assertIn("الأرقام والأسماء والتفاصيل", briefs["الحقائق"])
        self.assertIn("السياق", briefs["الخلفية"])
        self.assertIn("من غير أي معلومة جديدة", briefs["ليه يهمك"])


if __name__ == "__main__":
    unittest.main()
