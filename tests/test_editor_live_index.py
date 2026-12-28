"""كشف التكرار يعتمد على المدونة الحية، مش على ملف الحالة المشترك.

الحادثة: مسار تاني بياخد ملف الحالة `data/blogger-api-state.json`، فلو اعتمدنا عليه
لوحده، بوست منشور على المدونة مش مسجّل فيه هيعدّي ويتررر من غير ما نلاحظ.
"""
import json
import unittest
from unittest import mock

from newsroom import common, editor

FEED = {
    "feed": {
        "entry": [
            {"title": {"$t": "خبر منشور على المدونة"},
             "link": [{"rel": "alternate", "href": "https://blog/2026/12/a.html"}]},
            {"title": {"$t": "خبر تاني"},
             "link": [{"rel": "alternate", "href": "https://blog/2026/12/b.html"}]},
        ]
    }
}


class LiveIndexTests(unittest.TestCase):
    def test_live_feed_titles_and_urls_are_read(self):
        with mock.patch.object(common, "http_get", return_value=json.dumps(FEED).encode()):
            urls, titles = editor.live_published_index()
        self.assertIn("https://blog/2026/12/a.html", urls)
        self.assertIn(common.normalize_ar("خبر منشور على المدونة"), titles)

    def test_published_index_merges_live_blog(self):
        with mock.patch.object(common, "http_get", return_value=json.dumps(FEED).encode()):
            _, titles = editor.published_index()
        self.assertIn(common.normalize_ar("خبر منشور على المدونة"), titles)

    def test_feed_failure_does_not_break_the_check(self):
        with mock.patch.object(common, "http_get", side_effect=OSError("down")):
            urls, titles = editor.live_published_index()
        self.assertEqual((urls, titles), (set(), set()))

    def test_duplicate_title_is_rejected_from_live_blog(self):
        item = {"request_id": "T-1", "topic": {"sources": [
                    {"name": "أ", "url": "https://a.example/1"},
                    {"name": "ب", "url": "https://b.example/2"}]},
                "article": {"title": "خبر منشور على المدونة", "html": "<p>نص</p>",
                            "text": "نص", "word_count": 400, "sources": []},
                "image": {}}
        queue = {"items": []}
        with mock.patch.object(common, "http_get", return_value=json.dumps(FEED).encode()):
            with self.assertRaises(common.Rejection) as ctx:
                editor.check(queue, item)
        self.assertIn("مكرر", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
