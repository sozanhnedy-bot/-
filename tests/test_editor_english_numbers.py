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


if __name__ == "__main__":
    unittest.main()
