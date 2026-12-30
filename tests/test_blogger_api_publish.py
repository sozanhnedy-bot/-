"""The live-blog duplicate check: a story already on the blog must not publish twice.

Two pipelines write to the same blog, so the blog's own feed is the reference. This tests
the two ways a duplicate actually arrives: the same headline, and the same headline
re-spelled (أميركي / امريكي, harakat, punctuation).
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import blogger_api_publish as api


PUBLISHED = "كيم يدين الهجوم الأميركي على كوبا ويعتبره أخطر أشكال انتهاك السيادة"
OTHER = "الذهب يستقر قرب 3542 دولارًا ويسير نحو أسوأ عام له منذ 2013"


def prepared(title):
    return {
        "title": title,
        "html": "<p>نص.</p>",
        "labels": ["عالم"],
        "image_path": "assets/news-images/gen-0513f0559eaa704696ba.jpg",
        "primary_url": "https://example.com/story",
    }


class TitleComparisonTest(unittest.TestCase):
    def test_hamza_harakat_and_punctuation_are_noise(self):
        self.assertEqual(api.normalize_title("أخطر أشكال!"), api.normalize_title("اخطر اشكال"))

    def test_the_same_headline_matches(self):
        self.assertTrue(api.titles_match(api.normalize_title(PUBLISHED),
                                         api.normalize_title(PUBLISHED)))

    def test_a_respelled_headline_matches(self):
        respelled = PUBLISHED.replace("الأميركي", "الامريكي").replace("أخطر", "اخطر")
        self.assertTrue(api.titles_match(api.normalize_title(respelled),
                                         api.normalize_title(PUBLISHED)))

    def test_a_different_story_does_not_match(self):
        self.assertFalse(api.titles_match(api.normalize_title(OTHER),
                                          api.normalize_title(PUBLISHED)))


class LiveCheckTest(unittest.TestCase):
    def run_main(self, pending, live):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pending-post.json"
            path.write_text(json.dumps(pending, ensure_ascii=False), encoding="utf-8")
            published = mock.Mock(return_value=0)
            with mock.patch.object(api, "PENDING_PATH", path), \
                 mock.patch.object(api, "REFUSAL_PATH", Path(folder) / "refused.json"), \
                 mock.patch.object(api, "credentials", return_value={
                     "client_id": "x", "client_secret": "x",
                     "refresh_token": "x", "blog_id": "x"}), \
                 mock.patch.object(api, "live_posts", return_value=live), \
                 mock.patch.object(api, "load_state", return_value={"published": []}), \
                 mock.patch.object(api, "published_urls", return_value=set()), \
                 mock.patch.object(api, "image_is_live", return_value=True), \
                 mock.patch.object(api, "acquire_lock", return_value=True), \
                 mock.patch.object(api, "release_lock"), \
                 mock.patch.object(api, "publish", published), \
                 mock.patch.object(api.sys, "argv", ["blogger_api_publish.py"]):
                code = api.main()
        return code, published

    def test_a_story_already_on_the_blog_is_refused(self):
        live = [{"title": PUBLISHED,
                 "url": "https://ain-alkhabar-news.blogspot.com/2026/12/blog-post_30.html"}]
        code, published = self.run_main(prepared(PUBLISHED), live)
        self.assertEqual(code, 0)
        published.assert_not_called()

    def test_a_respelled_headline_is_refused_too(self):
        live = [{"title": PUBLISHED, "url": "https://example.com/already-there"}]
        code, published = self.run_main(prepared(PUBLISHED.replace("الأميركي", "الامريكي")), live)
        self.assertEqual(code, 0)
        published.assert_not_called()

    def test_a_new_story_reaches_the_publisher(self):
        live = [{"title": PUBLISHED, "url": "https://example.com/already-there"}]
        code, published = self.run_main(prepared(OTHER), live)
        self.assertEqual(code, 0)
        published.assert_called_once()


if __name__ == "__main__":
    unittest.main()
