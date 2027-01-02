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
    def test_the_intro_and_facts_are_one_section(self):
        # ٣٠ ديسمبر: قسمين بيكتبوا نفس الحاجة = فحص تكرار بيرفض، أو مقدمة بتترمي
        # فينزل الطول (٣٨٣ → ٢٨٩ في المتوسط). بقوا قسم واحد بيفتح الخبر ويحكي التفاصيل.
        brief = writer.SECTION_PLAN[0][1]
        self.assertIn("المقدمة والحقائق", brief)
        self.assertIn("افتح الخبر بأهم ما فيه", brief)
        self.assertIn("من غير تكرار", brief)

    def test_the_old_instructions_are_gone(self):
        brief = writer.SECTION_PLAN[0][1]
        self.assertNotIn("من الزاوية اللي تهم القارئ", brief)
        self.assertNotIn("٣ إلى ٤ جمل", brief)

    def test_the_plan_has_three_sections_with_the_required_headings(self):
        # قرار ٢ يناير ٢٠٢٧: «ليه يهمك» اتشال. بريفه كان بيطلب قسم «من غير أي معلومة
        # جديدة»، وبوابة الكثافة بترفض أي فقرة «من غير معلومة جديدة» — يعني القسم ده
        # كان بيضمن الرفض. نفس سبب شيل «قراءة غرفة الأخبار» في ٣٠ ديسمبر.
        headings = [heading for heading, _ in writer.SECTION_PLAN]
        self.assertEqual(len(writer.SECTION_PLAN), 3)
        self.assertNotIn("ليه يهمك", headings)
        for required in writer.REQUIRED_HEADINGS:
            self.assertIn(required, headings)

    def test_no_section_asks_for_text_without_information(self):
        # التناقض اللي وقّع البنود: قسم مطلوب منه صريح إنه بلا معلومة، وبوابة بترفض
        # الفقرة اللي بلا معلومة. مفيش بريف يقول «من غير معلومة» تاني.
        for heading, brief in writer.SECTION_PLAN:
            self.assertNotIn("من غير أي معلومة", brief)

    def test_the_other_briefs_still_carry_their_own_job(self):
        briefs = {heading: brief for heading, brief in writer.SECTION_PLAN}
        self.assertIn("الأرقام والأسماء والتفاصيل", briefs["الحقائق"])
        self.assertIn("السياق", briefs["الخلفية"])


if __name__ == "__main__":
    unittest.main()
