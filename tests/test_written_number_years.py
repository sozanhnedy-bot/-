"""السنوات المكتوبة بالحروف: «ألفين و20» = 2020.

الحادثة (٣٠ ديسمبر، NR-20261230-0005 «خوليان كينيونيس»): المقال طلع ٥٣٩ كلمة و٣ مصادر
وعدّى الكاتب والرسام، ووقفه المحرر لأن الكاتب كتب «عام ألفين و20» والمصادر فيها 2020،
والفحص قرا «ألفين» = 2000 فحسبها رقم مخترع. المقال كان سليم والرفض كان غلط.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import editor, writer  # noqa: E402


class WrittenYearTests(unittest.TestCase):
    def test_thousands_plus_tens_is_the_year(self):
        self.assertEqual(editor.written_numbers("عام ألفين و20"), {2020: "ألفين و20"})

    def test_the_chained_form_works_too(self):
        self.assertEqual(editor.written_numbers("عام ألفين واثنين و20"), {2022: "ألفين واثنين و20"})

    def test_a_scale_word_after_the_run_stops_the_sum(self):
        # «مليون و200 ألف» = 1,200,000 ومش 1,200,000 «ألف».
        values = editor.written_numbers("خسائر مليون و200 ألف دولار")
        self.assertNotIn(1200000, values)

    def test_a_plain_digit_list_is_left_alone(self):
        self.assertEqual(editor.written_numbers("الأرقام 3 و4 و5"), {})

    def test_ordinals_are_still_not_numbers(self):
        self.assertEqual(editor.written_numbers("فوق سن الخامسة والستين"),
                         {65: "الخامسة والستين"})


class UseDigitsTests(unittest.TestCase):
    def test_the_article_gets_the_source_year(self):
        html = '<p dir="rtl">تعود العلاقة إلى عام ألفين و20 حين كان يلعب.</p>'
        self.assertIn("عام 2020", writer.use_digits(html, {2020}))

    def test_a_year_the_sources_do_not_have_stays_for_the_editor(self):
        html = '<p dir="rtl">تعود العلاقة إلى عام ألفين و20 حين كان يلعب.</p>'
        self.assertIn("ألفين و20", writer.use_digits(html, {1999}))


class EditorCheckTests(unittest.TestCase):
    def item(self, html):
        return {"request_id": "NR-TEST-YEAR", "article": {"html": html, "text": html}}

    def test_a_year_that_is_in_the_sources_passes(self):
        sources = [{"text": "لعب لتيجريس منذ 2020 حتى 2022 في الدوري المكسيكي."}]
        editor.check_written_numbers(
            self.item('<p dir="rtl">انتقل إلى تيجريس في عام ألفين و20.</p>'), sources)

    def test_an_invented_number_is_still_rejected(self):
        sources = [{"text": "لعب لتيجريس منذ 2020 في الدوري المكسيكي."}]
        with self.assertRaises(Exception):
            editor.check_written_numbers(
                self.item('<p dir="rtl">سجل سبعة وخمسين هدفًا في الموسم.</p>'), sources)


if __name__ == "__main__":
    unittest.main()
