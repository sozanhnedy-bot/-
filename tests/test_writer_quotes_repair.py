"""الاقتباس من غير اسم مصدره: الكاتب بيصلحه قبل المحرر بدل ما الخبر يضيع.

الحادثة (٢ يناير ٢٠٢٧): NR-20270102-0002 و0003 اتقفلوا على بوابة «quotes» في
ساعتين، الاتنين «اقتباس بدون اسم مصدره». البوابة صح، بس الخبر ضاع. القرار:
الاقتباس يتسمى من نص المصدر، ولو مش معروف مين صاحبه يتحوّل كلام غير مباشر.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, editor, writer  # noqa: E402

QUOTE = "العدو سيفاجأ بقوة وقدرة هجومية جديدة لم يختبرها من قبل"
SOURCE_TEXT = ("قال المتحدث العسكري في بيان: «" + QUOTE + "» وأضاف أن الاستعدادات "
               "مستمرة على كل الجبهات.")


def sources_file(folder: Path, request_id: str, records):
    path = folder / f"{request_id}.json"
    path.write_text(json.dumps({"request_id": request_id, "sources": records},
                               ensure_ascii=False), encoding="utf-8")
    return path


def item_with(html, sources=None):
    return {
        "request_id": "NR-TEST-QUOTE",
        "topic": {"sources": [{"name": "الجزيرة نت", "url": "https://x/1"},
                              {"name": "بي بي سي", "url": "https://x/2"}]},
        "article": {"title": "عنوان الخبر التجريبي", "html": html, "text": "",
                    "sources": sources if sources is not None else
                    [{"name": "الجزيرة نت", "url": "https://x/1"},
                     {"name": "بي بي سي", "url": "https://x/2"}]},
    }


class RepairQuotesTest(unittest.TestCase):
    def repair(self, item, records):
        with tempfile.TemporaryDirectory() as folder:
            sources_file(Path(folder), item["request_id"], records)
            with mock.patch.object(common, "SOURCES_DIR", Path(folder)):
                return writer.repair_quotes(item["article"], item)

    def test_a_quote_found_in_a_source_gets_its_source_name(self):
        item = item_with(f'<p dir="rtl">وقال إن «{QUOTE}» في بيان رسمي.</p>')
        named, indirect = self.repair(item, [{"name": "الجزيرة نت", "text": SOURCE_TEXT},
                                             {"name": "بي بي سي", "text": "نص تاني"}])
        self.assertEqual((named, indirect), (1, 0))
        self.assertIn("حسب الجزيرة نت", item["article"]["html"])
        self.assertIn(f"«{QUOTE}»", item["article"]["html"])   # الاقتباس فضل زي ما هو
        editor.check_quotes(item)   # البوابة بتعدّي

    def test_a_quote_not_found_anywhere_becomes_indirect_speech(self):
        item = item_with('<p dir="rtl">وقال إن «كلام مش موجود في أي مصدر إطلاقًا هنا».</p>')
        named, indirect = self.repair(item, [{"name": "الجزيرة نت", "text": SOURCE_TEXT}])
        self.assertEqual((named, indirect), (0, 1))
        self.assertNotIn("«", item["article"]["html"])
        self.assertIn("كلام مش موجود في أي مصدر إطلاقًا هنا", item["article"]["html"])
        editor.check_quotes(item)

    def test_a_paragraph_that_already_names_its_source_is_left_alone(self):
        html = f'<p dir="rtl">وقالت الجزيرة نت إن «{QUOTE}» في بيان رسمي.</p>'
        item = item_with(html)
        named, indirect = self.repair(item, [{"name": "الجزيرة نت", "text": SOURCE_TEXT}])
        self.assertEqual((named, indirect), (0, 0))
        self.assertEqual(item["article"]["html"], html)

    def test_a_programme_name_between_guillemets_is_not_a_quote(self):
        html = '<p dir="rtl">وبحسب «سكاي سبورت» فإن المباراة تأجلت.</p>'
        item = item_with(html)
        named, indirect = self.repair(item, [{"name": "الجزيرة نت", "text": SOURCE_TEXT}])
        self.assertEqual((named, indirect), (0, 0))
        self.assertEqual(item["article"]["html"], html)

    def test_the_two_paragraphs_of_0003_style_text_all_pass_the_gate(self):
        html = (f'<p dir="rtl">وقال إن «{QUOTE}».</p>'
                '<p dir="rtl">وأضاف أن «تصريح آخر غير موجود في المصادر خالص هنا».</p>')
        item = item_with(html)
        self.repair(item, [{"name": "بي بي سي", "text": SOURCE_TEXT}])
        editor.check_quotes(item)
        self.assertIn("حسب بي بي سي", item["article"]["html"])
        self.assertEqual(item["article"]["html"].count("«"), 1)   # واحد بس فضل مقتبس


if __name__ == "__main__":
    unittest.main()
