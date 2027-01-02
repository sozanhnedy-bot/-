"""القاعدة (قرار ٢ يناير ٢٠٢٧): أي مقال تحت الأرضية يعدّي على التمديد قبل أي رفض تاني.

الحادثة: الكاتب رجّع مقال ١٤١ كلمة، و`validate` رفضه بسبب الأقسام قبل ما يوصل لفحص
الطول، فالكود كان بيعمل `raise` فورًا والتمديد عمره ما اتندى. النتيجة: بنود كتير
اتقفلت على الطول الليلة والتمديد موجود في الكود.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

SHORT = {"title": "عنوان", "html": "<p>" + "كلمة " * 141 + "</p>", "text": "كلمة " * 141}
GOOD = {"title": "عنوان", "html": "<p>" + "كلمة " * 470 + "</p>", "text": "كلمة " * 470,
        "word_count": 470}


class FloorBeforeRejectTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.multiple(common, save_queue=mock.DEFAULT, log_run=mock.DEFAULT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, article, error, required=330):
        item = {"request_id": "NR-T-FLOOR"}
        return writer.ensure_floor({"html": SHORT["html"], "text": SHORT["text"]}, article,
                                   required, client=None, model="m", material="مادة",
                                   queue={"items": []}, item=item, error=error), item

    def test_a_short_piece_with_missing_sections_still_gets_the_extension(self):
        # validate بيرفض بسبب الأقسام (مش «أقل من الحد») — التمديد لازم يتندى برضه.
        sections_error = common.RobotError("الأقسام ناقصة: مفيش قسم «الخلفية».")
        with mock.patch.object(writer, "extend_article_once", return_value=GOOD) as extend, \
                mock.patch.object(writer, "validate", return_value=GOOD):
            (article, error), _ = self.call(None, sections_error)
        self.assertTrue(extend.called, "التمديد لازم يتندى قبل أي رفض تاني")
        self.assertIsNotNone(article, "الناتج الممدَّد لازم يتاخد لو عدّى")
        self.assertIsNone(error)

    def test_a_long_article_never_pays_for_an_extension(self):
        long_article = dict(GOOD)
        with mock.patch.object(writer, "extend_article_once") as extend:
            (article, error), _ = self.call(long_article, None)
        self.assertFalse(extend.called)
        self.assertEqual(article, long_article)

    def test_when_the_extension_fails_the_original_error_is_kept(self):
        sections_error = common.RobotError("الأقسام ناقصة: مفيش قسم «الخلفية».")
        with mock.patch.object(writer, "extend_article_once", return_value=None):
            (article, error), _ = self.call(None, sections_error)
        self.assertIsNone(article)
        self.assertIs(error, sections_error, "السبب الأصلي ما يضيعش")


if __name__ == "__main__":
    unittest.main()
