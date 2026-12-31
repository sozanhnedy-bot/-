"""مادة المصدر القليلة: محاولة أعمق من نفس المصدر قبل الملخص (قرار ٣١ ديسمبر).

الحادثة: بنود كتير رجعت «الأقسام الإلزامية» لأن ورقة الحقائق كانت صغيرة، والمصدر
كان لسه فيه متن أكتر ما اتقريش. القاعدة: لو النص أقل من الحد، نستخرج المتن من HTML
المتصفح لنفس الرابط بسقف أعلى — مش مصدر تاني.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402


class DeepSourceTests(unittest.TestCase):
    def test_the_same_source_is_read_deeper_before_the_summary(self):
        html = ("<html><body><article>"
                + "".join(f"<p>فقرة رقم {i} فيها تفاصيل الخبر وأسماء وأرقام مهمة.</p>"
                          for i in range(40))
                + "</article></body></html>")
        with mock.patch.object(common, "http_get", side_effect=Exception("blocked")), \
             mock.patch.object(common, "fetch_rendered", return_value=""), \
             mock.patch.object(common, "fetch_rendered_html", return_value=html):
            text, info = writer.fetch_source_text(
                {"url": "https://example.com/news", "name": "مصدر", "summary": "ملخص قصير"})
        self.assertGreater(len(text), common.THIN_SOURCE_CHARS)
        self.assertIn("فقرة رقم", text)
        self.assertEqual(info["url"], "https://example.com/news")

    def test_a_blocked_domain_still_uses_the_summary_only(self):
        with mock.patch.object(writer, "blocked_hosts", return_value={"example.com"}), \
             mock.patch.object(common, "fetch_rendered_html") as deeper:
            text, info = writer.fetch_source_text(
                {"url": "https://example.com/news", "name": "مصدر", "summary": "ملخص"})
        self.assertEqual(text, "ملخص")
        self.assertTrue(info["blocked"])
        deeper.assert_not_called()


if __name__ == "__main__":
    unittest.main()
