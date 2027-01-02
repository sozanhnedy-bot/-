"""المقال القصير لازم يكون كثيف مش مخفف (قرار ٢ يناير ٢٠٢٧).

نزّلنا الأرضية لـ٣٣٠، والشرط اللي بيحمي الجودة إن كل فقرة تحمل معلومة. «المحتوى ضعيف
القيمة» هو اللي بيرفضه أدسنس، مش عدد الكلمات.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

HTML = ("<p dir=\"rtl\">أعلنت وزارة الدفاع القطرية اعتراض صاروخين فوق الدوحة فجر السبت.</p>"
        "<p dir=\"rtl\">وفي السياق نفسه، تتواصل التطورات في المنطقة.</p>")


class DensityGateTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.multiple(common, save_queue=mock.DEFAULT, log_run=mock.DEFAULT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_empty_paragraph_is_reported(self):
        with mock.patch.object(writer, "call_model_json",
                               return_value={"empty": [{"n": 2, "why": "كلام عام"}]}):
            empty = writer.thin_paragraphs(None, "m", HTML, {"items": []}, {}, 330)
        self.assertEqual(empty[0]["n"], 2)

    def test_a_dense_article_passes(self):
        with mock.patch.object(writer, "call_model_json", return_value={"empty": []}):
            self.assertEqual(writer.thin_paragraphs(None, "m", HTML, {"items": []}, {}, 330), [])

    def test_long_articles_are_not_checked(self):
        with mock.patch.object(writer, "call_model_json") as call:
            writer.thin_paragraphs(None, "m", HTML, {"items": []}, {}, 520)
        self.assertFalse(call.called)

    def test_a_failing_check_does_not_block_publication(self):
        with mock.patch.object(writer, "call_model_json", side_effect=RuntimeError("boom")):
            self.assertEqual(writer.thin_paragraphs(None, "m", HTML, {"items": []}, {}, 330), [])


if __name__ == "__main__":
    unittest.main()
