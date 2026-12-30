"""بوابة التكرار قبل النشر، وكلمات الموضوع الإنجليزي للرسّام.

الحادثة (٣٠ ديسمبر): ثلاث سلاسل بتنشر على نفس المدونة، والتكرار اللي بيحصل فعلاً هو
نفس الخبر بعنوان مختلف تمامًا من وكالة تانية — فحص العنوان لوحده مش كفاية، فبقى معاه
فحص رابط المصدر ضد سجل نشرنا. وفي نفس اليوم الرسّام جاب مكتب أخبار تلفزيون إسرائيلي
لخبر عن الدفاع المدني السعودي لأنه كان بيدوّر بكلمة «newsroom».
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import illustrator, publisher, writer  # noqa: E402

BLOG = [
    ("الحوثيون يعلنون استهداف منشآت طاقة سعودية ويدعون لإخلاء سبعة",
     "https://ain-alkhabar-news.blogspot.com/2026/12/blog-post_162.html"),
    ("الذهب يستقر قرب 3542 دولارًا ويسير نحو أسوأ عام له منذ 2013",
     "https://ain-alkhabar-news.blogspot.com/2026/12/3542-2013.html"),
]


class BlogTitleTests(unittest.TestCase):
    def test_a_rewritten_headline_is_refused(self):
        found = publisher.near_duplicate_on_blog(
            "الحوثيون يعلنون استهداف منشآت الطاقة السعودية ويدعون لإخلاء سبعة أماكن", BLOG)
        self.assertIsNotNone(found)
        self.assertGreaterEqual(found[2], 0.9)

    def test_a_respelled_headline_is_refused(self):
        found = publisher.near_duplicate_on_blog(
            "ترامب يربط تعطل الاتفاق مع إيران بالانقسام الداخلي الأمريكي",
            [("ترامب يربط تعطل الاتفاق مع إيران بالانقسام الداخلي الامريكي", "u")])
        self.assertIsNotNone(found)
        self.assertEqual(found[2], 1.0)

    def test_a_different_story_passes(self):
        self.assertIsNone(publisher.near_duplicate_on_blog(
            "إطلاق سراح معتقلين في غزة بعد وساطة مصرية", BLOG))

    def test_an_unreadable_feed_fails_open(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("boom")):
            self.assertEqual(publisher.live_blog_titles(), [])


class SourceUrlTests(unittest.TestCase):
    def state(self, published):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"schema_version": 1, "published": published}, handle)
        handle.close()
        return Path(handle.name)

    def test_the_same_source_url_is_caught_across_scheme_and_query(self):
        path = self.state([{"primary_url": "https://www.bbc.com/arabic/articles/x?a=1"}])
        with mock.patch.object(publisher, "BLOGGER_STATE", path):
            published = publisher.published_source_urls()
        item = {"topic": {"primary_url": "http://bbc.com/arabic/articles/x"}}
        self.assertEqual(publisher.duplicate_source(item, published),
                         "bbc.com/arabic/articles/x")

    def test_a_source_list_url_counts_too(self):
        path = self.state([{"primary_url": "https://okaz.com.sa/a/1",
                            "source_urls": ["youm7.com/story/9"]}])
        with mock.patch.object(publisher, "BLOGGER_STATE", path):
            published = publisher.published_source_urls()
        item = {"topic": {"primary_url": "https://alarabiya.net/sport/7",
                          "sources": [{"url": "https://www.youm7.com/story/9?utm=1"}]}}
        self.assertEqual(publisher.duplicate_source(item, published), "youm7.com/story/9")

    def test_a_new_source_passes(self):
        path = self.state([{"primary_url": "https://okaz.com.sa/a/1"}])
        with mock.patch.object(publisher, "BLOGGER_STATE", path):
            published = publisher.published_source_urls()
        item = {"topic": {"primary_url": "https://alarabiya.net/sport/7"}}
        self.assertIsNone(publisher.duplicate_source(item, published))

    def test_a_missing_state_file_fails_open(self):
        with mock.patch.object(publisher, "BLOGGER_STATE", Path("/tmp/does-not-exist-xyz.json")):
            self.assertEqual(publisher.published_source_urls(), set())


class KeywordTests(unittest.TestCase):
    def test_the_writer_keeps_english_subject_words(self):
        self.assertEqual(
            writer.english_keywords({"keywords_en": ["Saudi Arabia", "Riyadh", "Houthi missile"]}),
            ["Saudi Arabia", "Riyadh", "Houthi missile"])

    def test_a_comma_string_works_and_arabic_is_dropped(self):
        self.assertEqual(
            writer.english_keywords({"keywords_en": "Gaza, ceasefire, غزة"}),
            ["Gaza", "ceasefire"])

    def test_at_most_five_keywords(self):
        many = {"keywords_en": ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot"]}
        self.assertEqual(len(writer.english_keywords(many)), 5)

    def test_no_keywords_is_an_empty_list(self):
        self.assertEqual(writer.english_keywords({}), [])
        self.assertEqual(writer.english_keywords({"keywords_en": ["غزة", "مصر"]}), [])

    def test_the_illustrator_searches_with_the_keywords(self):
        self.assertEqual(
            illustrator.commons_search_terms("خبر عربي", "عرب", ["Saudi Arabia", "Riyadh"]),
            "Saudi Arabia Riyadh")

    def test_no_keywords_and_no_english_title_means_no_search(self):
        # الحادثة: البحث بكلمة عامة جاب مكتب أخبار إسرائيلي لخبر سعودي.
        self.assertEqual(illustrator.commons_search_terms("الدفاع المدني السعودي", "عرب"), "")

    def test_english_in_the_title_is_still_used(self):
        self.assertEqual(illustrator.commons_search_terms("Everton vs Man City", "رياضة"),
                         "Everton Man City")


if __name__ == "__main__":
    unittest.main()
