"""الكاتب بيتعلّم القاعدة قبل البوابة (قرار ٢ يناير ٢٠٢٧).

البوابة بتكتشف الحشو بعد ما يتكتب. الوقاية إن البرومبت نفسه يقول للكاتب: كل فقرة
بمعلومة، ومفيش فقرة تحليل عام — والمقال الأقصر بمعلومة أنضف من الأطول بكلام.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402

RULE = "كل فقرة لازم تحمل رقم أو اسم أو تاريخ أو حدث"


class DensityPromptTest(unittest.TestCase):
    def test_the_writing_prompt_carries_the_rule(self):
        self.assertIn(RULE, writer.PROMPT)

    def test_the_extension_prompt_carries_the_rule_too(self):
        """التمديد أخطر مكان: بيوسّع مقال قصير، فلو ما قالش القاعدة هيزوّد كلام."""
        self.assertIn(RULE, writer.EXTEND_PROMPT)

    def test_the_rule_names_the_forbidden_kind_of_paragraph(self):
        # النص في البرومبت ملفوف على سطور، فبنوحّد المسافات قبل المطابقة.
        flat_prompt = " ".join(writer.PROMPT.split())
        flat_extend = " ".join(writer.EXTEND_PROMPT.split())
        self.assertIn("تحليل عام", flat_prompt)
        self.assertIn("تحليل عام", flat_extend)

    def test_the_rule_says_shorter_with_information_is_better(self):
        self.assertIn("الأقصر بمعلومة أنضف", writer.PROMPT)


if __name__ == "__main__":
    unittest.main()
