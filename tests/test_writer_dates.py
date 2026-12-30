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

from newsroom import common, editor, writer  # noqa: E402

REAL = "أعلن نادي القادسية يوم الإثنين الثامن من ديسمبر لعام ألفين و6 و20 عن وفاة زوجة مهاجمه."


class DateStaysArabicTests(unittest.TestCase):
    def test_the_prompt_no_longer_demands_latin_digits(self):
        self.assertNotIn("كل عدد تكتبه بالأرقام اللاتينية", writer.PROMPT)
        self.assertIn("التواريخ والأيام تفضل عربي", writer.PROMPT)

    def test_a_date_ordinal_is_not_turned_into_a_digit(self):
        # «الثامن» جزء من تاريخ، مش عدد قائم بذاته.
        self.assertNotIn(8, editor.written_numbers("الإثنين الثامن من ديسمبر"))

    def test_a_split_date_is_normalised_not_refused(self):
        # كان بيحمي: تاريخ مخلوط («ألفين و6 و20») ما يعدّيش للنشر. القاعدة لسه قايمة،
        # بس الحماية بقت التوحيد بدل الرفض (٣٠ ديسمبر): الرسّام بيحوّله لصيغة واحدة
        # قبل الفحص، فالبند ما يتحرقش على شكل كتابة. اللي اتحوّل مايقدرش يفضل مخلوط.
        split = editor.split_numbers(REAL)
        self.assertIn("ألفين و6", split)
        joined = editor.join_number_words(REAL)
        self.assertEqual(editor.split_numbers(joined), [], joined)
        self.assertIn("ألفين وستة وعشرين", joined)

    def test_a_number_outside_the_range_is_still_refused(self):
        # اللي التحويل ما يقدرش يوحّده (رقم أكبر من ٩٩) لسه بيترفض.
        bad = REAL.replace("ألفين و6 و20", "مليار و500")
        with self.assertRaises(common.RobotError) as caught:
            writer.validate({"title": "عنوان تجريبي طويل بما يكفي للفحص",
                             "html": "".join(f"<p>{bad}</p>" for _ in range(4)),
                             "text": bad, "labels": ["عالم"],
                             "sources": [{"name": "أ", "url": "https://a.example/1"}]},
                            {"sources": [{"name": "أ", "url": "https://a.example/1"},
                                         {"name": "ب", "url": "https://b.example/2"}]})
        self.assertIn("عدد مخلوط", str(caught.exception))

    def test_both_consistent_forms_pass(self):
        for text in ("لعام ألفين وستة وعشرين", "لعام 2026"):
            self.assertEqual(editor.split_numbers(text), [], text)

    def test_the_year_still_parses_when_it_is_written_in_words(self):
        self.assertEqual(editor.written_numbers("لعام ألفين و6 و20"), {2026: "ألفين و6 و20"})


if __name__ == "__main__":
    unittest.main()
