"""محاولة تمديد واحدة قبل الإغلاق (قرار ٢ يناير ٢٠٢٧).

الحادثة: الكاتب بيطلع ٣٢٠–٤٠٦ كلمة والأرضية ٤٥٠، فالبند كان بيتقفل على أول قياس
من غير ما حد يحاول يوسّعه. القرار: محاولة تمديد واحدة من نفس مادة المصادر، وبعدها
لو لسه قصير يتقفل — ومحاولة واحدة بس، مش كل إعادة.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

SHORT = {"title": "عنوان", "html": "<p dir=\"rtl\">" + "كلمة " * 320 + "</p>",
         "word_count": 320, "labels": ["سياسة"], "text": "كلمة " * 320}


class ExtendOnceTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.multiple(common, save_queue=mock.DEFAULT, log_run=mock.DEFAULT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_successful_extension_is_used(self):
        longer = dict(SHORT, word_count=470)
        with mock.patch.object(writer, "call_model_json", return_value={"html": "<p>x</p>"}), \
                mock.patch.object(writer, "validate", return_value=longer):
            item = {"request_id": "NR-T-EXT"}
            out = writer.extend_article_once(None, "m", SHORT, "مادة", 450, {"items": []}, item)
        self.assertIsNotNone(out)
        self.assertEqual(out["word_count"], 470)
        self.assertTrue(item["extension_tried"])

    def test_the_attempt_happens_once_per_item(self):
        item = {"request_id": "NR-T-EXT", "extension_tried": True}
        with mock.patch.object(writer, "call_model_json") as call:
            out = writer.extend_article_once(None, "m", SHORT, "مادة", 450, {"items": []}, item)
        self.assertIsNone(out)
        self.assertFalse(call.called)

    def test_an_extension_that_stays_short_is_not_used(self):
        with mock.patch.object(writer, "call_model_json", return_value={"html": "<p>x</p>"}), \
                mock.patch.object(writer, "validate", return_value=dict(SHORT, word_count=340)):
            out = writer.extend_article_once(None, "m", SHORT, "مادة", 450, {"items": []},
                                             {"request_id": "NR-T-EXT"})
        self.assertIsNone(out)

    def test_a_model_failure_does_not_break_the_item(self):
        with mock.patch.object(writer, "call_model_json", side_effect=RuntimeError("boom")):
            out = writer.extend_article_once(None, "m", SHORT, "مادة", 450, {"items": []},
                                             {"request_id": "NR-T-EXT"})
        self.assertIsNone(out)


if __name__ == "__main__":
    unittest.main()
