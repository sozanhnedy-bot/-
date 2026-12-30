"""أعداد المصادر بالإنجليزي: «seven» في المصدر = 7، فالمقال يقدر يقول «7».

الحادثة (٢٨ ديسمبر): مصدر إنجليزي فيه «seven hospitals»، والفحص كان بيعتبر «7» في
المقال رقم مش موجود في المصدر، فالكاتب كان بيشيل الرقم الصح.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor  # noqa: E402


def item_with(article_html):
    return {"request_id": "NR-TEST-EN", "article": {"html": article_html, "title": "عنوان"}}


class EnglishNumberTests(unittest.TestCase):
    def test_english_words_are_converted(self):
        self.assertEqual(editor.written_numbers("seven hospitals")[7], "seven")
        self.assertEqual(editor.written_numbers("twenty one people")[21], "twenty one")
        self.assertEqual(editor.written_numbers("one hundred twenty five")[125],
                         "one hundred twenty five")
        self.assertIn(2000000, editor.written_numbers("two million dollars"))

    def test_vague_words_are_ignored(self):
        self.assertEqual(editor.written_numbers("hundreds of people"), {})

    def test_source_seven_allows_7_in_the_article(self):
        sources = [{"name": "BBC", "url": "https://bbc.example/1",
                    "text": "The ministry opened seven hospitals in the north this year."}]
        item = item_with("<p>افتتحت الوزارة 7 مستشفيات في الشمال.</p>")
        with mock.patch.object(editor, "load_source_texts", lambda rid: sources):
            editor.check_numbers(item)          # 7 مقبول لأن المصدر فيه seven
            editor.check_written_numbers(item, sources)

    def test_source_seven_rejects_9_in_the_article(self):
        sources = [{"name": "BBC", "url": "https://bbc.example/1",
                    "text": "The ministry opened seven hospitals in the north this year."}]
        item = item_with("<p>افتتحت الوزارة 9 مستشفيات في الشمال.</p>")
        with mock.patch.object(editor, "load_source_texts", lambda rid: sources):
            with self.assertRaises(common.Rejection) as ctx:
                editor.check_numbers(item)
        self.assertIn("9", str(ctx.exception))


class OutletNameTests(unittest.TestCase):
    """اسم جهة فيه رقم (عربي21) ما يترفضش المقال بسببه.

    الحادثة (٣٠ ديسمبر): NR-20261230-0007 اترفض مرتين بـ«رقم مش موجود في نصوص
    المصادر: «21»» والرقم جاي من اسم المصدر «عربي21» في سطر الإسناد.
    """

    SOURCES = [{"name": "عربي21", "url": "https://arabi21.example/1",
                "text": "أعلن الكنيست عن مشروع قانون لتصنيف قطر دولة معادية."}]

    def item(self, html):
        return {"request_id": "NR-TEST-OUTLET",
                "article": {"html": html, "title": "عنوان"},
                "topic": {"sources": [{"name": "عربي21", "url": "https://arabi21.example/1"},
                                      {"name": "الجزيرة نت", "url": "https://aljazeera.example/1"}]}}

    def test_digits_inside_an_outlet_name_are_ignored(self):
        html = ('<p>أعلن الكنيست عن مشروع قانون.</p>'
                '<p class="src-line"><small>المصدر: الجزيرة نت · عربي21</small></p>')
        with mock.patch.object(editor, "load_source_texts", lambda rid: self.SOURCES):
            editor.check_numbers(self.item(html))

    def test_an_outlet_name_inside_the_text_is_ignored(self):
        html = "<p>نقل موقع عربي21 عن مصادر أن مشروع القانون قُدّم أمس.</p>"
        with mock.patch.object(editor, "load_source_texts", lambda rid: self.SOURCES):
            editor.check_numbers(self.item(html))

    def test_a_real_invented_number_is_still_rejected(self):
        html = "<p>أعلن الكنيست عن مشروع قانون بأغلبية 61 صوتًا.</p>"
        with mock.patch.object(editor, "load_source_texts", lambda rid: self.SOURCES):
            with self.assertRaises(common.Rejection) as ctx:
                editor.check_numbers(self.item(html))
        self.assertIn("61", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
