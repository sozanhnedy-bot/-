"""منع تكرار قصة منشورة على المدونة قبل الكتابة.

الحادثة (٣٠ ديسمبر): خمس بوستات نزلت على المدونة بين ٠٧:٢٧ و٠٨:١٥ من مسار مش
طابور الغرفة، وواحد منها «الحوثيون يعلنون استهداف منشآت طاقة سعودية» كان ممكن
يتكتب تاني من الغرفة لأن الطابور مابيعرفش حاجة عن المدونة نفسها. الفحص بقى
بيقرأ عناوين فيد المدونة الحية قبل الكتابة، ويرمي البند لو القصة موجودة.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from newsroom import common, writer  # noqa: E402

BLOG = [
    ("التحالف يعترض مسيّرة باتجاه الرياض والحوثيون يعلنون ضرب منشآت في السعودية",
     "https://ain-alkhabar-news.blogspot.com/2026/12/blog-post_54.html"),
    ("الذهب يستقر قرب 3542 دولارًا ويسير نحو أسوأ عام له", "https://example/2"),
    ("اتحاد الكرة يقلص عقوبة معتمد جمال لمباراة واحدة", "https://example/3"),
]


class TitleTokensTests(unittest.TestCase):
    def test_definition_and_conjunction_are_stripped(self):
        self.assertEqual(writer.title_token("والحوثيون"), "حوثيون")
        self.assertEqual(writer.title_token("الحوثيون"), "حوثيون")
        self.assertEqual(writer.title_token("منشآت"), "منشآت")


class DuplicateTests(unittest.TestCase):
    def test_a_rewritten_headline_of_a_published_story_is_caught(self):
        found = writer.duplicate_on_blog("الحوثيون يعلنون استهداف منشآت طاقة سعودية", BLOG)
        self.assertIsNotNone(found)
        self.assertIn("الحوثيون", found[0])

    def test_a_fresh_story_is_not_caught(self):
        self.assertIsNone(writer.duplicate_on_blog("إطلاق سراح معتقلين في غزة بعد وساطة", BLOG))

    def test_a_short_headline_is_never_called_a_duplicate(self):
        self.assertIsNone(writer.duplicate_on_blog("غزة", BLOG))


class DropIfDuplicateTests(unittest.TestCase):
    def item(self):
        return {"request_id": "NR-TEST-DUP", "state": "queued", "stage": "writer",
                "attempts": {}, "events": [],
                "topic": {"title": "الذهب يستقر قرب 3542 دولارًا", "sources": []}}

    def test_a_duplicate_item_is_dropped_with_the_published_link(self):
        item = self.item()
        queue = {"items": [item], "policy": {}}
        with mock.patch.object(writer, "blog_recent_titles", lambda limit=25: BLOG), \
             mock.patch.object(common, "save_queue", lambda q: None), \
             mock.patch.object(common, "log_run", lambda *a, **k: None), \
             mock.patch.object(common, "git_commit", lambda p, m: True):
            dropped = writer.drop_if_duplicate(queue, item)
        self.assertTrue(dropped)
        self.assertEqual(item["state"], common.STATE_DROPPED)
        self.assertIn("example/2", item["last_error_ar"])

    def test_a_fresh_item_keeps_running(self):
        item = self.item()
        item["topic"]["title"] = "إطلاق سراح معتقلين في غزة بعد وساطة"
        queue = {"items": [item], "policy": {}}
        with mock.patch.object(writer, "blog_recent_titles", lambda limit=25: BLOG):
            dropped = writer.drop_if_duplicate(queue, item)
        self.assertFalse(dropped)
        self.assertEqual(item["state"], "queued")


if __name__ == "__main__":
    unittest.main()
