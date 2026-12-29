import unittest
from datetime import datetime, timedelta, timezone

from scripts import blog_news_sitemap


def _entry(title, link, published):
    return {
        "title": {"$t": title},
        "published": {"$t": published},
        "link": [{"rel": "alternate", "href": link}],
    }


class BlogNewsSitemapTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 30, 0, 30, tzinfo=timezone.utc)

    def test_only_posts_inside_the_news_window_are_listed(self):
        payload = {
            "feed": {
                "entry": [
                    _entry("خبر جديد", "https://ain-alkhabar-news.blogspot.com/a.html", "2026-12-29T23:13:28+02:00"),
                    _entry("خبر أقدم", "https://ain-alkhabar-news.blogspot.com/b.html", "2026-12-20T10:00:00+02:00"),
                ]
            }
        }
        entries = blog_news_sitemap.entries_from_feed(payload, now=self.now)
        self.assertEqual([title for _, _, title in entries], ["خبر جديد"])

    def test_entries_are_newest_first(self):
        payload = {
            "feed": {
                "entry": [
                    _entry("أول", "https://example.test/1.html", "2026-12-29T20:00:00Z"),
                    _entry("تاني", "https://example.test/2.html", "2026-12-29T23:00:00Z"),
                ]
            }
        }
        entries = blog_news_sitemap.entries_from_feed(payload, now=self.now)
        self.assertEqual([title for _, _, title in entries], ["تاني", "أول"])

    def test_entry_without_published_time_is_skipped(self):
        payload = {"feed": {"entry": [{"title": {"$t": "بلا وقت"}, "link": [{"rel": "alternate", "href": "https://example.test/x.html"}]}]}}
        self.assertEqual(blog_news_sitemap.entries_from_feed(payload, now=self.now), [])

    def test_rendered_xml_is_valid_news_sitemap(self):
        payload = {
            "feed": {
                "entry": [
                    _entry(
                        "عنوان فيه <وسم> & علامة",
                        "https://ain-alkhabar-news.blogspot.com/a.html",
                        "2026-12-29T23:13:28+02:00",
                    )
                ]
            }
        }
        entries = blog_news_sitemap.entries_from_feed(payload, now=self.now)
        xml = blog_news_sitemap.render_news_sitemap(entries)
        self.assertIn('xmlns:news="http://www.google.com/schemas/sitemap-news/0.9"', xml)
        self.assertIn("<news:publication_date>2026-12-29T21:13:28Z</news:publication_date>", xml)
        self.assertIn("&lt;وسم&gt; &amp; علامة", xml)
        self.assertNotIn("<وسم>", xml)

    def test_empty_window_still_renders_a_valid_urlset(self):
        xml = blog_news_sitemap.render_news_sitemap([])
        self.assertTrue(xml.startswith('<?xml version="1.0" encoding="UTF-8"?>'))
        self.assertIn("</urlset>", xml)
        self.assertNotIn("<url>", xml)


if __name__ == "__main__":
    unittest.main()
