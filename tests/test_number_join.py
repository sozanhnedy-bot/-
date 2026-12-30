"""الأعداد المخلوطة بتتوحّد بدل ما ترمي المقال (٣٠ ديسمبر).

الحادثة: الكاتب كتب «ألفين و7» و«سبعة و20»، والحارس رمى المقالات فالبند اتبلوك
(0013) وواحد وقف (0014) والموقع ما نشرش. التحويل لفظي بحت: 7 → سبعة، 20 → عشرين،
فمفيش رقم معناه بيتغير — والقاعدة (العدد يتكتب بصيغة واحدة) لسه قايمة.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import editor  # noqa: E402


class JoinNumberWordsTests(unittest.TestCase):
    def test_a_year_suffix_becomes_a_word(self):
        self.assertEqual(editor.join_number_words("لعام ألفين و7"), "لعام ألفين وسبعة")

    def test_a_tens_digit_becomes_a_word(self):
        self.assertEqual(editor.join_number_words("السبت سبعة و20 من ديسمبر"),
                         "السبت سبعة وعشرين من ديسمبر")

    def test_the_published_failure_becomes_one_form(self):
        self.assertEqual(editor.join_number_words("ألفين و6 و20"), "ألفين وستة وعشرين")

    def test_nothing_mixed_is_left_to_flag(self):
        for text in ("ألفين و7", "سبعة و20", "ألفين و6 و20", "ألفين و30"):
            self.assertEqual(editor.split_numbers(editor.join_number_words(text)), [], text)

    def test_a_big_number_becomes_one_number(self):
        # «ألفين و1500» مش شكل واحد؛ بنحوّل الكلمة لقيمتها ونجمعها: 3500.
        self.assertEqual(editor.join_number_words("ألفين و1500"), "3500")
        self.assertEqual(editor.join_number_words("ألفين و123"), "2123")

    def test_a_word_with_no_known_value_is_still_flagged(self):
        # اللي التحويل ما يعرفش قيمته («مليار») لسه بيترفض، والرسالة بتقول الصح.
        text = "مليار و500"
        self.assertEqual(editor.join_number_words(text), text)
        self.assertTrue(editor.split_numbers(text))

    def test_a_tens_word_that_contains_waw_is_converted(self):
        # «عشرون» فيها واو في نصها، فماكانتش بتتحوّل قبل كده.
        self.assertEqual(editor.join_number_words("عشرون و40"), "عشرون وأربعين")
        self.assertEqual(editor.join_number_words("حضر عشرون و40 مدعوًا"),
                         "حضر عشرون وأربعين مدعوًا")

    def test_plain_text_is_untouched(self):
        self.assertEqual(editor.join_number_words("وزارة الصحة أعلنت اليوم"),
                         "وزارة الصحة أعلنت اليوم")


if __name__ == "__main__":
    unittest.main()
