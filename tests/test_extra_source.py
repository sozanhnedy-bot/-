"""مصدر تالت قبل رمي البند «مصادر غير كافية» (٣٠ ديسمبر).

الحادثة: ٥ من ١٥ بند اترموا نقص مصادر والتحويل واقف على ٢٧٪. القاعدة الجديدة:
قبل الرمي بندوّر على مصدر إضافي من قائمة مواقع مسموحة؛ لقيناه نكتب تاني بيه،
ملقيناه يترمي زي الأول. البحث نفسه مساعد — فشله ما يغيّرش النتيجة.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import writer  # noqa: E402

FEED = """<?xml version="1.0"?><rss><channel>
<item><title>x</title><link>https://news.google.com/rss/articles/AAA</link>
<source url="https://www.youm7.com">اليوم السابع</source></item>
<item><title>y</title><link>https://news.google.com/rss/articles/BBB</link>
<source url="https://unknown.example">موقع مش مسموح</source></item>
</channel></rss>""".encode("utf-8")


class ExtraSourceTests(unittest.TestCase):
    def topic(self):
        return {"title": "مصفاة جازان", "sources": [{"name": "أ", "url": "https://a.example/1"}]}

    def test_an_allowed_outlet_becomes_a_third_source(self):
        with mock.patch.object(writer.common, "http_get", return_value=FEED), \
             mock.patch.object(writer.common, "http_get_final",
                               return_value=(b"", "https://www.youm7.com/story/1")), \
             mock.patch.object(writer, "fetch_source_text",
                               return_value=("ن" * 900, {"name": "اليوم السابع"})):
            found = writer.find_extra_source(self.topic(), {"request_id": "NR-TEST"})
        self.assertIsNotNone(found)
        self.assertEqual(found["url"], "https://www.youm7.com/story/1")
        self.assertTrue(found["extra"])

    def test_a_site_outside_the_list_is_refused(self):
        with mock.patch.object(writer.common, "http_get", return_value=FEED), \
             mock.patch.object(writer.common, "http_get_final",
                               return_value=(b"", "https://unknown.example/x")), \
             mock.patch.object(writer, "fetch_source_text",
                               return_value=("ن" * 900, {"name": "?"})):
            self.assertIsNone(writer.find_extra_source(self.topic(), {"request_id": "NR-TEST"}))

    def test_a_thin_page_is_not_a_source(self):
        with mock.patch.object(writer.common, "http_get", return_value=FEED), \
             mock.patch.object(writer.common, "http_get_final",
                               return_value=(b"", "https://www.youm7.com/story/1")), \
             mock.patch.object(writer, "fetch_source_text",
                               return_value=("ن" * 50, {"name": "اليوم السابع"})):
            self.assertIsNone(writer.find_extra_source(self.topic(), {"request_id": "NR-TEST"}))

    def test_a_network_failure_returns_none(self):
        with mock.patch.object(writer.common, "http_get", side_effect=OSError("boom")):
            self.assertIsNone(writer.find_extra_source(self.topic(), {"request_id": "NR-TEST"}))


if __name__ == "__main__":
    unittest.main()
