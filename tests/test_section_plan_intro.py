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
    def test_the_intro_opens_with_the_lead_fact(self):
        # النسخة الأولى منعت الرقم والاسم تمامًا، فالموديل مالوش مادة ورماها
        # والمقال خسر المقدمة (٣٠ ديسمبر). المقدمة بتفتح بأهم ما في الخبر.
        brief = writer.SECTION_PLAN[0][1]
        self.assertIn("جملة أو جملتين تفتح الخبر بأهم ما فيه", brief)
        self.assertIn("مين/إيه اللي حصل", brief)
        self.assertIn("من غير ما تعيد شرح التفاصيل اللي في الأقسام التانية", brief)

    def test_the_old_instructions_are_gone(self):
        brief = writer.SECTION_PLAN[0][1]
        self.assertNotIn("من الزاوية اللي تهم القارئ", brief)
        self.assertNotIn("٣ إلى ٤ جمل", brief)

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
