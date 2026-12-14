import unittest
from datetime import datetime, timezone

from scripts.update_news import clean_source_name, parse_feed, publisher_host


NOW = datetime(2026, 10, 31, 0, 0, tzinfo=timezone.utc)

FEED = """<?xml version='1.0' encoding='UTF-8'?><rss version="2.0"><channel>
  <item>
    <title>عنوان الخبر</title>
    <link>https://example.com/news/1</link>
    <description>مقتطف كافٍ للخبر المنشور هنا.</description>
    <pubDate>Sat, 31 Oct 2026 00:00:00 GMT</pubDate>
    <source url="https://example.com">taxonomy/term/2</source>
  </item>
</channel></rss>""".encode("utf-8")

FEED_MARK = """<?xml version='1.0' encoding='UTF-8'?><rss version="2.0"><channel>
  <item>
    <title>عنوان الخبر</title>
    <link>https://example.com/news/2</link>
    <description>مقتطف كافٍ للخبر المنشور هنا.</description>
    <pubDate>Sat, 31 Oct 2026 00:00:00 GMT</pubDate>
    <source url="https://example.com">© فرانس24</source>
  </item>
</channel></rss>""".encode("utf-8")


class SourceNameTests(unittest.TestCase):
    def test_copyright_mark_is_stripped(self):
        self.assertEqual(clean_source_name("© فرانس24"), "فرانس24")
        self.assertEqual(clean_source_name("  ©  سكاي نيوز عربية "), "سكاي نيوز عربية")

    def test_path_like_name_falls_back(self):
        self.assertEqual(clean_source_name("taxonomy/term/2", "المصري اليوم"), "المصري اليوم")
        self.assertEqual(clean_source_name("node/123", "الشرق الأوسط"), "الشرق الأوسط")

    def test_good_names_are_untouched(self):
        for name in ("سكاي نيوز عربية", "BBC News", "الجزيرة نت", "AP News"):
            self.assertEqual(clean_source_name(name), name)

    def test_empty_or_letterless_names_fall_back(self):
        self.assertEqual(clean_source_name("", "المصدر"), "المصدر")
        self.assertEqual(clean_source_name("123 / 456", "المصدر"), "المصدر")
        self.assertEqual(clean_source_name("", ""), "المصدر الأصلي")

    def test_overlong_name_falls_back(self):
        self.assertEqual(clean_source_name("ا" * 200, "المصدر"), "المصدر")

    def test_publisher_host_strips_www(self):
        self.assertEqual(publisher_host("https://www.aawsat.com/news/1"), "aawsat.com")
        self.assertEqual(publisher_host("https://skynewsarabia.com"), "skynewsarabia.com")
        self.assertEqual(publisher_host(""), "")

    def test_parse_feed_cleans_the_source_field(self):
        items = parse_feed(FEED, "arab", "المصري اليوم", now=NOW)
        self.assertEqual(items[0]["source_name"], "المصري اليوم")
        marked = parse_feed(FEED_MARK, "arab", "فرانس 24 عربي", now=NOW)
        self.assertEqual(marked[0]["source_name"], "فرانس24")


if __name__ == "__main__":
    unittest.main()
