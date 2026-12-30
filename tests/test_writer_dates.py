"""التواريخ تفضل عربي — من المقال اللي نزل فعلاً في ٣٠ ديسمبر.

المقال (NR-20261230-0005، blog-post_892) طلع فيه «يوم الإثنين الثامن و20 من ديسمبر لعام
ألفين و6 و20»: الكاتب بيخلط كلام عربي بأرقام لاتينية في نفس التركيب، والسبب سطر في
البرومبت كان بيطلب أرقام لاتينية لكل عدد. السطر اتشال، والتاريخ رجع عربي.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import editor, writer  # noqa: E402

REAL = "أعلن نادي القادسية يوم الإثنين الثامن من ديسمبر لعام ألفين و6 و20 عن وفاة زوجة مهاجمه."


class DateStaysArabicTests(unittest.TestCase):
    def test_the_prompt_no_longer_demands_latin_digits(self):
        self.assertNotIn("كل عدد تكتبه بالأرقام اللاتينية", writer.PROMPT)
        self.assertIn("التواريخ والأيام تفضل عربي", writer.PROMPT)

    def test_a_date_ordinal_is_not_turned_into_a_digit(self):
        # «الثامن» جزء من تاريخ، مش عدد قائم بذاته.
        self.assertNotIn(8, editor.written_numbers("الإثنين الثامن من ديسمبر"))

    def test_the_year_is_normalised_and_the_date_stays(self):
        fixed = writer.use_digits(REAL, {8, 6, 20, 2026})
        self.assertIn("الثامن من ديسمبر", fixed)
        self.assertIn("2026", fixed)
        self.assertNotIn("ألفين و6 و20", fixed)

    def test_a_mixed_phrase_is_not_left_as_it_is(self):
        # «ألفين و6 و20» = 2026: التركيب بيتقرا صح بدل ما يفضل مخلوط.
        self.assertEqual(editor.written_numbers("لعام ألفين و6 و20"), {2026: "ألفين و6 و20"})


if __name__ == "__main__":
    unittest.main()
