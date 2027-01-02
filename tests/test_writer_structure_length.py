"""هيكل المقال لازم يسمح بالطول المطلوب (قرار ٢ يناير ٢٠٢٧).

الحادثة: 0018 عنده ٤٣٢١ حرف مادة خام، والكاتب طلّع ٢٤٩ كلمة. السبب مش الموديل —
البرومبت نفسه كان بيطلب ٥–٦ فقرات (مقدمة + ٢–٣ حقائق + خلفية + اللي بعده)، وده
بيوقع في ٢٠٠–٢٥٠ كلمة، وفي نفس الوقت بيطلب ٣٣٠ كلمة على الأقل. الموديل بيمشي على
الهيكل، فالرقم كان بيتكسر من غير ما حد ياخد باله.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402


def structure_counts() -> dict:
    """أقل عدد فقرات بيطلبه البرومبت في كل قسم."""
    text = writer.PROMPT
    found = {}
    for key, pattern in {
            "facts": r"الحقائق</h2> ثم ([\u0660-\u0669\d]+) إلى ([\u0660-\u0669\d]+) فقرات",
            "background": r"الخلفية</h2> ثم ([\u0660-\u0669\d]+) إلى ([\u0660-\u0669\d]+) فقرة",
            "next": r"اللي بعده</h2> ثم ([\u0660-\u0669\d]+) إلى ([\u0660-\u0669\d]+) فقرة",
    }.items():
        match = re.search(pattern, text)
        if match:
            found[key] = int(match.group(1))
    return found


class StructureLengthTests(unittest.TestCase):
    def test_the_paragraph_count_can_reach_the_floor(self):
        """٥ فقرات حقائق + خلفية + اللي بعده تكفي ٣٣٠ كلمة بفقرات ٤٥ كلمة.

        الحساب: مقدمة ٣–٤ جمل ≈ ٥٠ كلمة + ٥ فقرات حقائق + فقرة خلفية + فقرة
        «اللي بعده» = ٣٦٥ كلمة. بـ٤ فقرات بس كان الطالع ٣٢٠، يعني تحت الأرضية.
        """
        counts = structure_counts()
        self.assertEqual(counts.get("facts"), 5)
        paragraphs = counts["facts"] + counts["background"] + counts["next"] + 1
        self.assertGreaterEqual(paragraphs * 45, writer.MIN_WORDS)

    def test_the_prompt_tells_the_writer_to_expand_not_to_pad(self):
        self.assertIn("3ب.", writer.PROMPT)
        self.assertIn("ناقص فقرات، مش ناقص كلام", writer.PROMPT)
        self.assertIn("ممنوع تعوّض النقص بجملة عامة", writer.PROMPT)

    def test_the_density_rule_survives(self):
        self.assertIn("ممنوع فقرة تحليل", writer.PROMPT)


if __name__ == "__main__":
    unittest.main()
