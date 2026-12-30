"""المصادر المحجوبة: قرار مسجّل، والتغطية بتتحسب على اللي بيتقرا بس.

القياس (٣٠ ديسمبر): ١٣ دومين من مصادر الطابور بترجّع HTTP 403 ثابت من عنوان داتا
سنتر (alarabiya، masrawy، alyoum، mubasher، gate.ahram…)، وواحد بس منهم اتصلح لما
جربنا UA متصفح — يعني الحجب على مستوى الـIP. النتيجة إن ٦ من ١٠ بنود النهاردة كان
فيها مصدر محجوب، و0010 كان ٢ من ٣ محجوبين، فاتحسب «مغطّى بمصدرين» وهو مش مقروء.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, radar, writer  # noqa: E402


class BlockedListTests(unittest.TestCase):
    def test_the_file_carries_a_dated_decision_not_a_deletion(self):
        data = json.loads((ROOT / "data" / "news_sources.json").read_text(encoding="utf-8"))
        blocked = data.get("blocked_domains") or []
        self.assertGreaterEqual(len(blocked), 13)
        for entry in blocked:
            self.assertTrue(entry.get("domain"))
            self.assertEqual(entry.get("since"), "2026-12-30")
            self.assertIn("403", entry.get("note") or "")

    def test_the_radar_sees_the_same_list(self):
        hosts = radar.blocked_hosts()
        for host in ("www.alarabiya.net", "www.mubasher.info", "www.alyaum.com"):
            self.assertIn(host, hosts)

    def test_unreadable_hosts_is_the_blocked_plus_the_thin(self):
        queue = {"policy": {"thin_hosts": {"spa.gov.sa": common.THIN_HOST_LIMIT}}}
        hosts = radar.unreadable_hosts(queue)
        self.assertIn("www.alarabiya.net", hosts)
        self.assertIn("spa.gov.sa", hosts)

    def test_a_blocked_source_is_not_coverage(self):
        sources = [{"name": "العربية", "url": "https://www.alarabiya.net/x"},
                   {"name": "اليوم السابع", "url": "https://www.youm7.com/story/1"}]
        kept = [s for s in sources if radar.host_of(s["url"]) not in radar.unreadable_hosts({"policy": {}})]
        self.assertEqual([s["name"] for s in kept], ["اليوم السابع"])

    def test_a_broken_file_fails_open(self):
        with mock.patch.object(radar, "SOURCES_PATH", Path("/tmp/no-such-sources.json")):
            self.assertEqual(radar.blocked_hosts(), set())


class WriterSkipTests(unittest.TestCase):
    def test_a_blocked_host_goes_straight_to_the_summary(self):
        source = {"name": "مباشر", "url": "https://www.mubasher.info/news/1",
                  "summary": "ملخص الوكالة عن الخبر بتفاصيله"}
        with mock.patch.object(common, "http_get", side_effect=AssertionError("مفيش طلب شبكة")):
            text, info = writer.fetch_source_text(source)
        self.assertIn("ملخص الوكالة", text)
        self.assertTrue(info.get("blocked"))

    def test_a_readable_host_is_still_fetched(self):
        markup = ("<html><body><p>" + "تفصيل عن الخبر " * 60 + "</p></body></html>").encode()
        source = {"name": "اليوم السابع", "url": "https://www.youm7.com/story/1", "summary": "ملخص"}
        with mock.patch.object(common, "http_get", return_value=markup):
            text, info = writer.fetch_source_text(source)
        self.assertGreater(len(text), 400)
        self.assertFalse(info.get("blocked"))


if __name__ == "__main__":
    unittest.main()
